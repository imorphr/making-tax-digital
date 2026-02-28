# Company Box Filter Settings Spec

## Objective
Define how company-specific HMRC VAT box filters are configured, validated, stored, and consumed during return preparation.

## Use Case
1. User configures filters for fetch-type boxes: Box 1, Box 2, Box 4, and Box 6 to Box 9.
2. User is presented with a report-driven filter UI where they select values to fetch records for a specific box.
3. Selected filters are saved against that box in company settings, but `company` and the date range are not saved.
   - Saving `company` is not necessary because the filter settings already belong to a specific company.
   - The date range is not saved because it changes according to the VAT return period during preparation.
4. During actual VAT return preparation, the saved filters are reused as-is for each box.
5. Only the date range is changed at preparation time according to the return tax period.

## Current Modules
- `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/company_mtd_setting.py`
- `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/box_settings.py`
- `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/api.py`
- `making_tax_digital/making_tax_digital/doctype/company_mtd_setting/company_mtd_setting.js`
- `making_tax_digital/making_tax_digital/report/mtd_box_setting_report/*`
- `making_tax_digital/templates/includes/box_settings_table.html`

## Functional Requirements
1. A company must have its own `Company MTD Setting` record where box-wise VAT filter settings are maintained.
2. When a company setting is created or validated, the system must ensure all supported HMRC VAT boxes are available in that setup.
3. For fetch-based boxes, the user must be able to choose report filters and save them as the default configuration for that box.
4. Boxes that depend on fetched data must not be considered properly configured unless the required filters are present.
5. When the user saves box filters, the system must keep only the meaningful business filters needed to fetch VAT data later. The system must not save temporary report values such as `company` and date range fields, because company is already implied by the setting itself and the date range must come from the selected VAT return period.
7. Saved box filter settings must be stored in `box_settings_json` field of `Company MTD Setting` document type, and html presentation for this json should also be stored in `box_settings_html` field. UI will use this `box_settings_html` field to show filter settings on the sceen. That is why always `box_settings_json` and `box_settings_html` should be in sync.
8. During VAT return preparation, the system must read the saved filters for the selected company and apply them box by box.
9. During VAT return preparation, the system must reuse the saved filters but replace the date range with the dates from the VAT return period being prepared.

## Security Considerations
1. Box filter update APIs must enforce company and box-key presence.
2. Filter payload handling must avoid accepting unsafe/unexpected runtime keys.
3. Saved filters should remain company-scoped and not leak cross-company configuration.

## Edge Cases
- Missing company setting for requested company.
- Missing box key or invalid box key in API call.
- Fetch box with empty filter vs calculated box with no filter.
- Partial/legacy JSON payloads missing new box keys.

## Acceptance Criteria
1. All box keys exist in stored settings after validation/normalization.
2. Mandatory fetch boxes fail validation when filters are absent/empty.
3. Filter updates persist only allowed fields and keep JSON+HTML synchronized.
4. Return preparation reads company filters and applies them per box.
