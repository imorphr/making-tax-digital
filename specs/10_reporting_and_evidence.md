# Reporting and Evidence

## Purpose

Two script reports provide hierarchical VAT evidence views at different stages of the return lifecycle. Both use the same tree shape — **Box → Account → GL Entry → Item** (items optional) — and share reporting utilities under `report_utils/vat/`.

| Report | Data source | Purpose |
|--------|-------------|---------|
| **MTD Box Setting Report** | Live GL entries (current company filters + preview dates) | Configure and preview per-box filters before prepare |
| **MTD VAT Return Report** | `MTD VAT Return Entry` rows (frozen at prepare) | Audit and review a prepared or submitted return |

This spec covers:

- Shared tree hierarchy, columns, aggregation, and client formatter
- MTD Box Setting Report execution behaviour (configure/save workflow is in `05_company_box_filter_settings.md`)
- MTD VAT Return Report evidence drill-down
- Summary cards, permissions, and entry points

Evidence row creation is specified in `07_vat_return_preparation.md`. GL SQL query details are specified in `05_company_box_filter_settings.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| Shared tree hierarchy (`vat_group_helper`, columns, formatter) | Box filter configuration, validation, `save_box_filters` (`05_company_box_filter_settings.md`) |
| MTD VAT Return Report (evidence drill-down) | Evidence row creation at prepare (`07_vat_return_preparation.md`) |
| MTD Box Setting Report (reporting behaviour, tree, summary) | GL SQL query and filter whitelist details (`05`) |
| Entry points (View Return, edit icon route) | Submit / receipt UX (`08_vat_return_submission.md`) |
| Permissions per report | Fraud headers (`09_fraud_prevention_headers.md`) |

**Out of scope:** GL query implementation details (primary home in `05`); workspace shortcuts (spec `11`).

## Architecture

```mermaid
flowchart TB
    subgraph shared [Shared report_utils]
        Columns[get_vat_report_columns]
        Amounts[get_box_and_account_level_amounts]
        Group[group_data_hierarchically]
        Summary[vat_report_summary_helper]
        Formatter[vat_report_client_helper]
    end

    subgraph boxReport [MTD Box Setting Report]
        GL[get_data live GL]
    end

    subgraph returnReport [MTD VAT Return Report]
        Evidence[SQL on MTD VAT Return Entry]
    end

    GL --> Amounts --> Group
    Evidence --> Amounts --> Group
    Columns --> boxReport
    Columns --> returnReport
    Group --> boxReport
    Group --> returnReport
    Summary --> boxReport
    Summary --> returnReport
    Formatter --> boxReport
    Formatter --> returnReport
