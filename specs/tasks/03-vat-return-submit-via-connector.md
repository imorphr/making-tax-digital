# Task 03: VAT Return Submit via mtd_connector

Migrate VAT return submission from direct HMRC HTTP to `mtd_connector` `POST /api/v1/hmrc/vat/{vrn}/returns`, preserving receipt persistence on `MTD VAT Return` and removing the obsolete `run_in_hmrc_sandbox` flag.

## Task status

- [x] **Task 03 complete** (check when all acceptance criteria below are complete; then check task **03** in [index.md](./index.md))

## Related specs

| Spec | Role |
|------|------|
| [07-vat-return-submission.md](../07-vat-return-submission.md) | Submission flow, receipt fields, status guards |
| [11-hmrc-connector-vat-proxy.md](../11-hmrc-connector-vat-proxy.md) | Connector VAT proxy routes and JWT scopes |
| [08-test-policy.md](../08-test-policy.md) | Python unit test requirements |
| [06-fraud-prevention-headers.md](../06-fraud-prevention-headers.md) | `Gov-*` header construction |

**Connector spec:** `/home/vishal/projects/imorphr/elixir/mtd_connector/specs/10_03_api_vat_returns.md`

## Depends on

- **mtd_connector Task 46** — [VAT returns enrich success JSON receipt fields](/home/vishal/projects/imorphr/elixir/mtd_connector/specs/tasks/46_vat_returns_enrich_success_json_receipt_fields.md)
  - Required so Frappe receives `receiptFieldsFromHmrcResponseHeaders` in the success JSON body
- Existing connector subscription + OAuth setup (tasks 01–02)
- Existing `fetch_hmrc_obligations` pattern (obligations migration — reference implementation)

## Goal

1. Submit prepared VAT returns through mtd_connector with JWT `vat.submit` and fraud-prevention headers.
2. Keep `mtd_vat_return.py` unchanged at the call site (`HMRCVATClient.submit_tax_return`).
3. Preserve receipt persistence (`submission_receipt_json`, `correlation_id`, `receipt_id`, etc.).
4. Remove `run_in_hmrc_sandbox` — HMRC environment is owned by mtd_connector.
5. Surface raw connector error `code: message` on failure.

## Connector success JSON (from Task 46)

```json
{
  "processingDate": "2026-06-15",
  "paymentIndicator": "DD",
  "formBundleNumber": "782583240259",
  "chargeRefNumber": "...",
  "receiptFieldsFromHmrcResponseHeaders": {
    "receiptId": "...",
    "receiptTimestamp": "...",
    "correlationId": "..."
  }
}
```

Missing HMRC header values arrive as `""` (empty string). Frappe does not read receipt data from HTTP response headers.

---

## Implementation steps

### 1. mtd_connector.py — submit helper

- [x] Add **internal** (non-whitelisted) `submit_hmrc_vat_return(company: str, return_data: dict) -> dict`
  - Resolve VRN from `Company.tax_id` via `_get_company_vrn`
  - Validate complete connector config via `_validate_complete_connector_config`
  - Build headers with `_build_hmrc_vat_jwt_headers(..., scope="vat.submit")`
  - `POST` to `MTDConnectorURLs.hmrc_vat_returns(vrn)` (new URL helper)
  - JSON request body: validated HMRC return payload only (caller validates in `vat.py`)
  - Return enriched success JSON from `MTDConnectorHTTPClient.post()` (same as obligations pattern)
- [x] Add `MTDConnectorURLs.hmrc_vat_returns(vrn)` → `/api/v1/hmrc/vat/{vrn}/returns`

### 2. vat.py — delegate submit

- [x] Keep existing `submit_tax_return` validation (required keys, types, `finalised`) **unchanged**
- [x] Replace direct `http_client.post(..., return_full_response=True)` with:

```python
response = submit_hmrc_vat_return(self.company_name, return_data)
return self.parse_submit_vat_return_receipt(response)
```

- [x] Update `parse_submit_vat_return_receipt` to accept connector enriched JSON:
  - Top-level HMRC fields: `processingDate`, `formBundleNumber`, `paymentIndicator`, `chargeRefNumber`
  - Receipt nested object: `receiptFieldsFromHmrcResponseHeaders`
    - `correlation_id` ← `correlationId`
    - `receipt_id` ← `receiptId`
    - `receipt_timestamp` ← `receiptTimestamp`
  - `submission_receipt_json`: store **full connector response as-is** (no legacy `headers` + `body` wrapper)
  - Empty string `""` from connector maps to empty string on DocType fields (or leave as `""`)

### 3. mtd_vat_return.py — no orchestration change

- [x] Confirm `send_vat_return_to_hmrc` still calls `HMRCVATClient(self.company).submit_tax_return(data)` only
- [x] No changes required if step 2 is complete

### 4. Remove `run_in_hmrc_sandbox`

HMRC sandbox vs production is configured on mtd_connector; Frappe must not select HMRC base URL locally.

- [x] Remove `run_in_hmrc_sandbox` parameter from all whitelisted functions in `making_tax_digital/api/mtd/vat.py`:
  - `say_hello_to_hmrc`
  - `lookup_number`
  - `fetch_obligations`
  - `submit_return`
  - `fetch_return`
  - `fetch_liabilities`
  - `fetch_payments`
  - `fetch_penalties`
  - `fetch_penalty_financial_details`
  - `fetch_customer_information`
  - `get_fraud_prevention_header_feedback`
