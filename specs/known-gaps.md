# Known Gaps

## Objective
Track known functional and quality gaps that should be addressed in upcoming implementation cycles.

## Functional Gaps
1. Token liveness validation is incomplete and needs robust expiry-aware checks. Looks like frappe connected app is already doing this. But still need to verify.
2. HMRC submit payload formatting constraints (especially numeric precision and whole-number rules) need stricter enforcement.
3. Obligation sync contains development-environment-specific date override behavior that should be explicitly controlled.

## Test Coverage Gaps
1. Placeholder doctype tests should be converted into behavior-focused tests:
   - `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/test_company_mtd_setting.py`
   - `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/test_mtd_general_settings.py`
   - `making_tax_digital/making_tax_digital/doctype/mtd_vat_return_entry/test_mtd_vat_return_entry.py`
   - `making_tax_digital/making_tax_digital/doctype/latest_2fa_user_login/test_latest_2fa_user_login.py`
2. Add stronger integration coverage for:
   - return preparation data lineage and regeneration
   - submission receipt persistence and state transitions
   - sync behavior across partial company failures

## Tracking Rule
- When a gap is resolved, update this file and add corresponding acceptance tests under the relevant test suites.