```

Both reports call `get_vat_report_columns`, aggregate amounts via `get_box_and_account_level_amounts`, build the tree with `group_data_hierarchically`, and use the shared client formatter.

## Shared Tree Hierarchy

Module: `vat_group_helper.py` — `group_data_hierarchically`

### Levels

| Level | `record_type` | `indent` | Content |
|-------|---------------|----------|---------|
| Box | `BOX` | 0 | Aggregated credit, debit, amount per box (or calculated amount for Box 3/5) |
| Account | `ACCOUNT` | 1 | Aggregated credit, debit, amount per `(box_key, account)` |
| GL Entry | `GL_ENTRY` | 2 | Row debit/credit/amount plus voucher and tax references |
| Item | `ITEM` | 3 | Full detail row (only when `show_line_items = 1`) |

Synthetic group rows use `entity_name` and `parent_entity_name` for tree parentage. Unique keys incorporate box context so the same account or GL entry can appear under different boxes.

### Tree rendering contract

Frappe query report DataTable tree view does **not** infer hierarchy from foreign keys. It relies on:

1. **Row order** — child rows must immediately follow their parent in the result set.
2. **`indent`** — depth level (0–3).
3. **`entity_name` / `parent_entity_name`** — tree node identity.

Therefore SQL `ORDER BY` must match the intended hierarchy:

| Report | ORDER BY |
|--------|----------|
| MTD VAT Return Report | `box_number`, `account`, `gl_entry`, `item_code` |
| MTD Box Setting Report (GL query) | `account`, `gl_entry`, `item_code` (single box per session) |

Changing query ordering without updating grouping logic will break the tree display.

### Missing box groups (VAT Return Report only)

When `show_missing_box_group` is enabled (`box_number = "All"`), the grouper inserts Box 3 and Box 5 group rows for calculated boxes that have no evidence rows, using amounts from the MTD VAT Return document (`total_vat_due`, `net_vat_due`).

### Client formatter

Module: `vat_report_client_helper.js`

| Behaviour | Detail |
|-----------|--------|
| `entity_name` display | Strips `BOX::`, `ACCOUNT::`, `GL_ENTRY::`, `ITEM::` prefixes |
| Box rows | Rendered **bold** |
| Column masking | Item-only columns hidden on non-ITEM rows; item columns blank on BOX/ACCOUNT/GL_ENTRY rows |

Both reports register `formatter: making_tax_digital.vat_report_client_helper.formatter`.

## MTD Box Setting Report

Configure and preview per-box GL filters. Full save workflow, filter whitelist, and validation are in `05_company_box_filter_settings.md`. This section covers **report execution** only.

### Metadata

| Aspect | Value |
|--------|-------|
| Reference DocType | GL Entry |
| Report type | Script report |
| Roles | Accounts User, Accounts Manager, Auditor |
| Tree mode | `tree: true`, `initial_depth: 4` |

### Filters

| Filter | Persisted on save? | Notes |
|--------|-------------------|-------|
| `from_date` | No | Default: 12 months ago |
| `to_date` | No | Default: today |
| `company` | No | Read-only; set from route |
| `box_key` | No | Hidden; set from route |
| `account_type` | Yes | |
| `account` | Yes | MultiSelectList |
| `voucher_type` | Yes | |
| `taxes_and_charges` | Yes | |
| `tax_category` | Yes | |
| `show_line_items` | No | Preview display only |

### Data pipeline

```
execute(filters)
  → get_data(box_key, filters)           # live GL SQL
  → get_box_and_account_level_amounts(data)
  → group_data_hierarchically(..., show_missing_box_group=0, calculated_box_amount=None)
  → get_summary(box_key, box_amounts)    # single box card
```

### Primary action

**Save Box Filter Setting** calls `save_box_filters` (see spec `05`), then navigates back to Company MTD Setting.

Client validation before save: `company` and `box_key` must be present.

### Entry point

Company MTD Setting form — edit icon on a FETCH box row → route to query report with:

- `company`, `box_key`, saved filter field values
- `ignore_prepared_report: true` (forces real-time execution)

## MTD VAT Return Report

Read-only drill-down of prepared return evidence. Primary focus of this spec.

### Metadata

| Aspect | Value |
|--------|-------|
| Reference DocType | MTD VAT Return Entry |
| Report type | Script report |
| Roles | System Manager only |
| Required filter | `mtd_vat_return` (read-only Link) |

### Filters

| Filter | Options | Notes |
|--------|---------|-------|
| `mtd_vat_return` | MTD VAT Return name | Required; read-only when routed from form |
| `box_number` | All, Box 1, 2, 4, 6, 7, 8, 9 | Box 3 and Box 5 not in dropdown |
| `show_line_items` | Check | Includes ITEM level when enabled |

### Data pipeline

```
execute(filters)
  → get_data(filters)                    # SQL on MTD VAT Return Entry
  → get_box_and_account_level_amounts(data)
  → group_data_hierarchically(
        ...,
        show_missing_box_group = (box_number == "All"),
        calculated_box_amount = { totalVatDue, netVatDue } from return doc
     )
  → get_summary_for_mtd_vat_return(mtd_vat_return, box_key?)
