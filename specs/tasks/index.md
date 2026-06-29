# Implementation Tasks

Ordered implementation tasks for the Making Tax Digital Frappe app. Each task should be implemented independently and checked off as work is completed.

**Before any task:** Read [../index.md](../index.md), [../01-overview.md](../01-overview.md), and the related spec files listed in the task.

**After any task:** Run the relevant Python unit tests. When test container ID or site name is not available, ask for them before running tests.

## How to track status

- Use Markdown checkboxes: `- [ ]` not done, `- [x]` done.
- Check items in the task file as steps, acceptance criteria, and verification are completed.
- When all acceptance criteria in a task file are checked, check the task's box in this index.

## Task index

- [x] **01** — [MTD Connector subscription](./01-mtd-connector-subscription.md) — Frappe-native Stripe subscription through `mtd_connector`, nonce-protected challenge callback, live status refresh, and key rotation per [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md)
- [x] **02** — [Persisted subscribe setup](./02-mtd-connector-persisted-subscribe-setup.md) — Persist key ID, key pair, plan, and quantity before subscribe; treat key-ready setup without tenant ID as valid retry state per [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md)
- [x] **04** — [Subscription VRN registrations display](./04-subscription-vrn-registrations-display.md) — Show entitled and over-limit VRN pills on `MTD General Settings` when status is `ACTIVE`, from connector `vrn_registrations` per [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md)
- [x] **05** — [HMRC connection status enum](./05-hmrc-connection-status-enum.md) — Use connector `status` (`not_connected` \| `connected` \| `blocked`) on `Company MTD Setting`; degrade to `unknown` on probe failure per [02-hmrc-auth.md](../02-hmrc-auth.md)
- [ ] **06** — [Stripe billing portal](./06-stripe-billing-portal.md) — **Billing portal** link on `MTD General Settings` via `get_billing_portal_url` and connector `POST /api/v1/tenants/me/billing-portal` per [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md)

## HMRC VAT proxy — Frappe app (tasks 03+)

Work **mtd_connector Task 46** first when submission requires enriched success JSON with receipt fields.

- [x] **03** — [VAT return submit via connector](./03-vat-return-submit-via-connector.md) — `submit_hmrc_vat_return` in `imorphr_mtd_connector/mtd_connector.py`; delegate from `HMRCVATClient.submit_tax_return`; parse `receiptFieldsFromHmrcResponseHeaders`; remove `run_in_hmrc_sandbox`; DocType submission tests per [07-vat-return-submission.md](../07-vat-return-submission.md) and [11-hmrc-connector-vat-proxy.md](../11-hmrc-connector-vat-proxy.md). **Depends on:** mtd_connector [Task 46](/home/vishal/projects/imorphr/elixir/mtd_connector/specs/tasks/46_vat_returns_enrich_success_json_receipt_fields.md)
