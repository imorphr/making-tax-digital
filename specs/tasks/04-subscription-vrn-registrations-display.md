# Task 04 — Subscription VRN registrations display

Show entitled and over-limit VRNs on `MTD General Settings` from connector `vrn_registrations` when live subscription status is `ACTIVE`, per [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md) and mtd_connector [03_02_api_tenants_me_subscription.md](/home/vishal/projects/imorphr/elixir/mtd_connector/specs/03_02_api_tenants_me_subscription.md).

## Scope

- **In scope:** `mtd_general_settings.js` subscription status HTML rendering.
- **Out of scope:** Persisting `vrn_registrations` in Frappe; backend changes (status API already passthrough); showing VRN pills when status is not `ACTIVE`.

## Implementation

### 1. Status response fields

- [x] Use `vrn_registrations` from `get_subscription_status()` connector passthrough.
- [x] Each entry includes `vrn`, `index`, `entitled`, `registered_at` (display uses `vrn` and `entitled` only).

### 2. Form UI (`mtd_general_settings.js`)

- [x] When status is `ACTIVE` and `vrn_used` / `quantity` are present, show **VAT Registration Numbers Used** `{vrn_used} of {quantity}`.
- [x] Color **VAT Registration Numbers Used** red when `vrn_used >= quantity`, otherwise green.
- [x] When `vrn_registrations` is present, split by `entitled`:
  - **Entitled VRNs** — green pills
  - **Over-limit VRNs** — red pills (only when at least one `entitled = false`)
- [x] When `vrn_used > quantity`, show help note about HMRC usage and increasing quantity or contacting support.
- [x] Do not show VRN pill lists when status is not `ACTIVE`.
- [x] When `vrn_registrations` is absent, keep **VAT Registration Numbers Used** only (backward compatible).

## Acceptance criteria

- [x] `ACTIVE` status with entitled registrations shows green VRN pills under **Entitled VRNs**.
- [x] `ACTIVE` status with `vrn_used > quantity` shows red pills under **Over-limit VRNs** and the help note.
- [x] Non-`ACTIVE` statuses do not show entitled or over-limit VRN pills.
- [x] Connector-owned VRN data is not persisted on `MTD General Settings`.

## Verification

- [ ] Manually verify on a dev site with `ACTIVE` subscription and multiple registered VRNs.
- [ ] Manually verify over-limit state when `vrn_used > quantity`.
