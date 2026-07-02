# Known Gaps

## Objective
Track known functional and quality gaps that should be addressed in upcoming implementation cycles.

## Functional Gaps
1. Remaining HMRC VAT routes (fetch return, liabilities, payments, penalties) still use direct HMRC client paths; migrate to mtd_connector per [11-hmrc-connector-vat-proxy.md](11-hmrc-connector-vat-proxy.md).
2. HMRC submit payload formatting constraints (especially numeric precision and whole-number rules) need stricter enforcement.

## Test Coverage Gaps
1. Placeholder doctype tests should be converted into behavior-focused tests:
   - `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/test_company_mtd_setting.py`
   - `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/test_mtd_general_settings.py`
   - `making_tax_digital/making_tax_digital/doctype/mtd_vat_return_entry/test_mtd_vat_return_entry.py`
   - `making_tax_digital/making_tax_digital/doctype/latest_2fa_user_login/test_latest_2fa_user_login.py`
2. Add stronger integration coverage for:
   - return preparation data lineage and regeneration
   - submission receipt persistence and state transitions
   - sync behavior across partial company failures with real connector error codes

## Resolved (recent)
- Obligation sync development-environment date override — removed; sync uses `obligation_sync_lookback_years` only.
- Obligation fetch via direct HMRC — replaced with `fetch_hmrc_obligations` through mtd_connector.
- VAT return submit via direct HMRC — replaced with `submit_hmrc_vat_return` through mtd_connector.
- VAT check VRN via direct HMRC — replaced with `check_hmrc_vrn` through mtd_connector.
- HMRC auth via Frappe Connected App — replaced with mtd_connector OAuth and connection-status APIs.

## Tracking Rule
- When a gap is resolved, update this file and add corresponding acceptance tests under the relevant test suites.
