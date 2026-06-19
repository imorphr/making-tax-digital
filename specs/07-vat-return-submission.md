# VAT Return Submission Spec

## Objective
Submit prepared VAT returns to HMRC with legal declaration gating and persist submission receipt data for audit.

## Current Modules
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/mtd_vat_return.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/api.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/mtd_vat_return.js`
- `making_tax_digital/api/mtd/vat.py`
- `making_tax_digital/imorphr_mtd_connector/mtd_connector.py` (`submit_hmrc_vat_return`)

## Status and Invariants
1. Allowed return statuses are:
   - `Open`
   - `Return Prepared`
   - `Sent To HMRC`
   - `Fulfilled`
2. `prepare_return` must not run when status is `Sent To HMRC` or `Fulfilled`.
3. `send_vat_return_to_hmrc` must run only when status is `Return Prepared`.
4. Preparing a return must regenerate evidence entries for that return (delete old rows, insert new rows).
5. Box settings snapshot fields (`box_settings_json`, `box_settings_html`) must represent the configuration used at prepare time.

## Functional Requirements
1. Submission action must be enabled only when return status is `Return Prepared`.
2. UI must present declaration text before triggering submit.
3. HMRC submission payload must include all mandatory keys and `finalised=true`.
4. Server-side payload validation must enforce presence and expected types.
5. Submission must call mtd_connector `POST /api/v1/hmrc/vat/{vrn}/returns` with JWT scope `vat.submit` and allowlisted `Gov-*` fraud-prevention headers built on the Frappe backend.
6. Successful submission must persist connector enriched success JSON:
   - `submission_receipt_json` — full connector response as-is (includes `receiptFieldsFromHmrcResponseHeaders`)
   - `correlation_id`, `receipt_id`, `receipt_timestamp` — from `receiptFieldsFromHmrcResponseHeaders` (`correlationId`, `receiptId`, `receiptTimestamp`); empty string when connector returns `""`
   - `processing_date`, `form_bundle_number`, `payment_indicator`, `charge_ref_number` — from top-level HMRC body fields
7. On success, return status transitions to `Sent To HMRC` and document submits.

## Security Considerations
1. Submission path must use connector JWT auth and fraud prevention headers; HMRC tokens never stored in Frappe.
2. Receipt persistence should store audit metadata without exposing secrets.
3. Error messages shown to end users should be actionable while avoiding leakage of sensitive internals.

## Non-Goals
- Amendment/correction flows after submission.
- Partial submission retries with idempotency keys (future enhancement).

## Edge Cases
- HMRC error payload includes multiple errors and paths.
- Missing upstream receipt headers arrive as empty strings in `receiptFieldsFromHmrcResponseHeaders`.
- Numeric values require stricter formatting constraints than current type checks.

## Acceptance Criteria
1. Invalid state submissions are blocked with clear errors.
2. Connector errors are surfaced in user-readable form via `MTDConnectorErrorParser` (modal title plus multi-line message when connector `details` are present).
3. Receipt fields are populated from connector enriched success JSON.
4. Submitted returns cannot be re-prepared or re-submitted through standard actions.
