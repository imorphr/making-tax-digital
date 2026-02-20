# Company Box Filter Settings Spec

## Objective
Define how company-specific HMRC VAT box filters are configured, validated, stored, and consumed during return preparation.

## Use Case
1. User configures filters for fetch-type boxes: Box 1, Box 2, Box 4, and Box 6 to Box 9.
2. User is presented with a report-driven filter UI where they select values to fetch records for a specific box.
3. Selected filters are saved against that box in company settings.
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
1. Company configuration ownership:
   - Each company has one `Company MTD Setting` record.
   - Each company uses a unique MTD connection assignment.
2. Box definition and initialization:
   - Box metadata and keys are centrally defined.
   - Default settings are initialized for all supported boxes.
3. Filter validation and persistence:
   - Mandatory fetch-type boxes must have non-empty filters.
   - Saved filter payload must contain only allowed filter fields.
   - Runtime/report-only keys (`company`, date fields, and other transient keys) must be excluded before save.
4. Representation consistency:
   - `box_settings_json` is the source of truth.
   - Rendered HTML view must stay synchronized with saved JSON settings.
5. Consumption during return preparation:
   - Preparation logic must read saved company filters per box.
   - Saved filters are reused, while the date range is applied from the selected tax period.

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
