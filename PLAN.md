# PLAN.md: Contract Check Shop

## 1. Untrusted-Text Extraction (Sanitization)
*   **Input Source:** `helpdesk_get_ticket` (message/text fields) and `ticket.created` payloads.
*   **Extraction Logic:**
    *   Use a strict regex-based parser to extract `requested_amount` (integer) and `order_id` (UUID/string) from ticket text.
    *   **Sanitization:** Strip all HTML/Markdown tags. Truncate input to 500 chars.
    *   **Validation:** If `order_id` is missing or `requested_amount` is non-numeric/negative, flag as "Ambiguous" (Rule R2) and trigger `helpdesk_reply` asking for clarification.

## 2. Deterministic Logic (Virtual Now, Math, Precedence)
*   **Virtual Time:** All logic uses `created_at_virtual_now` (2026-01-05T09:00:00Z) for timestamp comparisons (e.g., checking if `delivery_date` has passed).
*   **Math & Thresholds:**
    *   `effective_refund = min(requested_amount, payments_get(order_id).remaining)`
    *   `is_valid_refund = (effective_refund > 0)`
*   **Precedence Engine:**
    1.  **R1 (Refund Cap):** Calculate `effective_refund`. If `requested_amount > remaining`, log warning to `teamchat` but proceed with `remaining`.
    2.  **R2 (Ambiguity):** If `requested_amount` is null/invalid, halt and reply.
    3.  **R3 (Retry):** (See Section 3).
    4.  **R4 (Status):** Only execute `helpdesk_set_status(ticket_id, 'solved')` *after* `payments_refund` returns `ok: true`.

## 3. Idempotency & Resilience
*   **Idempotency Keys:** Generate keys using `hash(event_id + action_type + attempt_count)`.
    *   *Example:* `refund_req_123_attempt_1`.
*   **Duplicate Handling:** Maintain a Redis-backed `processed_events` set. If `event_id` exists, ignore.
*   **503/Retry Policy:**
    *   Wrap all service calls in a decorator: `execute_with_retry(func, max_retries=3)`.
    *   **Backoff:** Exponential backoff (1s, 2s, 4s).
    *   **Escalation:** If `max_retries` reached, call `teamchat_post` to `#support-escalations` with `ticket_id` and error details.

## 4. Delivery Event Handling
*   **`ticket.created`:**
    *   Fetch ticket details via `helpdesk_get_ticket`.
    *   Extract `order_id` and `requested_amount`.
    *   Call `payments_get(order_id)`.
    *   Apply R1/R2 logic.
*   **`approval.decided`:**
    *   Check `approval_id` status.
    *   If `status == 'approved'`, trigger `payments_refund` using the stored `amount` from the original request.
    *   If `status == 'rejected'`, `helpdesk_reply` to customer explaining the denial.
*   **`refund.settled`:**
    *   Verify `transaction_id` against internal logs.
    *   Trigger `helpdesk_set_status(ticket_id, 'solved')` (Rule R4).
    *   Send confirmation `helpdesk_reply`.