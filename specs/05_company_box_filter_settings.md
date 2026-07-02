# Company Box Filter Settings

## Purpose

HMRC VAT returns require nine box totals derived from ERPNext General Ledger data. This app maps GL entries to each box using **per-company, per-box filter settings** stored on **Company MTD Setting**.

This spec covers:

- The nine-box model (FETCH vs CALCULATE)
- How users configure and save filters via the MTD Box Setting Report
- Persistence, validation, and JSON/HTML synchronisation
- How saved filters are applied at return preparation (summary)
- GL query behaviour and known limitations

Full return preparation is specified in `07_vat_return_preparation.md`. Report drill-down is specified in `10_reporting_and_evidence.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| Nine-box metadata and amount directions | HMRC connection (`03_hmrc_connection.md`) |
| `box_settings_json` / `box_settings_html` on Company MTD Setting | Full prepare workflow (`07_vat_return_preparation.md`) |
| MTD Box Setting Report configure UX | Return submission (`08_vat_return_submission.md`) |
| `save_box_filters` API and filter whitelist | Evidence report tree rendering (`10_reporting_and_evidence.md`) |
| Mandatory vs optional FETCH box validation | `vat_scheme` field behaviour (stored but not used by box filters) |
| `get_data_using_box_setting_filter` consumption pattern | |

## Prerequisites

1. **Company MTD Setting** record exists for the company (autoname = company name).
2. For **return preparation**: mandatory box filters must be configured (validated when filters are read).

## Nine-Box Model

Each HMRC box has metadata defining how data is obtained:

| Box | Key | Type | Amount direction | Mandatory filter |
|-----|-----|------|------------------|------------------|
| 1 | `vatDueSales` | FETCH | CREDIT_MINUS_DEBIT | Yes |
| 2 | `vatDueAcquisitions` | FETCH | DEBIT_MINUS_CREDIT | No |
| 3 | `totalVatDue` | CALCULATE | Box 1 + Box 2 | — |
| 4 | `vatReclaimedCurrPeriod` | FETCH | DEBIT_MINUS_CREDIT | Yes |
| 5 | `netVatDue` | CALCULATE | abs(Box 3 − Box 4) | — |
| 6 | `totalValueSalesExVAT` | FETCH | CREDIT_MINUS_DEBIT | Yes |
| 7 | `totalValuePurchasesExVAT` | FETCH | DEBIT_MINUS_CREDIT | Yes |
| 8 | `totalValueGoodsSuppliedExVAT` | FETCH | CREDIT_MINUS_DEBIT | No |
| 9 | `totalAcquisitionsExVAT` | FETCH | DEBIT_MINUS_CREDIT | No |

### FETCH boxes

- Have a `filter` object (dictionary of report filter fields).
- GL data is queried using the saved filter plus a runtime date range.
- **Mandatory** boxes (1, 4, 6, 7) must have a non-empty filter before return preparation.
- **Optional** boxes (2, 8, 9) may have an empty filter; at prepare time an empty filter yields no GL rows (zero contribution).

### CALCULATE boxes

- Box 3 and Box 5 totals are derived from other box amounts at prepare time.
- `filter` is `null`; no edit icon in the UI.
- UI shows the calculation formula (e.g. "Box 1 + Box 2").

### Amount direction

Per-row GL amount is computed from credit and debit:

| Direction | Formula |
|-----------|---------|
| `CREDIT_MINUS_DEBIT` | `credit − debit` |
| `DEBIT_MINUS_CREDIT` | `debit − credit` |

## Data Storage

Settings live on **Company MTD Setting**:

| Field | Type | Role |
|-------|------|------|
| `box_settings_json` | JSON | **Source of truth** — `{ boxKey: { filter: {...} \| null } }` for all nine keys |
| `box_settings_html` | Text Editor (read-only) | Rendered HTML table for display; regenerated from JSON on save |

### Initialisation

On a **new** Company MTD Setting document, `before_validate` calls `init_box_settings()` which creates all nine keys:

- FETCH boxes: `filter: {}`
- CALCULATE boxes: `filter: null`

### JSON and HTML synchronisation

On every `before_save`:

1. `box_settings_json` is validated (`ensure_all_box_settings_exist`).
2. `box_settings_html` is regenerated via `render_settings_with_template(box_settings_json)` using the Jinja template `box_settings_table.html`.

The UI reads `box_settings_html` on form refresh. `box_settings_json` is hidden on the form.

## Configuration UX

### Company MTD Setting form

- Box settings table is shown only on **saved** documents (hidden while `frm.is_new()`).
- Each FETCH box row has an **edit** icon linking to the MTD Box Setting Report.
- CALCULATE rows show the formula text; no edit action.

### Edit flow

```mermaid
sequenceDiagram
    participant User
    participant Form as CompanyMTDSetting
    participant Report as MTDBoxSettingReport
    participant API as save_box_filters

    User->>Form: Open saved Company MTD Setting
    Form->>Form: Render box_settings_html table
    User->>Form: Click edit icon on FETCH box row
    Form->>Report: Route with company, box_key, saved filter
    User->>Report: Tune filters, preview GL tree
    User->>Report: Save Box Filter Setting
    Report->>API: company, box_key, new_filter
    API->>API: Strip excluded keys, whitelist fields
    API->>Form: Persist JSON, regenerate HTML on save
    Report->>Form: Navigate back to Company MTD Setting
