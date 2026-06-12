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
