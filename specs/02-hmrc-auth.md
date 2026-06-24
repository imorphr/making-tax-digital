# HMRC Auth Spec

## Objective
Provide secure, predictable access to HMRC VAT APIs via the external `mtd_connector` service. Frappe holds site connector configuration and per-company VRN mapping; the connector owns HMRC OAuth tokens and refresh.

## Current Modules
- `making_tax_digital/api/mtd/vat.py` (`HMRCVATClient` and whitelisted HMRC VAT APIs, including OAuth)
- `making_tax_digital/imorphr_mtd_connector/mtd_connector.py` (internal Frappe client for the Imorphr mtd_connector service)
- `making_tax_digital/imorphr_mtd_connector/mtd_connector_error_parser.py` (`MTDConnectorErrorParser` for connector error envelope parsing and user-facing formatting)
- `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/mtd_general_settings.py`
- `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/company_mtd_setting.py`
- `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/company_mtd_setting.js`
- `making_tax_digital/www/mtd_test_api.html` (sandbox HMRC VAT API test console)

## Related Specs
- [11-hmrc-connector-vat-proxy.md](11-hmrc-connector-vat-proxy.md) — connector VAT proxy routes, JWT scopes, fraud headers
- [10-mtd-connector-subscription.md](10-mtd-connector-subscription.md) — site subscription and connector keys

## Functional Requirements
1. Site connector configuration (URL, tenant ID, plan ID, signing keys) must be complete before HMRC VAT proxy calls.
2. Each company VRN is resolved from `Company.tax_id`; connector does not store company codes.
3. HMRC OAuth is started via connector `POST /api/v1/hmrc/vat/{vrn}/oauth/start` (JWT scope `oauth.manage`) with HMRC scopes `read:vat write:vat` (required for obligations, returns, and check-vrn).
4. HMRC connection status is read via connector `GET /api/v1/hmrc/vat/{vrn}/connection-status` (JWT scope `oauth.read`).
5. Connection status UI on `Company MTD Setting` must show live connector `status`:
   - `connected` → **Connected** (green)
   - `not_connected` → **Not Connected** (red)
   - `blocked` → **Blocked** (red) — VRN registered but over subscription `quantity`
   - `unknown` → **Unable to check** (grey) — Frappe-local degrade when the status probe fails
6. When `status` is `not_connected`, the form must offer **Connect HMRC**.
7. When `status` is `connected`, the form must offer **Reconnect HMRC** (same OAuth start flow).
8. When `status` is `blocked` or `unknown`, do **not** show Connect HMRC or Reconnect HMRC.
9. When `get_hmrc_connection_status` returns `status: "connected"` and `hmrc_environment: "sandbox"`, `Company MTD Setting` must offer **Open MTD Test Console** (navigates to `/mtd_test_api?company={company}`).
10. **Open MTD Test Console** must **not** be shown when `hmrc_environment` is `"production"`, when `status` is not `connected`, or when connection-status probing degrades to `unknown`. Visibility must **not** depend on Frappe `developer_mode`.
11. HMRC access tokens must never be stored in Frappe; connector encrypts tokens in `hmrc_token_store`.
12. Protected HMRC VAT calls must fail with actionable connector error codes/messages when the VRN is not connected, not entitled, or subscription is inactive.

## Extension Guidance
1. Add new HMRC VAT proxy integrations in `imorphr_mtd_connector/mtd_connector.py` and reuse `MTDConnectorHTTPClient`, JWT helpers, and `_build_hmrc_vat_jwt_headers`.
2. Keep connector response shaping and error translation centralized in `MTDConnectorErrorParser` / `MTDConnectorHTTPClient`, not duplicated in callers.
3. Expose only explicit client entry points as whitelisted APIs in `api/mtd/vat.py` (and `api/subscription/connector_subscription.py` for subscription) where browser access is required.

## Security Considerations
1. Never expose connector private keys, raw JWTs, or HMRC access tokens to the browser.
2. All connector HMRC VAT calls that require authentication must be signed on the Frappe backend.
3. Fraud-prevention `Gov-*` headers for VAT proxy calls are built server-side via `FraudPreventionHeaderBuilderFactory` and forwarded to the connector.
4. Auth and setup errors should be specific but must not leak secret values.

## Edge Cases
- Company exists but has no `Company MTD Setting`.
- Company has no `tax_id` (VRN) — degrade to `status: "not_connected"`.
- Connector config incomplete or subscription not `ACTIVE` / `UNDER_GRACE_PERIOD` — status probe degrades to `status: "unknown"`.
- VRN over subscription `quantity` — connection-status returns HTTP `200` with `status: "blocked"` (not `403 auth.vrn_forbidden` on this route).
- Token row missing — connection-status returns `status: "not_connected"` (not `409 hmrc.not_connected` on this route).
- Permanent token refresh failure on VAT routes (`503 hmrc.token_refresh_failed`) — separate from connection-status probe.
- Connector deployment is production (`hmrc_environment: "production"`) — Test Console hidden even when `status` is `connected`.
- Connection-status probe fails — degraded `{ status: "unknown" }` — Test Console hidden; no Connect/Reconnect actions.

## Acceptance Criteria
1. `get_hmrc_connection_status` (whitelisted on `api/mtd/vat.py`) returns connector passthrough fields including `status` (`not_connected` \| `connected` \| `blocked`) and `hmrc_environment` on success; degrades to `status: "unknown"` on errors; local missing VRN returns `status: "not_connected"`.
2. `start_hmrc_oauth` (whitelisted on `api/mtd/vat.py`) returns an HMRC `authorization_url` for browser redirect.
3. VAT proxy calls use JWT with the scope required by the connector route and include fraud-prevention headers.
4. Error messages surface connector `code` and `message` without exposing secrets.
5. Company MTD Setting UI reflects live connection `status` and offers Connect / Reconnect actions only for `not_connected` and `connected` respectively.
6. Company MTD Setting shows **Open MTD Test Console** only when `status` is `connected` and `hmrc_environment` is `sandbox`.
7. Company MTD Setting shows a short help note when `status` is `blocked` (over subscription quantity).