```

### MTD Box Setting Report

- **Reference DocType:** GL Entry
- **Report type:** Script report with tree view (Box → Account → GL Entry → Item)
- **Primary action:** Save Box Filter Setting
- **Roles:** Accounts User, Accounts Manager, Auditor

**Report filters:**

| Filter | Persisted on save? | Notes |
|--------|-------------------|-------|
| `from_date` | No | Preview only; default: 12 months ago |
| `to_date` | No | Preview only; default: today |
| `company` | No | Read-only; set from route |
| `box_key` | No | Hidden; set from route |
| `account_type` | Yes | |
| `account` | Yes | MultiSelectList; expands to child accounts in query |
| `voucher_type` | Yes | |
| `taxes_and_charges` | Yes | |
| `tax_category` | Yes | |
| `show_line_items` | No | Preview display only |

Route from Company MTD Setting passes `company`, `box_key`, saved filter values, and `ignore_prepared_report: true` (forces real-time report execution).

## Persisted vs Runtime Filter Fields

### Whitelist (saved to `box_settings_json`)

Only these keys are persisted when saving a box filter:

- `account_type`
- `account`
- `voucher_type`
- `taxes_and_charges`
- `tax_category`

### Excluded on save

These keys are stripped by `update_filter_without_company_date_box_keys`:

- `company` — implied by the Company MTD Setting record
- `from_date`, `to_date` — supplied from the VAT return period at prepare time
- `box_key` — report routing metadata
- `show_line_items` — preview display only
- `ignore_prepared_report` — report execution flag

### Injected at query time

When running a GL query (report preview or return preparation):

```python
filter.update({
    "company": company,
    "from_date": from_date,
    "to_date": to_date,
})
```

### Cleaning rules on save

Values are dropped when saving:

- Key not in the whitelist
- `null`
- Empty string (after strip)
- Empty list

## Whitelisted API

`making_tax_digital.making_tax_digital.doctype.company_mtd_setting.api.save_box_filters`

| Parameter | Required | Description |
|-----------|----------|-------------|
| `company` | Yes | Company name (Company MTD Setting autoname) |
| `box_key` | Yes | One of the nine box keys |
| `new_filter` | Yes | Report filter dict or JSON string |

**Behaviour:**

1. Load `Company MTD Setting` for the company.
2. Update the named box filter via `update_filter_without_company_date_box_keys`.
3. Save document (triggers HTML regeneration).
4. Return `{ "updated": true, "data": <saved filter> }`.

**Throws** if `company` or `box_key` is missing, box key is invalid, or box is CALCULATE type.

## Validation Rules

| Rule | When enforced | Behaviour |
|------|---------------|-----------|
| All nine box keys present | `validate` on Company MTD Setting | Throw listing missing keys |
| Mandatory FETCH filters non-empty | `get_box_filter_settings` (called before prepare) | Throw with message to configure Company MTD Setting |
| FETCH-only filter updates | `_update_filter` | Throw if key is CALCULATE type |
| Unknown filter keys | `_update_filter` | Silently dropped (not persisted) |

### Mandatory boxes

Boxes **1, 4, 6, and 7** must have a non-empty `filter` dictionary before `CompanyMTDSetting.get_box_filter_settings` succeeds. Boxes 2, 8, and 9 are optional.

## GL Data Selection

### Query pipeline

```
get_data_using_box_setting_filter(company, box_key, from_date, to_date)
  → load saved filter from Company MTD Setting
  → inject company + date range
  → get_data(box_key, filter)
    → SQL: GL Entry joined with Sales/Purchase Invoice lines and taxes
    → populate row amounts per box direction
