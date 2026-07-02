# VAT Return Preparation

## Purpose

After HMRC obligations are synced into local **MTD VAT Return** records, users must compute nine HMRC box totals from ERPNext General Ledger data before submission. **Prepare Return** queries GL entries per configured box filters, persists line-level evidence, calculates derived boxes, applies HMRC rounding, and freezes a snapshot of the box settings used.

This spec covers:

- Status guards and prepare lifecycle
- `prepare_return` orchestration
- GL query consumption and amount calculation
- `MTD VAT Return Entry` evidence persistence
- Calculated boxes and HMRC rounding
- Box settings snapshot on the return document
- Form UX (Prepare, Regenerate, View Return)
- Desk progress during prepare

Box filter configuration is specified in `05_company_box_filter_settings.md`. Obligation sync is specified in `06_obligation_sync.md`. Submission is specified in `08_vat_return_submission.md`. Evidence drill-down reporting is specified in `10_reporting_and_evidence.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| `prepare_return` orchestration (`mtd_vat_return.py`, `api.py`) | Box filter configuration and validation rules (`05_company_box_filter_settings.md`) |
| GL query consumption (`get_data_using_box_setting_filter`) | Obligation sync creating Open records (`06_obligation_sync.md`) |
| Amount calculation, deduplication, HMRC rounding (`amount_calculator.py`) | Submit to HMRC, declaration, receipt (`08_vat_return_submission.md`) |
| Evidence bulk insert/delete (`mtd_vat_return_entry.py`) | MTD VAT Return Report tree rendering (`10_reporting_and_evidence.md`) |
| Form UX: Prepare / Regenerate / View Return (`mtd_vat_return.js`) | HMRC connection gating (not required for prepare) |
| `ProgressPublisher` desk progress | MTD Box Setting Report configure UX (`05`) |

**Out of scope:** Altering ERP accounting records; custom box formulas beyond defined metadata; submission and fraud headers.

## Prerequisites

1. Local **MTD VAT Return** record exists (typically from obligation sync — see `06_obligation_sync.md`).
2. Return status is **Open** or **Return Prepared** (not Sent To HMRC or Fulfilled).
3. `start` and `end` dates are populated on the return (obligation period).
4. **Company MTD Setting** exists with mandatory FETCH box filters configured (see `05_company_box_filter_settings.md`).

HMRC connection is **not** checked at prepare time (connection is required for obligation sync and submission, not for local GL calculation).

## Architecture

```mermaid
sequenceDiagram
    participant User
    participant Form as MTDVATReturnForm
    participant API as api.prepare_return
    participant Doc as MTDVATReturn
    participant Settings as CompanyMTDSetting
    participant GL as vat_report_data_helper
    participant Calc as amount_calculator
    participant Entry as MTDVATReturnEntry

    User->>Form: Prepare Return / Regenerate Return
    Form->>API: prepare_return(return_name)
    API->>Doc: prepare_return()
    Doc->>Settings: get_box_filter_settings(company)
    Doc->>Entry: delete_return_entries
    loop each FETCH box
        Doc->>GL: get_data_using_box_setting_filter
        GL-->>Doc: GL rows
        Doc->>Calc: get_box_and_account_level_amounts
        Doc->>Entry: insert_return_entries
    end
    Doc->>Calc: Box3 and Box5 totals
    Doc->>Doc: update_box_values, snapshot box_settings_json
    Doc->>Doc: status = Return Prepared, save
    Doc-->>Form: reload
