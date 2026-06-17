# Obligation Sync Spec

## Objective
Keep local `MTD VAT Return` obligations aligned with HMRC obligations while preserving valid local workflow states.

## Current Modules
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/obligation_sync.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/mtd_vat_return.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/mtd_general_settings.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/mtd_connector.py` (`fetch_hmrc_obligations`)
- `making_tax_digital/api/mtd/vat.py` (`HMRCVATClient.fetch_obligations` delegates to connector)

## Related Specs
- [11-hmrc-connector-vat-proxy.md](11-hmrc-connector-vat-proxy.md) — obligations connector API (`GET /api/v1/hmrc/vat/{vrn}/obligations`)

## Functional Requirements
1. Sync should process all companies that have `Company MTD Setting`.
2. Sync date range should be derived from settings (`obligation_sync_lookback_years`) and current date.
3. `should_sync_obligations` should return true when last sync exceeds configured warning threshold.
4. Obligations must be fetched via **mtd_connector** `GET /api/v1/hmrc/vat/{vrn}/obligations` with:
   - JWT scope `vat.read`
   - Required query params `from` and `to` (`YYYY-MM-DD`)
   - Server-built `Gov-*` fraud-prevention headers forwarded on the connector request
5. Connector returns passthrough HMRC JSON (`{ "obligations": [...] }`); local sync logic is unchanged.
6. For each HMRC obligation:
   - Create local obligation record when absent.
   - Update local obligation data when HMRC data changed.
   - Map HMRC status to local status with preservation rules.
7. HMRC `F` must force local status `Fulfilled`.
8. HMRC `O` must not downgrade local `Return Prepared` or `Sent To HMRC`.
9. Partial failures across companies should report failed companies and not discard successful updates.

## Extension Guidance
1. Keep HMRC obligation-to-local status mapping centralized in the return domain logic.
2. Keep date-range derivation and sync decision rules centralized in sync settings logic.
3. Avoid duplicating sync orchestration across multiple entry points.
4. Route all obligation fetch paths through `fetch_hmrc_obligations` (sync and test console via `HMRCVATClient.fetch_obligations`).

## Security Considerations
1. Sync operations use the company VRN and site connector signing keys; HMRC tokens remain on the connector.
2. Failure logs should contain operational diagnostics without leaking sensitive token or key material.
3. Bulk sync error handling must avoid silently masking company-level failures.
4. List-view sync passes browser-sourced custom headers; Frappe builds `Gov-*` headers from the active request context before calling the connector.

## Edge Cases
- Company without HMRC connection (`409 hmrc.not_connected`) fails while others succeed.
- VRN not entitled (`403 auth.vrn_forbidden`).
- Transient token refresh failure (`503 hmrc.token_refresh_unavailable`) — retry later.
- Permanent token refresh failure (`503 hmrc.token_refresh_failed`) — user must reconnect via OAuth.
- HMRC obligation payload changes due/received dates only.
- HMRC temporarily returns status transitions that conflict with prior local assumptions.

## Acceptance Criteria
1. Sync summary returns `updated`, `unupdated`, and failure signal for `failed`.
2. `obligation_last_sync` is updated only when sync completes without company-level failures.
3. Existing tests for status mapping and change detection pass (mocking `fetch_hmrc_obligations`).
4. No development-only date override in obligation sync; date range always comes from `obligation_sync_lookback_years`.
