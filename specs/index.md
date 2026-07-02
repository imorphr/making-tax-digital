# Spec Index

Specs are numbered in business-flow order. Start with `01_overview.md`, then follow the sequence below when implementing or reviewing a feature area.

| # | Spec | Summary |
|---|------|---------|
| 01 | [01_overview.md](01_overview.md) | App purpose, architecture, capability areas, data model, and end-to-end VAT return flow |
| 02 | [02_mtd_connector_subscription.md](02_mtd_connector_subscription.md) | MTD Connector subscription, Stripe Checkout, challenge callback, status, billing portal, and key rotation |
| 03 | [03_hmrc_connection.md](03_hmrc_connection.md) | Per-company HMRC OAuth, connection status, UI actions, obligation-sync gating, and sandbox test console |
| 04 | [04_hmrc_vat_api_proxy.md](04_hmrc_vat_api_proxy.md) | HMRC VAT API proxy via MTD Connector: JWT, fraud headers, obligations, submit, VRN check, and errors |
| 05 | [05_company_box_filter_settings.md](05_company_box_filter_settings.md) | Per-company HMRC box filters, MTD Box Setting Report UX, validation, and GL mapping |
| 06 | [06_obligation_sync.md](06_obligation_sync.md) | HMRC obligation sync into MTD VAT Return records, status mapping, and list UX |
| 07 | [07_vat_return_preparation.md](07_vat_return_preparation.md) | GL-based VAT return preparation, evidence rows, calculated boxes, rounding, and form UX |
| 08 | [08_vat_return_submission.md](08_vat_return_submission.md) | Submit prepared returns to HMRC, declaration gating, receipt persistence, and form UX |
| 09 | [09_fraud_prevention_headers.md](09_fraud_prevention_headers.md) | HMRC Gov-* fraud prevention header collection, validation, assembly, and connector integration |
| 10 | [10_reporting_and_evidence.md](10_reporting_and_evidence.md) | MTD Box Setting and MTD VAT Return hierarchical reports, shared tree utilities, and evidence drill-down |
| 11 | [11_installation_and_bootstrap.md](11_installation_and_bootstrap.md) | App install hook, post-install defaults, hooks, workspace, asset bundles, and login bootstrap |

## Reading Order

1. **Onboarding** — `01_overview.md`
2. **Setup** — `02` through `04` (connector subscription, HMRC connection, VAT API proxy)
   - `02_mtd_connector_subscription.md` — site subscription (complete)
   - `03_hmrc_connection.md` — per-company HMRC link (complete)
   - `04_hmrc_vat_api_proxy.md` — VAT API integration contract (complete)
3. **Configuration** — `05` (company box filters)
   - `05_company_box_filter_settings.md` — per-company GL-to-box mapping (complete)
4. **Core VAT flow** — `06` through `08` (sync, prepare, submit)
   - `06_obligation_sync.md` — HMRC obligations to local records (complete)
   - `07_vat_return_preparation.md` — GL-based return preparation (complete)
   - `08_vat_return_submission.md` — submit to HMRC with receipt (complete)
5. **Cross-cutting** — `09` through `11` (fraud prevention, reporting, installation)
   - `09_fraud_prevention_headers.md` — Gov-* header construction (complete)
   - `10_reporting_and_evidence.md` — hierarchical VAT reports and evidence drill-down (complete)
   - `11_installation_and_bootstrap.md` — install hook, defaults, workspace, and bundles (complete)

## Legacy Specs

Previous documentation is archived under [old_specs/](old_specs/) for reference only. Do not extend those files; add or update numbered specs in this directory instead.