```

### SQL filter conditions

Built from saved filter fields:

| Filter field | SQL behaviour |
|--------------|---------------|
| `account_type` | `acc.account_type LIKE %value%` |
| `account` | `gle.account IN (...)` including child accounts in chart |
| `voucher_type` | `gle.voucher_type LIKE %value%` |
| `taxes_and_charges` | Match on sales or purchase invoice tax template |
| `tax_category` | Match on sales or purchase invoice tax category |
| `from_date` / `to_date` | `gle.posting_date` range |

### Aggregation

`get_box_and_account_level_amounts` deduplicates GL entries per box using key `{box_key}::{gl_entry}` so repeated item/tax join rows do not double-count. The same GL entry may appear in different boxes with different filters.

### HMRC rounding (summary)

After aggregation, `apply_hmrc_rounding` applies:

| Boxes | Rounding |
|-------|----------|
| 1–5 | Two decimal places |
| 6–9 | Whole numbers (e.g. `145.00`) |

Full application during prepare is documented in `07_vat_return_preparation.md`.

## Consumption at Return Preparation

Summary only — see `07_vat_return_preparation.md` for the full flow.

1. `CompanyMTDSetting.get_box_filter_settings(company)` — validates mandatory filters and returns a deep copy.
2. For each FETCH box: `get_data_using_box_setting_filter(company, box_key, return.start, return.end)`.
3. Optional boxes with no filter return `[]` (zero amount).
4. Evidence rows inserted into `MTD VAT Return Entry`.
5. Box 3 and Box 5 calculated from other box totals.
6. **`box_settings_json` snapshot** copied onto the `MTD VAT Return` document (frozen at prepare time).
7. `box_settings_html` on the return rendered read-only from the snapshot.

Re-preparing a return overwrites evidence rows and refreshes the snapshot.

## Permissions

| Artifact | Roles |
|----------|-------|
| Company MTD Setting (view/edit box settings, save via API) | System Manager |
| MTD Box Setting Report | Accounts User, Accounts Manager, Auditor |

Note: Accounts roles can configure filters via the report but cannot open Company MTD Setting unless they also hold System Manager.

## Edge Cases

| Scenario | Behaviour |
|----------|-----------|
| No Company MTD Setting for company | `get_box_filter_settings` throws; obligation sync warns about companies without settings |
| Invalid `box_key` on save | `KeyError` / validation error |
| CALCULATE box filter update attempted | `ValueError` |
| Legacy JSON missing a box key | `ensure_all_box_settings_exist` throws on validate |
| Optional FETCH box with empty filter | Prepare succeeds; box contributes zero |
| Mandatory FETCH box with empty filter | Prepare blocked at `get_box_filter_settings` |
| Re-prepare return | Deletes existing evidence entries; recalculates all boxes |

## Integration Points

| Trigger | How box filters are used |
|---------|--------------------------|
| Company MTD Setting form | Display `box_settings_html`; route to report for edit |
| MTD Box Setting Report | Live GL preview with current filters; save back to settings |
| MTD VAT Return — Prepare Return | Read settings, inject return period dates, query GL per box, snapshot JSON |
| MTD VAT Return form | Show frozen `box_settings_html` snapshot after prepare |
| MTD VAT Return Report | Drill-down uses prepared evidence (spec `10`); not live company settings |

## Known Gaps

Documented limitations in the GL query (`vat_report_data_helper.py`):

| Gap | Risk |
|-----|------|
| Row multiplication | Invoice items × tax rows join may duplicate GL rows before deduplication |
| No voucher type restriction | Journal entries and other voucher types are not excluded from the SQL join |
| Multi-currency | Transactions not in GBP are not specially handled |
| Discounts | Discount scenarios not validated |
| Tax template flags | "Included in basic rate" / "Considered in paid amount" checkboxes not handled |

## Related Specs

| Spec | Relationship |
|------|--------------|
| `01_overview.md` | Box model summary in end-to-end flow |
| `07_vat_return_preparation.md` | Full prepare flow using these filters |
| `10_reporting_and_evidence.md` | MTD Box Setting Report tree and MTD VAT Return Report drill-down |

## Acceptance Criteria

- [ ] New Company MTD Setting initialises all nine box keys with correct default filters.
- [ ] `box_settings_html` stays in sync with `box_settings_json` after every save.
- [ ] Save persists only whitelisted filter keys; excludes company, dates, box_key, and display flags.
- [ ] Mandatory boxes (1, 4, 6, 7) block `get_box_filter_settings` when filter is empty.
- [ ] Optional FETCH boxes (2, 8, 9) allow empty filter and return no GL data at prepare.
- [ ] CALCULATE boxes cannot have filters updated.
- [ ] Edit icon on Company MTD Setting routes to MTD Box Setting Report with pre-filled filters.
- [ ] Save Box Filter Setting persists and navigates back to Company MTD Setting.
- [ ] Return preparation injects return period dates into saved filters without persisting them.
- [ ] Prepare snapshots `box_settings_json` onto MTD VAT Return.
- [ ] Unknown filter keys are dropped on save, not persisted.
