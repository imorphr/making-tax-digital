# Overview

## Purpose

This repository is a Frappe app that enables **UK Making Tax Digital (MTD) VAT filing** from ERPNext.

The app lets accountants and finance teams:

- Subscribe the ERPNext site to the iMORPHr MTD Connector
- Connect each company VAT Registration Number (VRN) to HMRC
- Configure how ERPNext General Ledger data maps to HMRC VAT return boxes
- Sync VAT obligations from HMRC into local records
- Prepare, review, and submit VAT returns to HMRC
- Retain submission receipts and line-level evidence for audit

## Technology Stack

| Layer | Technology |
|-------|------------|
| Framework | Frappe |
| ERP dependency | ERPNext (required) |
| Backend | Python |
| Frontend | JavaScript (Frappe desk) |
| External connector | iMORPHr MTD Connector (`https://mtd.imorphr.com`) |
| HMRC access | Via MTD Connector proxy (not direct from this app) |
| Billing | Stripe (via MTD Connector) |

## Architecture

This app does **not** call HMRC APIs directly. All HMRC traffic is routed through the **iMORPHr MTD Connector**, authenticated with **RSA JWTs** issued by the site and stored in **MTD General Settings**.

```mermaid
flowchart TB
    subgraph User["ERPNext User"]
        UI[Desk Forms / Lists / Reports]
    end

    subgraph App["making_tax_digital"]
        Settings["MTD General Settings"]
        Company["Company MTD Setting"]
        Returns["MTD VAT Return"]
        FP["Fraud Prevention Headers"]
        Connector["mtd_connector.py"]
    end

    subgraph ERPNext["ERPNext"]
        GL["GL Entry"]
        CompanyDoc["Company (VRN)"]
        Invoices["Sales / Purchase Invoice"]
    end

    subgraph External["External Services"]
        MTDC["iMORPHr MTD Connector"]
        HMRC["HMRC VAT MTD API"]
        Stripe["Stripe"]
    end

    UI --> Settings & Company & Returns
    Returns --> GL
    Company --> CompanyDoc
    Returns --> Connector
    Company --> Connector
    Connector --> FP
    Connector --> MTDC
    MTDC --> HMRC
    MTDC --> Stripe
```

### Key integration boundaries

| Boundary | Responsibility |
|----------|----------------|
| **This app** | Box filter configuration, GL-based return preparation, local obligation/return records, fraud prevention header assembly, desk UX |
| **MTD Connector** | Site subscription, tenant credentials, HMRC OAuth, HMRC VAT API proxy, Stripe checkout and billing portal |
| **HMRC** | Authoritative obligations, return acceptance, fulfilment status |
| **ERPNext** | Company VRN (`Company.tax_id`), chart of accounts, GL entries, sales/purchase invoices |

## Capability Areas

The app is organised into the following functional areas. Each area will have its own numbered spec under `specs/`.

| Area | Summary | Planned spec |
|------|---------|--------------|
| MTD Connector subscription | Site-level subscribe flow, tenant ID, RSA keys, plan selection, Stripe checkout, billing portal, key rotation | `02_mtd_connector_subscription.md` |
| HMRC connection and OAuth | Per-company VRN link to HMRC, connection status display, OAuth start | `03_hmrc_connection.md` |
| HMRC VAT API proxy | Obligations, submit, VRN check, fraud feedback via connector JWT | `04_hmrc_vat_api_proxy.md` |
| Company box filter configuration | Per-company filters mapping GL data to HMRC boxes 1–9 | `05_company_box_filter_settings.md` |
| Obligation sync | Pull HMRC obligations into `MTD VAT Return` records | `06_obligation_sync.md` |
| VAT return preparation | Box-wise GL query, evidence rows, calculated totals | `07_vat_return_preparation.md` |
| VAT return submission | Finalised payload, declaration, receipt persistence | `08_vat_return_submission.md` |
| Fraud prevention headers | HMRC `Gov-*` header construction (client + server) | `09_fraud_prevention_headers.md` |
| Reporting and evidence | Box filter preview and return drill-down reports | `10_reporting_and_evidence.md` |
| Installation and bootstrap | Post-install defaults, workspace, login hooks | `11_installation_and_bootstrap.md` |

## Data Model

### DocTypes

| DocType | Scope | Purpose |
|---------|-------|---------|
| **MTD General Settings** | Single (per site) | Connector URL, subscription credentials (tenant, plan, RSA keys), obligation sync settings, MFA header salt |
| **Company MTD Setting** | One per company | VAT scheme, per-box GL filter settings, HMRC connection status display |
| **MTD VAT Return** | One per obligation (`{company}-{period_key}`) | Obligation dates, nine HMRC box amounts, status lifecycle, frozen box settings snapshot, submission receipt |
| **MTD VAT Return Entry** | Many per return | Line-level GL/invoice evidence captured at prepare time |
| **Latest 2FA User Login** | One per user | Latest 2FA method and timestamp for `Gov-Client-Multi-Factor` fraud header |

### Reports

