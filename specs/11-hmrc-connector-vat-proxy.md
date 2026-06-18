# HMRC Connector VAT Proxy

## Objective
Document how this Frappe app calls HMRC VAT APIs through `mtd_connector` instead of direct HMRC HTTP.

**Connector spec index:** `/home/vishal/projects/imorphr/elixir/mtd_connector/specs/10_00_hmrc_mtd_vat_overview.md`

## Current Modules
- `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/mtd_connector.py`
- `making_tax_digital/api/mtd/fraud_prevention/fraud_prevention_header_builder.py`
- `making_tax_digital/api/mtd/vat.py` (obligations, submit, and check-vrn delegated; other routes pending)

## Identity and Configuration
| Concept | Source in Frappe |
|---------|------------------|
| VRN | `Company.tax_id` for the selected company |
| Connector base URL | `MTD General Settings.mtd_connector_url` |
| Tenant ID | `MTD General Settings.mtd_connector_tenant_id` |
| Plan ID | `MTD General Settings.mtd_connector_plan_id` |
| JWT signing | `mtd_connector_key_id` + `mtd_connector_private_key` (Password field) |

Company-to-VRN mapping is client-side only; the connector does not accept `company_code`.

## JWT and Fraud Headers
All HMRC VAT proxy calls from Frappe to the connector:
1. Sign an RS256 JWT with `tenant_id`, `plan_id`, route-specific `scope`, `iss`, `iat`, `exp`, `jti`.
2. Build allowlisted `Gov-*` headers via `FraudPreventionHeaderBuilderFactory` on the Frappe backend.
3. Send `Authorization: Bearer <jwt>` plus `Gov-*` headers on the connector HTTP request.
4. Never return private keys, raw JWTs, or HMRC tokens to the browser.

Helper: `_build_hmrc_vat_jwt_headers` in `mtd_connector.py`.

## Implemented Routes

| Frappe helper | Connector route | JWT scope | Notes |
|---------------|-----------------|-----------|-------|
| `get_hmrc_connection_status(company)` | `GET /api/v1/hmrc/vat/{vrn}/connection-status` | `oauth.read` | Whitelisted; UI status probe |
| `start_hmrc_oauth(company)` | `POST /api/v1/hmrc/vat/{vrn}/oauth/start` | `oauth.manage` | Whitelisted; returns `authorization_url` |
| `fetch_hmrc_obligations(company, from, to, status?)` | `GET /api/v1/hmrc/vat/{vrn}/obligations` | `vat.read` | Internal; used by obligation sync and `HMRCVATClient.fetch_obligations` |
| `submit_hmrc_vat_return(company, return_data)` | `POST /api/v1/hmrc/vat/{vrn}/returns` | `vat.submit` | Internal; used by `HMRCVATClient.submit_tax_return` |
| `check_hmrc_vrn(company, target_vrn, requester_vrn?)` | `GET /api/v1/hmrc/vat/{requester_vrn}/check-vrn/{target_vrn}` | `vat.read` | Internal; used by `HMRCVATClient.lookup` |
| `fetch_hmrc_fraud_prevention_header_feedback(company)` | `GET /api/v1/hmrc/vat/{vrn}/fraud-prevention-header-feedback` | `vat.read` | Internal; used by `HMRCVATClient.get_fraud_prevention_header_feedback`; no `Gov-*` headers |

### Obligations fetch
- Query: `from`, `to` required (`YYYY-MM-DD`); optional `status` (`O` / `F`).
- Response: passthrough HMRC `{ "obligations": [...] }`.
- Errors: `409 hmrc.not_connected`, `403 auth.vrn_forbidden`, `503 hmrc.token_refresh_*`, `422 hmrc.validation_failed`, etc.

### VAT return submit
- Request body: HMRC return schema only (validated in `HMRCVATClient.submit_tax_return` before connector call).
- Success response: connector enriched JSON with HMRC body fields at root plus nested `receiptFieldsFromHmrcResponseHeaders` (`receiptId`, `receiptTimestamp`, `correlationId`). Missing upstream HMRC headers arrive as `""`.
- Frappe stores the full success JSON in `submission_receipt_json` as-is.
- Errors: same connector envelope as other VAT routes (`frappe.throw("code: message")`).

### VAT check VRN
- Path: `{requester_vrn}` defaults to company VRN when omitted; `{target_vrn}` required (defaults to company VRN in `HMRCVATClient.lookup` when omitted).
- Response: passthrough HMRC lookup JSON (includes `consultationNumber` when returned).
- OAuth at connect time must include `read:vat-registered-companies` in `HMRC_OAUTH_SCOPES`.

## Planned Routes (not yet migrated from direct HMRC)
- `GET /api/v1/hmrc/vat/{vrn}/returns/{period_key}` — fetch return (`vat.read`)
- Liabilities, payments, penalties — out of connector scope for current phase

## Callers
| Caller | Method used |
|--------|-------------|
| `obligation_sync.sync_obligations_for_company` | `fetch_hmrc_obligations` |
| `HMRCVATClient.fetch_obligations` | `fetch_hmrc_obligations` (after local validation) |
| `HMRCVATClient.submit_tax_return` | `submit_hmrc_vat_return` (after local validation) |
| `HMRCVATClient.lookup` | `check_hmrc_vrn` |
| `MTDVATReturn.send_vat_return_to_hmrc` | `HMRCVATClient.submit_tax_return` |
| `company_mtd_setting.js` | `get_hmrc_connection_status`, `start_hmrc_oauth` |
| MTD VAT Return list sync | `sync_obligations` → per-company `fetch_hmrc_obligations` |

## Error Handling
- Connector errors use envelope `error.code` / `error.message`; `MTDConnectorHTTPClient` surfaces them via `frappe.throw`.
- Bulk obligation sync catches per-company exceptions and lists failed companies (existing pattern).
- `get_hmrc_connection_status` degrades to `connected: false` on errors (UI probe only).

## Acceptance Criteria
1. Obligation sync and `HMRCVATClient.fetch_obligations` do not call HMRC directly.
2. `HMRCVATClient.submit_tax_return` and `HMRCVATClient.lookup` do not call HMRC directly.
3. Obligations, submit, and check-vrn connector requests use correct JWT scopes and forward `Gov-*` headers.
4. OAuth and connection-status flows use documented connector routes and scopes.
5. Unit tests cover obligations and submit URL construction, JWT scope, fraud header forwarding, receipt parsing, and error surfacing.
