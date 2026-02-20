# Obligation Sync Spec

## Objective
Keep local `MTD VAT Return` obligations aligned with HMRC obligations while preserving valid local workflow states.

## Current Modules
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/obligation_sync.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/mtd_vat_return.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/mtd_general_settings.py`

## Functional Requirements
1. Sync should process all companies that have `Company MTD Setting`.
2. Sync date range should be derived from settings (`obligation_sync_lookback_years`) and current date.
3. `should_sync_obligations` should return true when last sync exceeds configured warning threshold.
4. For each HMRC obligation:
   - Create local obligation record when absent.
   - Update local obligation data when HMRC data changed.
   - Map HMRC status to local status with preservation rules.
5. HMRC `F` must force local status `Fulfilled`.
6. HMRC `O` must not downgrade local `Return Prepared` or `Sent To HMRC`.
7. Partial failures across companies should report failed companies and not discard successful updates.

## Extension Guidance
1. Keep HMRC obligation-to-local status mapping centralized in the return domain logic.
2. Keep date-range derivation and sync decision rules centralized in sync settings logic.
3. Avoid duplicating sync orchestration across multiple entry points.

## Security Considerations
1. Sync operations must run using the mapped company HMRC connection context.
2. Failure logs should contain operational diagnostics without leaking sensitive token details.
3. Bulk sync error handling must avoid silently masking company-level failures.

## Edge Cases
- Company without valid HMRC auth fails while others succeed.
- HMRC obligation payload changes due/received dates only.
- HMRC temporarily returns status transitions that conflict with prior local assumptions.

## Acceptance Criteria
1. Sync summary returns `updated`, `unupdated`, and failure signal for `failed`.
2. `obligation_last_sync` is updated only when sync completes without company-level failures.
3. Existing tests for status mapping and change detection pass.
4. Environment-specific date overrides (development-only behavior) are explicitly documented or removed behind a feature flag.