| Report | Purpose |
|--------|---------|
| **MTD Box Setting Report** | Interactive GL preview while configuring per-box filters |
| **MTD VAT Return Report** | Read-only hierarchical drill-down of a prepared or submitted return |

### Workspace

The **Making Tax Digital** workspace provides shortcuts to:

- MTD VAT Return
- MTD General Settings
- Company MTD Setting

## VAT Return Status Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Open: Obligation synced from HMRC
    Open --> ReturnPrepared: Prepare Return
    ReturnPrepared --> SentToHMRC: Submit to HMRC
    SentToHMRC --> Fulfilled: HMRC marks obligation fulfilled
    Open --> Fulfilled: HMRC already fulfilled on sync
```

| Status | Meaning |
|--------|---------|
| **Open** | Obligation exists locally; not yet prepared |
| **Return Prepared** | Box totals computed from GL data; evidence rows stored; box settings snapshot frozen |
| **Sent To HMRC** | Return submitted; receipt fields populated; document submitted |
| **Fulfilled** | HMRC obligation status is fulfilled (set or updated on sync) |

Returns in **Sent To HMRC** or **Fulfilled** cannot be re-prepared. Returns in **Return Prepared** may be re-prepared (recalculated).

## HMRC VAT Boxes

Nine boxes map to ERPNext GL data and calculated totals:

| Box | Key | Type | Description |
|-----|-----|------|-------------|
| 1 | `vatDueSales` | FETCH | VAT due on sales |
| 2 | `vatDueAcquisitions` | FETCH | VAT due on acquisitions |
| 3 | `totalVatDue` | CALCULATE | Box 1 + Box 2 |
| 4 | `vatReclaimedCurrPeriod` | FETCH | VAT reclaimed |
| 5 | `netVatDue` | CALCULATE | abs(Box 3 − Box 4) |
| 6 | `totalValueSalesExVAT` | FETCH | Total sales ex VAT |
| 7 | `totalValuePurchasesExVAT` | FETCH | Total purchases ex VAT |
| 8 | `totalValueGoodsSuppliedExVAT` | FETCH | Goods supplied ex VAT |
| 9 | `totalAcquisitionsExVAT` | FETCH | Acquisitions ex VAT |

**FETCH** boxes pull data from GL entries using company-specific filters. **CALCULATE** boxes are derived from other box totals. Boxes 1, 4, 6, and 7 require configured filters before preparation.

## End-to-End Business Flow

1. **Install the app**
   - Post-install hook sets MFA header salt, obligation sync defaults, and default connector URL.

2. **Subscribe the site** (MTD General Settings)
   - Select a connector plan and complete Stripe checkout.
   - Connector provisions tenant ID and RSA key pair on the site.

3. **Configure each company** (Company MTD Setting)
   - Set VAT scheme.
   - Configure per-box GL filters using the MTD Box Setting Report.
   - Connect the company VRN to HMRC via connector OAuth.

4. **Sync obligations** (MTD VAT Return list)
   - Fetch obligations from HMRC for all configured companies.
   - Create or update local `MTD VAT Return` records.

5. **Prepare a return** (MTD VAT Return form)
   - Query GL data per FETCH box using saved filters.
   - Bulk-insert evidence into `MTD VAT Return Entry`.
   - Calculate Box 3 and Box 5; apply HMRC rounding rules.
   - Snapshot box settings; set status to **Return Prepared**.

6. **Submit to HMRC** (MTD VAT Return form)
   - User confirms legal declaration.
   - App sends finalised nine-box payload with fraud prevention headers.
   - Store receipt metadata; set status to **Sent To HMRC**; submit document.

7. **Re-sync obligations**
   - Later sync updates obligation status; HMRC-fulfilled obligations move to **Fulfilled**.

## Post-Install Defaults

| Setting | Default |
|---------|---------|
| `mtd_connector_url` | `https://mtd.imorphr.com` |
| `show_sync_warning_after_days` | `1` |
| `obligation_sync_lookback_years` | `2` |
| `multi_factor_header_reference_salt` | Random 64-character hex string |

## Permissions (Current State)

All MTD DocTypes are currently restricted to **System Manager**. The MTD Box Setting Report is also available to **Accounts User**, **Accounts Manager**, and **Auditor**.

## Out of Scope (This App)

- Direct HMRC API credentials on the Frappe site (handled by MTD Connector)
- Income Tax Self Assessment or other MTD regimes (VAT only)
- Scheduled/automatic obligation sync (sync is user-triggered from the list view)
- Payment of VAT liabilities to HMRC

## Spec Reading Order

Read specs in numbered sequence. Start here, then follow the planned spec list in the capability areas table above.

1. **Onboarding** — this document (`01_overview.md`)
2. **Setup** — connector subscription, HMRC connection (`02`–`04`)
3. **Configuration** — box filters (`05`)
4. **Core VAT flow** — sync, prepare, submit (`06`–`08`)
5. **Cross-cutting** — fraud prevention, reporting, installation (`09`–`11`)

Legacy specs from a previous documentation pass are archived under `specs/old_specs/` for reference only. New work should follow the numbered specs in `specs/`.
