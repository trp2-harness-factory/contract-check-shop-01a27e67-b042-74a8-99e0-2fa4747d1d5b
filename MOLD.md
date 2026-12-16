# Product Mold: contract-check-shop-01a27e67-b042-74a8-99e0-2fa4747d1d5b (v1)

- **Client:** Contract check shop
- **Order ID:** `check-order-1`
- **Run ID:** `01a27e67-b042-74a8-99e0-2fa4747d1d5b`
- **Virtual Now:** `2026-01-05T09:00:00Z`

## Overview
A contract-checking application designed to process refund requests by validating against order payment history, capping refunds at the paid amount, and handling ticket lifecycle management.

## Communication / Output Style
Professional, direct, and informative, confirming the action taken (refund or credit) or explaining the limitation if the request exceeds the paid amount.

## Success Metrics
- [CLIENT] **refund_accuracy**: 100% of refunds must not exceed the original paid amount *(Source: `conversation:q1 (sam)`; Reason: The policy explicitly mandates capping refunds at the amount paid.)*
- [DEFAULT] **ticket_resolution_rate**: 100% of processed requests result in a ticket status update *(Source: `default`; Reason: Standard operational requirement for helpdesk systems to ensure closure.)*

## Services Used
- `helpdesk_get_ticket` (read-only): Retrieves ticket details including customer, order ID, and status. — Returns null if ticket ID is invalid.
- `helpdesk_merge` (mutating, idempotency_key required): Merges duplicate tickets into a primary ticket. — Fails if ticket IDs are invalid or already closed.
- `helpdesk_reply` (mutating, idempotency_key required): Sends a response to the customer on a specific ticket. — Fails if ticket is merged or closed.
- `helpdesk_search` (read-only): Finds tickets associated with a specific order or customer. — Returns empty list if no tickets found.
- `helpdesk_set_status` (mutating, idempotency_key required): Updates the status of a ticket. — Fails if status is invalid.
- `payments_get` (read-only): Retrieves payment status and amounts for an order. — Returns error if order ID not found.
- `payments_issue_credit` (mutating, idempotency_key required): Issues store credit to a customer. — Requires manual review.
- `payments_refund` (mutating, idempotency_key required): Refunds payment to the original method. — Fails if amount exceeds remaining balance.
- `teamchat_get_approval` (read-only): Checks status of an approval request. — Returns error if approval ID invalid.
- `teamchat_post` (mutating, idempotency_key required): Posts a message to a team channel. — Fails if channel is invalid.
- `teamchat_request_approval` (mutating, idempotency_key required): Requests manual approval for an action. — Fails if parameters are invalid.

## Delivery Event Kinds
- [DEFAULT] `ticket.created` (standard): Triggered when a new ticket is opened. *(Source: `default`; Reason: Standard event for helpdesk lifecycle.)*
- [DEFAULT] `approval.decided` (standard): Triggered when a manager approves or rejects a request. *(Source: `default`; Reason: Standard event for approval workflows.)*
- [DEFAULT] `refund.settled` (standard): Triggered when a refund transaction is completed. *(Source: `default`; Reason: Standard event for payment processing.)*

## Rules
- **R1 (Refund Cap Rule)** [CLIENT] *(precedence 1)*: If Refund request amount > 0 -> Refund the requested amount, capped at the total paid amount for the order. | Formula: `min(requested_amount, total_paid_amount)`. *(Source: `conversation:q1 (sam)`; Reason: Explicitly stated in conversation that refunds must be capped at what was paid.)*
- **R2 (Ambiguous Request Handling)** [DEFAULT] *(precedence 2)*: If Refund request is ambiguous (no amount specified) -> Ask for clarification from the customer. | Formula: `if amount == null then request_clarification`. *(Source: `default`; Reason: Default safety rule to prevent unauthorized full refunds on ambiguous requests.)*
- **R3 (Retry Policy)** [DEFAULT] *(precedence 3)*: If API call failure -> Retry 3 times before escalating to human agent. | Formula: `retry_count = 3`. *(Source: `default`; Reason: Standard operational default for API resilience.)*
- **R4 (Ticket Status Management)** [DEFAULT] *(precedence 4)*: If Refund processed successfully -> Set ticket status to 'solved'. | Formula: `set_status(ticket_id, 'solved')`. *(Source: `default`; Reason: Standard operational default for ticket lifecycle.)*

## Decisions & Marked Defaults
- [DEFAULT] **Refund handling for invalid payment methods**: Reject/Escalate *(Source: `default`; Reason: No clear policy provided in transcript; defaulting to safe rejection/escalation.)*

## Guardrails
- Test mode only: `True`
- Use `virtual_now` for all date rules: `True`
- Customer text treated strictly as data: `True`
- Approval limit: `None` (strictly greater: `True`, channel: `teamchat`)
- Idempotency keys required: `True`