```

Evidence query:

```sql
SELECT ... FROM `tabMTD VAT Return Entry`
WHERE docstatus = 1 AND mtd_vat_return = %(mtd_vat_return)s
ORDER BY box_number, account, gl_entry, item_code
```

Optional `box_number` filter adds `AND box_number = %(box_number)s` when not `All`.

### Evidence vs live settings

| Aspect | Behaviour |
|--------|-----------|
| Data source | `MTD VAT Return Entry` rows inserted at prepare time |
| Not used | Current Company MTD Setting filters |
| Re-prepare | Deletes and re-inserts evidence; report reflects latest prepare |

### Calculated boxes (3 and 5)

FETCH boxes produce evidence rows. CALCULATE boxes (3, 5) have no evidence rows:

- When `box_number = All`, missing-box logic inserts Box 3 and Box 5 group rows with amounts from `doc.total_vat_due` and `doc.net_vat_due`.
- Single-box filter dropdown excludes Box 3 and Box 5 — view them via `All`.

### Entry points

| Trigger | When available |
|---------|----------------|
| MTD VAT Return form — **View Return** | Return Prepared, Sent To HMRC, Fulfilled |

Route:

```javascript
frappe.set_route("query-report", "MTD VAT Return Report", {
    mtd_vat_return: frm.doc.name,
    ignore_prepared_report: true
});
```

No save or edit actions on this report.

## Summary Cards

Report footer summary cards show box totals in GBP.

| Report | Function | Source |
|--------|----------|--------|
| MTD Box Setting Report | `get_summary(box_key, box_amounts)` | Aggregated amount from current GL query for the active box |
| MTD VAT Return Report | `get_summary_for_mtd_vat_return(mtd_vat_return, box_key?)` | Nine currency fields on the MTD VAT Return document |

### VAT Return summary behaviour

| `box_number` filter | Summary cards shown |
|---------------------|---------------------|
| `All` | All nine boxes (labels from box metadata) |
| Single box | One card for that box |

Document field totals are authoritative for prepared/submitted returns (not re-aggregated from evidence rows in the summary).

## Permissions

| Report | Roles |
|--------|-------|
| MTD Box Setting Report | Accounts User, Accounts Manager, Auditor |
| MTD VAT Return Report | System Manager |

Accounts roles can configure filters via the Box Setting Report but cannot open the VAT Return Report unless they also hold System Manager. All MTD DocTypes are currently restricted to System Manager for form access.

## Edge Cases

| Scenario | Behaviour |
|----------|-----------|
| No `mtd_vat_return` filter | VAT Return report `execute` returns `None` |
| Empty evidence for a FETCH box | Box group omitted from tree (no rows for that box) |
| Box 3 / Box 5 single-box filter | Not in dropdown; use `All` with missing-box insertion |
| `show_line_items` off | Tree stops at GL Entry level (no ITEM rows) |
| Re-prepare return | Evidence replaced; report shows updated rows on refresh |
| Optional FETCH box with zero rows | No box group in tree when filtered; summary still shows document total |

## Known Gaps

| Gap | Notes |
|-----|-------|
| No report unit tests | Tree ordering and grouping untested in CI |
| MTD VAT Return Report JS | Does not declare `tree: true` / `initial_depth` (Box Setting Report does) — tree display may be inconsistent |
| Large datasets | Performance depends on evidence row count and `show_line_items` |
| GL join limitations | Apply to Box Setting preview only — see `05` |
| Multi-monitor screens | Not applicable to reports; fraud header collection sends primary screen only (`09`) |

## Related Specs

| Spec | Relationship |
|------|--------------|
| `05_company_box_filter_settings.md` | Box filter configure/save workflow and GL query |
| `07_vat_return_preparation.md` | Creates `MTD VAT Return Entry` evidence consumed by this report |
| `08_vat_return_submission.md` | View Return available after submit |
| `11_installation_and_bootstrap.md` | Workspace shortcuts (planned) |

## Acceptance Criteria

- [ ] Both reports render Box → Account → GL Entry → (optional) Item hierarchy.
- [ ] Box Setting Report queries live GL; VAT Return Report queries `MTD VAT Return Entry` only.
- [ ] SQL row order matches tree hierarchy requirements.
- [ ] `show_line_items` controls ITEM level visibility in both reports.
- [ ] VAT Return Report with `box_number = All` shows Box 3 and Box 5 groups from document calculated fields.
- [ ] VAT Return summary reflects all nine document box amounts when unfiltered.
- [ ] View Return routes with `mtd_vat_return` and `ignore_prepared_report: true`.
- [ ] Box Setting Report Save navigates back to Company MTD Setting after `save_box_filters`.
- [ ] Shared formatter bolds BOX rows and masks item columns appropriately.
- [ ] Permissions match report JSON role assignments.
