# HMRC Auth Spec

## Objective
Provide secure, predictable access to HMRC APIs via Frappe Connected App per company.

## Current Modules
- `making_tax_digital/install.py`
- `making_tax_digital/hmrc_config.py`
- `making_tax_digital/api/mtd/auth.py`
- `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/company_mtd_setting.py`

## Functional Requirements
1. App install must ensure an `MTD` Connected App exists with environment-appropriate endpoints and scopes.
2. Each company must map to exactly one `Connected App` through `Company MTD Setting.mtd_connection`.
3. OAuth initiation must require both `company_name` and `success_uri`.
4. HMRC access token retrieval must be non-public and derived from Connected App token cache.
5. Token liveness must be validated before use; expired/inactive token must be treated as unavailable.
6. HMRC API calls must fail with actionable user-facing errors when token is missing or invalid.

## Extension Guidance
1. Add new HMRC endpoint integrations in the HMRC integration layer and reuse the shared HTTP client abstraction.
2. Keep HMRC response shaping and API error translation centralized in the HTTP client path, not duplicated in callers.
3. Expose only explicit client entry points as whitelisted APIs.

## Security Considerations
1. Never expose raw access-token retrieval as a public API endpoint.
2. Any protected HMRC call must verify usable token availability before request execution.
3. Setup and auth errors should be specific but should not leak secret values.

## Edge Cases
- Company exists but has no `Company MTD Setting`.
- `Company MTD Setting` exists but no `mtd_connection`.
- Token cache row exists but token is expired, malformed, or unreadable.

## Acceptance Criteria
1. `has_alive_mtd_auth_token` returns `false` when token is absent or expired.
2. Protected HMRC calls do not proceed with stale tokens.
3. Error messages clearly indicate whether setup issue is company mapping, connection config, or token state.
4. Production vs development endpoints are selected only from centralized HMRC config.
