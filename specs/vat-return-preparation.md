# VAT Return Preparation Spec

## Objective
Generate a defensible VAT return from ERP accounting data, with traceable evidence records and HMRC-compliant box totals.

## Current Modules
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return/mtd_vat_return.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_vat_return_entry/mtd_vat_return_entry.py`
- `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/box_settings.py`
- `making_tax_digital/report_utils/vat/*`
- `making_tax_digital/making_tax_digital/report/mtd_box_setting_report/*`

## Functional Requirements
1. Preparation is allowed only for returns not already sent/fulfilled.
2. Company box settings must exist and mandatory fetch boxes must have non-empty filters.
3. For each fetch-type box:
   - Query GL/invoice data using stored filter + return date range.
   - Compute row amounts using box-specific debit/credit direction.
   - Persist evidence rows as submitted `MTD VAT Return Entry` records.
4. Calculated boxes:
   - Box 3 = Box 1 + Box 2
   - Box 5 = absolute(Box 3 - Box 4)
5. Apply HMRC rounding policy:
   - Boxes 6-9 whole-number amounts represented with `.00`
   - Other boxes support 2 decimal places
6. Save box settings snapshot and set status to `Return Prepared`.
7. Repeat preparation must regenerate entries from scratch (delete then insert).

## Extension Guidance
1. Keep HMRC box metadata, key semantics, and calculation direction centralized in box-settings domain logic.
2. Any change to report SQL ordering must preserve hierarchy rendering assumptions for tree output.
3. Avoid duplicating amount-calculation and rounding logic outside shared VAT report utilities.

## Security Considerations
1. Preparation should only process data authorized within the selected company context.
2. Evidence persistence should preserve auditability without exposing unrelated sensitive fields.
3. Failures during regeneration should not leave partially inconsistent return evidence state.

## Non-Goals
- Altering ERP accounting records.
- Supporting custom box formulas beyond defined metadata without spec changes.

## Edge Cases
- Non-mandatory fetch box has no filter.
- Duplicate GL row expansion from joins: box/account totals must avoid double-counting per box+GL entry.
- Large dataset performance and report rendering order dependencies.

## Acceptance Criteria
1. Prepared return fields match computed box totals.
2. Evidence rows are present and tied to the return.
3. Report tree renders in correct Box -> Account -> GL Entry -> Item hierarchy.
4. Re-prepare replaces prior evidence rows and updates totals deterministically.
