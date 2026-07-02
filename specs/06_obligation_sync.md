# Obligation Sync

## Purpose

HMRC publishes VAT **obligations** — filing periods with start/end dates, due dates, and open or fulfilled status. This app syncs those obligations into local **MTD VAT Return** records so users can prepare and submit returns.

This spec covers:

- Site-wide sync settings on MTD General Settings
- User-triggered bulk sync from the MTD VAT Return list
- Per-company HMRC connection gating before fetch
- Upsert logic and HMRC-to-local status mapping
- Partial failure handling across companies
- Stale-sync warning on the list view

Obligation fetch via the MTD Connector API is specified in `04_hmrc_vat_api_proxy.md`. Connection pre-checks are specified in `03_hmrc_connection.md`. Return preparation is specified in `07_vat_return_preparation.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| `should_sync_obligations` and `sync_obligations` APIs | Connector obligations HTTP contract (`04_hmrc_vat_api_proxy.md`) |
| Bulk and per-company sync orchestration | HMRC OAuth and connection UI (`03_hmrc_connection.md`) |
| `MTDVATReturn.sync_from_hmrc_obligation` upsert | Return preparation (`07_vat_return_preparation.md`) |
| Status mapping (`F` / `O` preservation rules) | Company box filters (`05_company_box_filter_settings.md`) |
| MTD General Settings sync fields | Sandbox test console obligation fetch (`03`) |
| List view Sync Now UX and stale warning | Scheduled/automatic sync (not implemented) |

## Prerequisites

1. **Complete site connector configuration** — see `02_mtd_connector_subscription.md`.
2. **At least one Company MTD Setting** record.
3. **Per-company HMRC connection** with `status: connected` — enforced before each company's fetch (see `03_hmrc_connection.md`).

## Sync Settings

Configured on **MTD General Settings** (obligation sync section):

| Field | Default (post-install) | Purpose |
|-------|------------------------|---------|
| `obligation_sync_lookback_years` | `2` | How far back to query HMRC obligations |
| `show_sync_warning_after_days` | `1` | Days after last sync before list UI shows stale warning |
| `obligation_last_sync` | empty | Timestamp of last fully successful bulk sync (read-only) |

### Date range for fetch

`get_date_range_for_obligation_sync` computes:

| Bound | Value |
|-------|-------|
| `from_date` | 1 January of `(today.year - obligation_sync_lookback_years)` |
| `to_date` | Today |

Example: with lookback `2` and today 2026-07-02 → `from_date` = 2024-01-01, `to_date` = 2026-07-02.

The same range is used for every company in a bulk sync.

### Stale sync warning

`should_sync_obligations` returns `{ should_sync: true }` when:

- `obligation_last_sync` has never been set (first-time sync), **or**
- Days since `obligation_last_sync` ≥ `show_sync_warning_after_days`

Used by the MTD VAT Return list to style the **Sync Now** button as a warning when data may be stale. It does **not** block sync or trigger sync automatically.

### Last sync timestamp

`obligation_last_sync` is updated to `now()` only when **all** companies sync without failure. If any company is in the `failed` list, the timestamp is **not** updated (including partial-failure scenarios where some companies succeeded).

## Architecture

```mermaid
sequenceDiagram
    participant User
    participant List as MTDVATReturnList
    participant Sync as obligation_sync
    participant Conn as fetch_hmrc_obligations
    participant Return as MTDVATReturn

    User->>List: Sync Now
    List->>Sync: sync_obligations
    loop each CompanyMTDSetting
        Sync->>Sync: assert_hmrc_connection_ready
        Sync->>Conn: GET obligations from/to
        Conn-->>Sync: obligations array
        loop each obligation
            Sync->>Return: sync_from_hmrc_obligation
        end
    end
    Sync->>Sync: update obligation_last_sync if no failures
    Sync-->>List: summary dialog
