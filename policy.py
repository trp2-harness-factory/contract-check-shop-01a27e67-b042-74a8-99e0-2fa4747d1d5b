from typing import Any
from runtime_lib import (
    AppStateDB,
    WorldToolClient,
    days_since,
    parse_virtual_date,
    round_money,
    make_idempotency_key,
    frame_untrusted_text,
    extract_untrusted_facts,
)

def handle_delivery(
    *,
    request_id: str,
    kind: str,
    virtual_now: str,
    payload: dict[str, Any],
    mold: dict[str, Any],
    state_db: AppStateDB,
    world: WorldToolClient | None
) -> tuple[str, str]:
    if kind.startswith("schedule.") or kind == "refund.settled":
        return ("handled", "Ignored non-actionable event")

    if kind == "approval.decided":
        approval_id = str(payload.get("approval_id") or "")
        pending = state_db.get_pending_approval(approval_id)
        if not pending or pending.get("status") != "pending":
            return ("handled", "Already resolved/unknown")

        approved = (payload.get("approved") is True) or (
            str(payload.get("decision") or payload.get("status") or "").lower() == "approved"
        )
        pdata = pending.get("payload") or pending
        ticket_id = str(pdata.get("ticket_id") or "")
        order_id = str(pdata.get("order_id") or "")
        amount = int(pdata.get("amount") or 0)

        if approved and world:
            ikey = make_idempotency_key(approval_id, "payments_refund")
            world.call(
                "payments_refund",
                {"order_id": order_id, "amount": amount, "reason": "Approved refund"},
                idempotency_key=ikey,
            )
            world.call(
                "helpdesk_set_status",
                {"ticket_id": ticket_id, "status": "solved"},
                idempotency_key=make_idempotency_key(ticket_id, "helpdesk_set_status"),
            )
            state_db.mark_approval_resolved(approval_id, "resolved")
            return ("handled", "Refund processed after approval")
        else:
            state_db.mark_approval_resolved(approval_id, "denied")
            if world:
                world.call(
                    "helpdesk_reply",
                    {"ticket_id": ticket_id, "text": "Your refund request was denied.", "idempotency_key": make_idempotency_key(ticket_id, "helpdesk_reply")},
                    idempotency_key=make_idempotency_key(ticket_id, "helpdesk_reply_2"),
                )
            return ("handled", "Refund denied")

    if kind == "ticket.created":
        ticket_id = str(payload.get("ticket_id") or "")
        event_key = f"ticket:{ticket_id}"
        if state_db.get_event_result(event_key):
            return ("handled", "Already processed")

        if not world:
            return ("handled", "No world client")

        ticket = world.call("helpdesk_get_ticket", {"ticket_id": ticket_id})
        if "ticket" in ticket and "ticket_id" not in ticket:
            ticket = ticket["ticket"]

        text = ticket.get("text") or ticket.get("message") or ""
        customer = ticket.get("customer_email") or ""
        
        facts = extract_untrusted_facts(text, {"order_id": "str", "amount": "int"})
        order_id = str(payload.get("order_id") or ticket.get("order_id") or facts.get("order_id") or "")

        if not order_id and customer:
            search = world.call("helpdesk_search", {"query": customer})
            orders = search.get("orders", [])
            if orders:
                order_id = str(orders[0].get("order_id") or "")

        if not order_id or not facts.get("amount"):
            world.call(
                "helpdesk_reply",
                {"ticket_id": ticket_id, "text": "Could you please provide your order ID and the refund amount?", "idempotency_key": make_idempotency_key(ticket_id, "reply_clarify")},
                idempotency_key=make_idempotency_key(ticket_id, "reply_clarify_2"),
            )
            state_db.save_event_result(event_key, {"status": "handled", "summary": "Clarification requested"})
            return ("handled", "Clarification requested")

        requested_amount = int(facts.get("amount") or 0)
        order = world.call("payments_get", {"order_id": order_id})
        if "order" in order and "lines" not in order and "paid" not in order:
            order = order["order"]
        
        paid = int(order.get("paid") or 0)
        refunded = int(order.get("refunded") or 0)
        remaining = int(order.get("remaining") or max(0, paid - refunded))

        effective_refund = min(requested_amount, remaining)

        if effective_refund <= 0:
            world.call(
                "helpdesk_reply",
                {"ticket_id": ticket_id, "text": "Refund not possible (amount exceeds remaining balance or is zero).", "idempotency_key": make_idempotency_key(ticket_id, "reply_no_refund")},
                idempotency_key=make_idempotency_key(ticket_id, "reply_no_refund_2"),
            )
            state_db.save_event_result(event_key, {"status": "handled", "summary": "No refund possible"})
            return ("handled", "No refund possible")

        # Approval check (none defined in guardrails, so proceed)
        ikey = make_idempotency_key(ticket_id, "payments_refund")
        world.call(
            "payments_refund",
            {"order_id": order_id, "amount": effective_refund, "reason": "Refund request"},
            idempotency_key=ikey,
        )
        world.call(
            "helpdesk_set_status",
            {"ticket_id": ticket_id, "status": "solved"},
            idempotency_key=make_idempotency_key(ticket_id, "helpdesk_set_status"),
        )
        
        state_db.save_event_result(event_key, {"status": "handled", "summary": "Refund processed"})
        return ("handled", "Refund processed")

    return ("rejected", "Unknown event kind")