```

## Status Guards and Lifecycle

| Status | Prepare allowed? | UI action |
|--------|------------------|-----------|
| Open | Yes | Primary **Prepare Return** |
| Return Prepared | Yes (re-prepare) | Secondary **Regenerate Return** |
| Sent To HMRC | No — throw | Primary **View Return** |
| Fulfilled | No — throw | Primary **View Return** |

Additional guards:

- Missing `start` or `end` → throw with message that dates must be present.
- Mandatory box filters missing → throw from `get_box_filter_settings` before the GL loop begins.

Re-prepare **deletes all existing** `MTD VAT Return Entry` rows for the return, then rebuilds evidence and totals from scratch. On successful completion the user sees a consistent prepared state with no stale evidence rows.

## Prepare Orchestration

Entry point: `prepare_return` (whitelisted API) → `MTDVATReturn.prepare_return()`.

### Step-by-step flow

1. **Validate status** — throw if Sent To HMRC or Fulfilled.
2. **Validate dates** — throw if `start` or `end` is missing.
3. **`get_box_keys_of_type_fetch()`** — returns seven FETCH box keys, sorted by box number.
4. **`CompanyMTDSetting.get_box_filter_settings(company)`** — deep copy of all nine box settings; validates mandatory filters.
5. **`ProgressPublisher(len(boxes) + 2, title='Preparing VAT Return')`** — desk progress bar.
6. **`MTDVATReturnEntry.delete_return_entries(self.name)`** — remove prior evidence.
7. **Per FETCH box:**
   - `get_data_using_box_setting_filter(company, box_key, self.start, self.end)` — GL rows for the obligation period.
   - `get_box_and_account_level_amounts(data)` — aggregated box total with HMRC rounding applied.
   - `MTDVATReturnEntry.insert_return_entries(self.name, data)` — bulk-insert all query rows (including item-expanded rows).
8. **Calculate derived boxes:**
   - Box 3: `get_total_vat_due_box3_amount(box_wise_amount)` → Box 1 + Box 2.
   - Box 5: `get_net_vat_due_box5_amount(box_wise_amount)` → abs(Box 3 − Box 4).
9. **`update_box_values(box_wise_amount)`** — write nine currency fields on the return document.
10. **Set `status = Return Prepared`**; **`box_settings_json = box_settings`** snapshot.
11. **`save(ignore_permissions=True)`** — `before_save` regenerates `box_settings_html` from the snapshot.

## Box Model at Prepare Time

See `05_company_box_filter_settings.md` for full nine-box metadata. Summary:

| Type | Boxes | Behaviour at prepare |
|------|-------|----------------------|
| FETCH | 1, 2, 4, 6, 7, 8, 9 | GL query + evidence insert + rounded box total |
| CALCULATE | 3, 5 | Derived from other box totals only; no GL query, no evidence rows |

### Mandatory vs optional FETCH

| Category | Boxes | Empty filter behaviour |
|----------|-------|------------------------|
| Mandatory | 1, 4, 6, 7 | Blocked by `get_box_filter_settings` before prepare runs |
| Optional | 2, 8, 9 | Returns `[]` from GL query; zero box amount; no evidence rows |

### Period dates

`from_date` and `to_date` are injected at runtime from the return's `start` and `end` fields. They are **not** read from saved Company MTD Setting filters and are **not** persisted back to company settings.

## GL Query and Amount Calculation

Prepare uses the same GL query path as the MTD Box Setting Report (`vat_report_data_helper.py`).

### Filter application

`get_data_using_box_setting_filter`:

1. Loads all box settings via `get_box_filter_settings(company)`.
2. Deep-copies the saved filter for the requested box key.
3. If filter is empty (optional box only) → returns `[]`.
4. Injects `company`, `from_date`, `to_date` into the filter dict.
5. Calls `get_data(box_key, filter)` which runs the GL SQL query and post-processes rows.

### Per-row amount direction

Each FETCH box has an `amount_calculation_direction` in box metadata:

| Direction | Formula |
|-----------|---------|
| `CREDIT_MINUS_DEBIT` | `credit − debit` |
| `DEBIT_MINUS_CREDIT` | `debit − credit` |

Applied per row via `populate_gl_entry_amount`.

### Item-level tax fields

For each row, `populate_item_level_tax_rate_and_tax_amount_for_row`:

- **Tax rate:** item-level template rate preferred; falls back to invoice-level template rate.
- **Tax amount:** `item_amount × rate / 100`, rounded to 2 decimal places (when rate is available).

### Deduplication

`get_box_and_account_level_amounts` aggregates totals while avoiding double-counting:

- Deduplication key: `{box_key}::{gl_entry}`.
- The same GL entry is counted **once per box**, even when invoice item/tax joins produce multiple rows.
- The same GL entry **may** appear in different boxes when box filters differ.

### HMRC rounding

`apply_hmrc_rounding` runs on FETCH box totals after deduplication:

| Boxes | Rule |
|-------|------|
| 1–5 | `flt(value, 2)` — two decimal places |
| 6–9 | `round()` then `flt(..., 2)` — whole numbers (e.g. `145.00`) |

Calculated boxes after aggregation:

| Box | Formula | Rounding |
|-----|---------|----------|
| 3 (`totalVatDue`) | Box 1 + Box 2 | `flt(total, 2)` |
| 5 (`netVatDue`) | abs(Box 3 − Box 4) | `flt(total, 2)` |

## Evidence Persistence

Evidence is stored in **MTD VAT Return Entry** child records, one row per GL query result row (including item/tax join expansion).

| Aspect | Detail |
|--------|--------|
| Insert method | `frappe.db.bulk_insert` for performance |
| Docstatus | `1` (submitted) at insert time |
| Naming | `{mtd_vat_return}-{box_number}-{row_index}` |
| Scope | All rows returned by GL query for each FETCH box |
| Re-prepare | `frappe.db.delete` by `mtd_vat_return` before re-insert |
| Parent link | `mtd_vat_return` field |

### Persisted fields

Each evidence row captures GL and invoice context for audit drill-down:

- Box metadata: `box_key`, `box_number`, `box_description`
- GL: `gl_entry`, `posting_date`, `account`, `account_type`, `root_type`, `debit`, `credit`, `amount`
- Voucher: `company`, `voucher_type`, `voucher_subtype`, `voucher_no`
- Tax: `taxes_and_charges`, `taxes_and_charges_template_type`, `tax_category`, `tax_rate`, `tax_amount`
- Item: `item_code`, `item_name`, `qty`, `rate`, `item_amount`, `item_tax_template`, `invoice_level_tax_rate`, `item_level_tax_rate`

Known TODO in code: `MTDVATReturnEntry.get_fields()` field list must be kept manually aligned with the DocType schema.

## Box Settings Snapshot

On successful prepare:

| Field | Content |
|-------|---------|
| `box_settings_json` | Deep copy from `get_box_filter_settings` at prepare time |
| `box_settings_html` | Read-only HTML table rendered via `render_settings_with_template` on `before_save` |

The snapshot is **frozen** on the return document. Later changes to Company MTD Setting filters do not affect a prepared return until the user clicks **Regenerate Return**.

## Field Mapping (MTD VAT Return Box Amounts)

| Box key | DocType field |
|---------|---------------|
| `vatDueSales` | `vat_due_sales` |
| `vatDueAcquisitions` | `vat_due_acquisitions` |
| `totalVatDue` | `total_vat_due` |
| `vatReclaimedCurrPeriod` | `vat_reclaimed_curr_period` |
| `netVatDue` | `net_vat_due` |
| `totalValueSalesExVAT` | `total_value_sales_ex_vat` |
| `totalValuePurchasesExVAT` | `total_value_purchases_ex_vat` |
| `totalValueGoodsSuppliedExVAT` | `total_value_goods_supplied_ex_vat` |
| `totalAcquisitionsExVAT` | `total_acquisitions_ex_vat` |

## Whitelisted API

Module: `making_tax_digital.making_tax_digital.doctype.mtd_vat_return.api`

| Method | Args | Behaviour |
|--------|------|-----------|
| `prepare_return` | `return_name` | Loads MTD VAT Return doc and calls `doc.prepare_return()` |

No fraud headers are required (no connector call during prepare).

## Form UX

File: `mtd_vat_return.js`

### Actions by status

| Status | Primary action | Secondary actions |
|--------|----------------|-------------------|
| Open | **Prepare Return** | — |
| Return Prepared | **Submit to HMRC** (see `08_vat_return_submission.md`) | **Regenerate Return**, **View Return** |
| Sent To HMRC / Fulfilled | **View Return** | — |

### Section visibility

| Section | Visible when |
|---------|--------------|
| `return_data_section` (nine box amounts) | Not Open |
| `box_setup_when_return_prepared_section` (frozen settings HTML) | Not Open |
| `submission_receipt_section` | Sent To HMRC or Fulfilled |

### Headline messages

| Status | Message |
|--------|---------|
| Open | Prompt to click Prepare Return |
| Return Prepared | Prompt to review and submit to HMRC |
| Sent To HMRC | Return already submitted |

### Prepare flow (client)

1. User clicks **Prepare Return** or **Regenerate Return**.
2. `frappe.call` to `api.prepare_return` with `return_name`.
3. On success: message "VAT Return prepared…" and `frm.reload_doc()`.

### View Return

Routes to **MTD VAT Return Report** with:

- Filter: `mtd_vat_return` = current document name
- `ignore_prepared_report: true` — forces real-time report execution

Full report behaviour is specified in `10_reporting_and_evidence.md`.

### Progress indicator

`ProgressPublisher` publishes desk progress via `frappe.publish_progress`:

- Steps: initialise → one per FETCH box → finalise
- Artificial delay on fast steps (threshold 2.5s, delay 2.0s) for smoother UX

## Edge Cases

| Scenario | Behaviour |
|----------|-----------|
| Status Sent To HMRC or Fulfilled | Throw — cannot prepare |
| Missing `start` or `end` | Throw |
| No Company MTD Setting | Throw from `get_box_filter_settings` |
| Mandatory FETCH box with empty filter | Throw before GL loop |
| Optional FETCH box with empty filter | Zero amount; no evidence rows |
| Re-prepare | Delete all entries; recalculate; refresh snapshot |
| HMRC not connected | Prepare proceeds (no connection check) |
| GL join row multiplication | Mitigated by per-box GL dedup; see known gaps |

## Known Gaps

### GL query limitations

Documented in `vat_report_data_helper.py` (also listed in `05_company_box_filter_settings.md`):

| Gap | Risk |
|-----|------|
| Invoice item × tax row Cartesian expansion | Multiple rows per GL entry before deduplication |
| No voucher-type restriction | Journal Entry and other voucher types not excluded in SQL |
| Multi-currency | Transactions not in GBP not specially handled |
| Discounts | Discount scenarios not validated |
| Tax template flags | "Included in basic rate" / "Considered in paid amount" not handled |

### Test coverage

| Gap | Notes |
|-----|-------|
| `test_mtd_vat_return_entry.py` | Placeholder only — no evidence insert/delete tests |
| `prepare_return` integration tests | Not yet implemented; desired coverage includes data extraction, entry regeneration, rounding, and calculated boxes |

## Related Specs

| Spec | Relationship |
|------|--------------|
| `05_company_box_filter_settings.md` | Box filters read and snapshotted at prepare time |
| `06_obligation_sync.md` | Creates Open MTD VAT Return records with period dates |
| `08_vat_return_submission.md` | Next step after Return Prepared |
| `10_reporting_and_evidence.md` | View Return drill-down from prepared evidence |

## Acceptance Criteria

- [ ] Prepare blocked when status is Sent To HMRC or Fulfilled.
- [ ] Prepare blocked when `start` or `end` is missing.
- [ ] Mandatory FETCH filters enforced via `get_box_filter_settings`.
- [ ] Optional FETCH boxes with empty filter contribute zero.
- [ ] All seven FETCH boxes processed in box-number order.
- [ ] Evidence rows bulk-inserted with docstatus 1; re-prepare deletes prior rows.
- [ ] Box 3 = Box 1 + Box 2; Box 5 = abs(Box 3 − Box 4).
- [ ] HMRC rounding: boxes 6–9 whole numbers; boxes 1–5 two decimals.
- [ ] GL entry deduplicated per box via `{box_key}::{gl_entry}`.
- [ ] `box_settings_json` snapshot saved on return; `box_settings_html` synced on save.
- [ ] Status set to Return Prepared on success.
- [ ] Form shows Prepare / Regenerate / View Return per status rules.
- [ ] View Return opens MTD VAT Return Report for the prepared return.