```

The list view passes `MTDUtils.getMTDHeaders()` on `frappe.call` so fraud-prevention headers are available when the connector request is built server-side (see `04_hmrc_vat_api_proxy.md`).

## Bulk Sync Orchestration

Entry point: `sync_obligations` → `sync_obligations_for_all_companies`.

### Company selection

| Set | Included in sync? |
|-----|-------------------|
| All `Company MTD Setting` records | Yes — one fetch per company |
| ERPNext `Company` records without Company MTD Setting | No — listed in `company_without_mtd_setting` (informational) |

If **no** Company MTD Setting records exist, sync throws with a link to the Company MTD Setting list.

### Per-company result

For each Company MTD Setting:

1. Call `sync_obligations_for_company(company, from_date, to_date)`.
2. If any obligation was created or updated → add company to `updated`.
3. If sync succeeded but nothing changed → add company to `unupdated`.
4. On exception → add company to `failed`; log exception.

### Response shape (success)

```json
{
  "message": "Sync completed successfully.",
  "updated": ["Company A"],
  "unupdated": ["Company B"],
  "company_without_mtd_setting": ["Company C"]
}
```

`failed` is not present on full success.

### Partial failure handling

When one or more companies are in `failed`:

1. If any companies are in `updated`, call `frappe.db.commit()` **before** throwing — this preserves successful upserts that would otherwise roll back.
2. Throw with message listing failed company names.
3. Do **not** update `obligation_last_sync`.

When **all** companies fail: throw without commit (unless some were updated in the same run — same rule applies).

## Per-Company Sync

`sync_obligations_for_company(company, from_date, to_date)`:

1. **`assert_hmrc_connection_ready_for_obligation_sync(company)`** — see `03_hmrc_connection.md`:
   - `warning_message` present → throw
   - `connected` → proceed
   - `not_connected` → throw with link to Company MTD Setting
   - `blocked` → throw with link to MTD General Settings
   - otherwise (`unknown`) → throw generic retry message

2. **`fetch_hmrc_obligations(company, from_date, to_date)`** — internal connector call with `from` and `to` as `YYYY-MM-DD` (see `04`).

3. For each item in `response.obligations` (or empty list): **`MTDVATReturn.sync_from_hmrc_obligation(company, obligation)`**.

4. Return `True` if at least one obligation was created or updated; otherwise `False`.

## Upsert and Record Identity

### Document naming

| Component | Source |
|-----------|--------|
| MTD VAT Return name | `{company}-{periodKey}` |
| DocType autoname | `format:{company}-{period_key}` |

### HMRC obligation fields mapped

| HMRC field | MTD VAT Return field |
|------------|---------------------|
| `periodKey` | `period_key` |
| `start` | `start` |
| `end` | `end` |
| `due` | `due` (optional) |
| `received` | `received` (optional) |
| `status` (`O` / `F`) | `status` (via mapping rules below) |
| Full obligation object | `source_json` |

Typed contract: `HMRCObligation` in `hmrc_contracts.py`.

### Change detection

`update_from_hmrc_obligation` saves when:

- Document is **new**, **or**
- Mapped **status** differs from current local status, **or**
- **`source_json`** differs from incoming obligation JSON (detects due/received date changes even when HMRC status is unchanged)

If none of the above, no database write occurs for that obligation.

### No deletion

Obligations present locally but **absent** from the HMRC response are **not** deleted or archived. Sync is upsert-only.

## Status Mapping

HMRC obligation status has two values: `O` (Open) and `F` (Fulfilled). Local MTD VAT Return supports four statuses: Open, Return Prepared, Sent To HMRC, Fulfilled.

Logic in `get_obligation_status_from_hmrc_status`:

| HMRC status | Document state | Resulting local status |
|-------------|----------------|------------------------|
| `F` | Any | **Fulfilled** (always overrides Return Prepared / Sent To HMRC) |
| `O` | New record | **Open** |
| `O` | Existing record | **Preserve** current local status |

### Examples

| Local status before sync | HMRC returns | Local status after sync |
|--------------------------|--------------|------------------------|
| Open | `O` | Open (unchanged) |
| Return Prepared | `O` | Return Prepared (preserved) |
| Sent To HMRC | `O` | Sent To HMRC (preserved) |
| Return Prepared | `F` | Fulfilled |
| Sent To HMRC | `F` | Fulfilled |
| *(new)* | `O` | Open |

## Whitelisted APIs

Module: `making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync`

| Method | Returns | Used by |
|--------|---------|---------|
| `should_sync_obligations()` | `{ should_sync: bool }` | MTD VAT Return list (stale warning) |
| `sync_obligations()` | Bulk sync result dict | MTD VAT Return list (Sync Now) |

## List View UX

File: `mtd_vat_return_list.js`

### Primary action

- Default **New** button is replaced with **Sync Now**.
- Users do not manually create MTD VAT Return records; records come from obligation sync.

### Stale warning

On list refresh, calls `should_sync_obligations`. When `should_sync` is true:

- Button changes to warning style (orange, pulse animation).
- Tooltip: "MTD VAT Returns may be stale. Click to sync."

### Sync execution

1. Disable button and show spinner (prevent double-click).
2. Call `sync_obligations` with `MTDUtils.getMTDHeaders()`.
3. On success: show **HMRC Obligation Sync Summary** dialog.
4. Re-enable button and refresh list.

### Summary dialog

Shows:

- **Updated** — companies where at least one obligation was created or changed.
- **Unupdated** — companies synced successfully but no changes detected.
- **Note** — companies in ERPNext without a Company MTD Setting (`company_without_mtd_setting`).

On partial failure, Frappe's error dialog shows failed companies; successful upserts from the same run remain committed.

### Status indicators

| Local status | List colour |
|--------------|-------------|
| Open | Red |
| Return Prepared | Yellow |
| Sent To HMRC | Blue |
| Fulfilled | Green |

## Logging

`get_mtd_logger()` records:

- Start of sync per company and date range queried
- Per obligation: change found or no change (company + period key)
- Full exception stack trace for per-company failures

## Edge Cases

| Scenario | Behaviour |
|----------|-----------|
| No Company MTD Setting records | Throw with link to configure |
| ERPNext company without MTD setting | Listed in `company_without_mtd_setting`; not synced |
| HMRC not connected | Company in `failed`; obligations not fetched |
| VRN blocked (over subscription) | Company in `failed` |
| Connection status unknown | Company in `failed` |
| HMRC returns empty obligations array | Company in `unupdated` |
| All companies fail | Throw; `obligation_last_sync` unchanged |
| Some succeed, some fail | Successful upserts committed; throw; `obligation_last_sync` unchanged |
| All succeed | Update `obligation_last_sync`; return success summary |
| Obligation missing from HMRC response | Local record retained unchanged |

## Known Gaps

| Gap | Notes |
|-----|-------|
| Local `Fulfilled`, HMRC returns `O` | Open TODO in code — `O` preserves local status today, so Fulfilled would **not** downgrade to Open; behaviour if HMRC reopens an obligation needs product decision |
| No scheduled sync | Sync is manual only; no Frappe scheduler event |
| No obligation deletion | Stale local records for periods HMRC no longer returns are not cleaned up |
| Commented test date overrides | Hard-coded sandbox dates exist only as commented code in `sync_obligations_for_company`; production always uses settings-derived range |

## Related Specs

| Spec | Relationship |
|------|--------------|
| `02_mtd_connector_subscription.md` | Site credentials; obligation sync settings on same DocType |
| `03_hmrc_connection.md` | Connection gating before fetch |
| `04_hmrc_vat_api_proxy.md` | `fetch_hmrc_obligations` connector call |
| `07_vat_return_preparation.md` | Next step after obligations exist locally |

## Acceptance Criteria

- [ ] Sync processes every company that has a Company MTD Setting record.
- [ ] Date range is Jan 1 of `(today.year - lookback_years)` through today.
- [ ] `should_sync_obligations` returns true when never synced or stale per configured days.
- [ ] Each company sync calls connection assert before `fetch_hmrc_obligations`.
- [ ] New obligations create MTD VAT Return named `{company}-{periodKey}` with status Open.
- [ ] HMRC `F` always sets local status to Fulfilled.
- [ ] HMRC `O` preserves Return Prepared and Sent To HMRC on existing records.
- [ ] Due or received date changes update the record even when status is unchanged.
- [ ] Partial failure commits successful company upserts before throwing.
- [ ] `obligation_last_sync` updates only when no company is in `failed`.
- [ ] List view shows stale warning and Sync Now with fraud headers on sync.
- [ ] Success summary includes updated, unupdated, and companies without MTD setting.
- [ ] Obligations absent from HMRC response are not deleted locally.
