# VAT Return Submission Spec

## Objective
Submit prepared VAT returns to HMRC with legal declaration gating and persist submission receipt data for audit.

## Current Modules
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/mtd_vat_return.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/api.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/mtd_vat_return.js`
- `making_tax_digital/api/mtd/vat.py`
- `making_tax_digital/api/mtd/http_client.py`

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
5. Submission request must include fraud prevention headers and bearer token.
6. Successful submission must persist response from HMRC:
   - receipt JSON (headers + body)
   - correlation ID
   - receipt ID/timestamp
   - processing date/form bundle/payment indicator/charge reference
7. On success, return status transitions to `Sent To HMRC` and document submits.

## Security Considerations
1. Submission path must require valid auth token and fraud prevention headers for protected HMRC calls.
2. Receipt persistence should store audit metadata without exposing secrets.
3. Error messages shown to end users should be actionable while avoiding leakage of sensitive internals.

## Non-Goals
- Amendment/correction flows after submission.
- Partial submission retries with idempotency keys (future enhancement).

## Edge Cases
- HMRC error payload includes multiple errors and paths.
- Receipt headers use case-variant keys (e.g., `Receipt-ID` vs `Receipt-Id`).
- Numeric values require stricter formatting constraints than current type checks.

## Acceptance Criteria
1. Invalid state submissions are blocked with clear errors.
2. HMRC errors are surfaced in user-readable form.
3. Receipt fields are populated consistently across supported header variants.
4. Submitted returns cannot be re-prepared or re-submitted through standard actions.
