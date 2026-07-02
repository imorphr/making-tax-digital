# HMRC Connector VAT Proxy

## Objective
Document how this Frappe app calls HMRC VAT APIs through `mtd_connector` instead of direct HMRC HTTP.

**Connector spec index:** `/home/vishal/projects/imorphr/elixir/mtd_connector/specs/10_00_hmrc_mtd_vat_overview.md`

## Current Modules
- `making_tax_digital/imorphr_mtd_connector/mtd_connector.py` (internal Frappe client for the Imorphr mtd_connector service)
- `making_tax_digital/api/mtd/fraud_prevention/fraud_prevention_header_builder.py`
- `making_tax_digital/api/mtd/vat.py` (whitelisted HMRC VAT APIs and `HMRCVATClient`; obligations, submit, check-vrn, OAuth, and fraud feedback)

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

Helper: `_build_hmrc_vat_jwt_headers` in `imorphr_mtd_connector/mtd_connector.py`. Forwards inbound `Gov-Test-Scenario` when present (sandbox test scenarios).

## Implemented Routes

| Frappe helper | Connector route | JWT scope | Notes |
|---------------|-----------------|-----------|-------|
| `get_hmrc_connection_status(company)` via `api/mtd/vat.py` | `GET /api/v1/hmrc/vat/{vrn}/connection-status` | `oauth.read` | Whitelisted; UI status probe; passthrough includes `hmrc_environment`; internal: `fetch_hmrc_connection_status` |
| `start_hmrc_oauth(company)` via `api/mtd/vat.py` | `POST /api/v1/hmrc/vat/{vrn}/oauth/start` | `oauth.manage` | Whitelisted; returns `authorization_url`; internal: `start_hmrc_oauth_for_company` |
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
- Errors: same connector envelope as other VAT routes (`MTDConnectorErrorParser` → `frappe.throw` with `message (code)` formatting).

### VAT check VRN
- Path: `{requester_vrn}` defaults to company VRN when omitted; `{target_vrn}` required (defaults to company VRN in `HMRCVATClient.lookup` when omitted).
- Response: passthrough HMRC lookup JSON (includes `consultationNumber` when returned).

### Connection status
- Success response passthrough: `{ vrn, status, hmrc_environment }` per mtd_connector `10_07`.
  - `status`: `not_connected` \| `connected` \| `blocked` (replaces boolean `connected`).
  - `blocked`: VRN in registry but `index >= quantity` (over entitlement).
- Frappe UI on `Company MTD Setting` uses `status` for labels, actions, and help copy:
  - `connected` → Reconnect HMRC; **Open MTD Test Console** when `hmrc_environment === "sandbox"`.
  - `not_connected` → Connect HMRC.
  - `blocked` → no HMRC actions; short over-limit help note.
  - `unknown` → Frappe-local degrade on probe failure; no HMRC actions; **Unable to check** label.

## Planned Routes (not yet migrated from direct HMRC)
- `GET /api/v1/hmrc/vat/{vrn}/returns/{period_key}` — fetch return (`vat.read`)
- Liabilities, payments, penalties — out of connector scope for current phase

## Callers
| Caller | Method used | UI actions |
|--------|-------------|------------|
| `obligation_sync.sync_obligations_for_company` | `fetch_hmrc_obligations` | — |
| `HMRCVATClient.fetch_obligations` | `fetch_hmrc_obligations` (after local validation) | — |
| `HMRCVATClient.submit_tax_return` | `submit_hmrc_vat_return` (after local validation) | — |
| `HMRCVATClient.lookup` | `check_hmrc_vrn` | — |
| `MTDVATReturn.send_vat_return_to_hmrc` | `HMRCVATClient.submit_tax_return` | — |
| `company_mtd_setting.js` | `get_hmrc_connection_status`, `start_hmrc_oauth` | Connect / Reconnect HMRC by `status`; Open MTD Test Console when `status === "connected"` and `hmrc_environment === "sandbox"` |
| MTD VAT Return list sync | `sync_obligations` → per-company `fetch_hmrc_obligations` | — |

## Error Handling
- Connector errors use the standard envelope from mtd_connector (`error.code`, `error.message`, optional `correlation_id`, `retry_after_seconds`, and `details`).
- `MTDConnectorHTTPClient` delegates error parsing to `MTDConnectorErrorParser` in `imorphr_mtd_connector/mtd_connector_error_parser.py`.
- User-facing errors are thrown via `frappe.throw(message, title=...)` with a meaningful modal title. Multi-line messages use `as_list=True` so each line renders on its own row in the Frappe dialog.
- When both `details.hmrc_code` and `details.hmrc_message` are present, the HMRC line is shown first, then the connector line, then up to 10 `details.hmrc_errors` items. Each user-facing line uses `message (code)` formatting; include `path` in parentheses when present (for example `The provided VRN is invalid (VRN_INVALID, /vrn)`).
- Other supported `details` shapes: `fields` (validation), `oauth_error` / `oauth_error_description`, and top-level `retry_after_seconds`.
- `details.hmrc_extra` is not shown to users.
- `correlation_id` is logged only, not shown in the user message.
- Errors without displayable `details` use the same single-line `message (code)` format.
- Bulk obligation sync catches per-company exceptions and lists failed companies (existing pattern).
- `get_hmrc_connection_status` degrades to `status: "unknown"` on errors (UI probe only); missing VRN degrades to `status: "not_connected"`.

## Acceptance Criteria
1. Obligation sync and `HMRCVATClient.fetch_obligations` do not call HMRC directly.
2. `HMRCVATClient.submit_tax_return` and `HMRCVATClient.lookup` do not call HMRC directly.
3. Obligations, submit, and check-vrn connector requests use correct JWT scopes and forward `Gov-*` headers.
4. OAuth and connection-status flows use documented connector routes and scopes.
5. Unit tests cover obligations and submit URL construction, JWT scope, fraud header forwarding, receipt parsing, and error surfacing.
