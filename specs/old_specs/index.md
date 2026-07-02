# Spec Index

Specs are numbered in business-flow order. Start with `01-overview.md`, then follow the sequence below when implementing or reviewing a feature area.

| # | Spec | Summary |
|---|------|---------|
| 01 | [01-overview.md](01-overview.md) | App purpose, capability areas, and end-to-end VAT return flow |
| 02 | [02-hmrc-auth.md](02-hmrc-auth.md) | mtd_connector OAuth, connection status, and HMRC VAT proxy auth |
| 03 | [03-company-box-filter-settings.md](03-company-box-filter-settings.md) | Company-specific HMRC VAT box filter configuration and validation |
| 04 | [04-obligation-sync.md](04-obligation-sync.md) | Sync HMRC VAT obligations into local `MTD VAT Return` records |
| 05 | [05-vat-return-preparation.md](05-vat-return-preparation.md) | Return preparation, box-wise data selection, evidence, and totals |
| 06 | [06-fraud-prevention-headers.md](06-fraud-prevention-headers.md) | HMRC fraud prevention header construction and validation |
| 07 | [07-vat-return-submission.md](07-vat-return-submission.md) | VAT return submission, declaration gating, and receipt persistence |
| 08 | [08-test-policy.md](08-test-policy.md) | Minimum automated test coverage expectations for safe evolution |
| 09 | [09-known-gaps.md](09-known-gaps.md) | Known functional and test coverage gaps to address |
| 10 | [10-mtd-connector-subscription.md](10-mtd-connector-subscription.md) | MTD Connector subscription, Stripe Checkout, Stripe billing portal, live status, and key rotation |
| 11 | [11-hmrc-connector-vat-proxy.md](11-hmrc-connector-vat-proxy.md) | HMRC VAT API calls via mtd_connector (JWT, fraud headers, implemented routes) |

## Reading Order

1. **Onboarding** — `01-overview.md`
2. **Core VAT flow** — `02` through `07` (connect → configure → sync → prepare → submit)
3. **Connector integration** — `10-mtd-connector-subscription.md`, `11-hmrc-connector-vat-proxy.md`
4. **Development support** — `08-test-policy.md`, `09-known-gaps.md`

## Implementation Tasks

Task breakdowns live in [tasks/index.md](tasks/index.md). Start with the first unchecked task for the MTD Connector subscription implementation.
