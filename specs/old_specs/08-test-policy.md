# Test Policy

## Objective
Define minimum automated coverage needed to safely evolve MTD VAT behavior.

## Existing Strong Coverage
- Fraud prevention:
  - Header builder
  - Display validator
  - IP chain analyzer
  - Server public IP resolver
  - MFA login header
- MTD Connector integration:
  - `making_tax_digital/api/subscription/test_connector_subscription.py` (subscription, challenge callback, key rotation)
  - `making_tax_digital/api/mtd/test_vat.py` (`HMRCVATClient` delegation, OAuth, obligations, submit, lookup)
  - `making_tax_digital/imorphr_mtd_connector/test_mtd_connector.py` (connector infra, obligations, VAT proxy HTTP)
  - `making_tax_digital/imorphr_mtd_connector/test_mtd_connector_error_parser.py` (connector error envelope parsing and user-facing formatting)
- Obligation sync and VAT return status mapping:
  - `test_mtd_vat_return.py`
  - `test_obligation_sync_for_company.py`
  - `test_obligation_sync_for_all_companies.py`
- Box setting utilities:
  - `test_box_settings.py`

## Coverage Priorities
- Placeholder tests need real cases:
  - `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/test_company_mtd_setting.py`
  - `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/test_mtd_general_settings.py`
  - `making_tax_digital/making_tax_digital/doctype/mtd_vat_return_entry/test_mtd_vat_return_entry.py`
  - `making_tax_digital/making_tax_digital/doctype/latest_2fa_user_login/test_latest_2fa_user_login.py`
- Migrate remaining direct HMRC VAT client methods to mtd_connector (returns fetch) with connector tests.
- Return preparation integration tests covering:
  - data extraction
  - entry regeneration
  - rounding and calculated boxes
- Submission integration tests covering receipt persistence and state transition.
- Strict money formatting/validation test coverage for HMRC submit payload constraints.

## Required Test Categories For New Changes
1. Unit tests for pure logic (mapping, calculations, parsing, validation).
2. DocType behavior tests for lifecycle methods (`before_save`, `before_submit`, status guards).
3. API-level tests for whitelisted endpoints and error surfacing.
4. Regression tests when fixing any TODO/known gap called out in specs.

## Done Criteria (Testing)
1. New behavior has at least one success-path and one failure-path automated test.
2. Modified status transition code has explicit regression tests.
3. Changes to fraud headers include validation or builder tests.
4. Test names describe business behavior, not implementation detail.