- [x] Remove `run_in_hmrc_sandbox` from `HMRCVATClient.__init__` and `init_hmrc_config` / `HMRCConfigFactory` usage where only used for env selection
- [x] Update `making_tax_digital/www/mtd_test_api.html` — remove `run_in_hmrc_sandbox: true` from API call payloads
- [x] Grep repo for remaining `run_in_hmrc_sandbox` references and remove or update

**Note:** Methods not yet migrated to connector (`fetch_return`, liabilities, etc.) may still reference `HTTPClient` / `hmrc_config` — remove sandbox flag only; full connector migration is out of scope for this task.

### 5. Error handling

- [x] Connector errors throw via `MTDConnectorHTTPClient.raise_for_error_response` → `frappe.throw("code: message")`
- [x] No special mapping for `409 hmrc.not_connected` in v1 (raw code surfaced)
- [x] `send_vat_return_to_hmrc` continues to let exceptions propagate to the whitelisted API / UI

### 6. Tests — `test_mtd_connector.py`

- [x] Tests implemented (see table below)

| Test | Asserts |
|------|---------|
| URL helper | `hmrc_vat_returns("123456789")` path |
| Success submit | JWT scope `vat.submit`, correct URL, JSON body, `Authorization` + `Gov-*` headers |
| Success response | mocked enriched JSON with `receiptFieldsFromHmrcResponseHeaders` returned |
| Missing VRN | validation error |
| Connector error | `hmrc.not_connected` surfaced as `ValidationError` |

### 7. Tests — `test_vat.py`

- [x] `submit_tax_return` calls `submit_hmrc_vat_return` with validated payload
- [x] `parse_submit_vat_return_receipt` maps enriched JSON to `VATReturnSubmissionReceipt`
- [x] `submission_receipt_json` stores connector response as-is
- [x] Empty string receipt fields handled correctly
- [x] Validation errors still raised before connector call

### 8. Tests — DocType `test_mtd_vat_return.py` (new or extend)

- [x] Submission integration tests implemented with mocked `submit_hmrc_vat_return` (see table below)

Add submission integration tests with mocked connector:

| Test | Asserts |
|------|---------|
| `send_vat_return_to_hmrc` success | status → `Sent To HMRC`; receipt fields populated; doc submitted |
| Invalid status guard | cannot submit when not `Return Prepared` |
| Connector failure | exception propagated; status unchanged |
| Receipt JSON shape | `submission_receipt_json` is connector enriched JSON (includes `receiptFieldsFromHmrcResponseHeaders`) |

Mock target: `submit_hmrc_vat_return` (prefer mocking connector helper for consistency with obligation sync tests).

### 9. Spec updates

- [x] Update [07-vat-return-submission.md](../07-vat-return-submission.md):
  - Connector route + JWT `vat.submit`
  - Fraud headers via `FraudPreventionHeaderBuilderFactory`
  - Receipt fields from `receiptFieldsFromHmrcResponseHeaders` in success JSON
  - `submission_receipt_json` stored as-is from connector
  - Remove direct HMRC / `http_client` references for submit path
- [x] Update [11-hmrc-connector-vat-proxy.md](../11-hmrc-connector-vat-proxy.md):
  - Move submit from “Planned” to “Implemented”
  - Document `submit_hmrc_vat_return` and enriched success JSON shape
- [x] Update [09-known-gaps.md](../09-known-gaps.md) if submit migration closes a listed gap

---

## Acceptance criteria

- [x] `submit_hmrc_vat_return` calls `POST /api/v1/hmrc/vat/{vrn}/returns` with JWT `vat.submit` and `Gov-*` headers
- [x] `HMRCVATClient.submit_tax_return` validates locally then delegates to connector
- [x] `mtd_vat_return.send_vat_return_to_hmrc` unchanged at call site; receipt fields populated on success
- [x] `receipt_id`, `receipt_timestamp`, `correlation_id` populated from `receiptFieldsFromHmrcResponseHeaders`
- [x] `submission_receipt_json` stores full connector success JSON as-is
- [x] `run_in_hmrc_sandbox` removed from public API surface and test console
- [x] Connector errors surface raw `code: message`
- [x] Python tests cover connector helper, `vat.py` delegation/parsing, and DocType submission behavior
- [x] Specs `07` and `11` updated

## Verification

- [ ] Run targeted tests:
  - `making_tax_digital.making_tax_digital.doctype.mtd_general_settings.test_mtd_connector`
  - `making_tax_digital.api.mtd.test_vat`
  - `making_tax_digital.making_tax_digital.doctype.mtd_vat_return.test_mtd_vat_return` (submission cases)
- [ ] Run all app tests when Docker container ID/name and site name are available
- [ ] Manual: prepare return → submit from MTD VAT Return form → verify receipt section and status `Sent To HMRC`

## Implementation order

1. Complete **mtd_connector Task 46** (enrich success JSON with receipt fields)
2. Implement Frappe steps 1, 2, 4–5
3. Add tests (steps 6–8)
4. Update specs (step 9)
