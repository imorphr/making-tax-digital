# Task 05 — HMRC connection status `status` enum

Align Frappe with mtd_connector connection-status API change: `connected` boolean replaced by `status` enum (`not_connected` \| `connected` \| `blocked`), per [02-hmrc-auth.md](../02-hmrc-auth.md), [11-hmrc-connector-vat-proxy.md](../11-hmrc-connector-vat-proxy.md), and mtd_connector [10_07_api_hmrc_connection_status.md](/home/vishal/projects/imorphr/elixir/mtd_connector/specs/10_07_api_hmrc_connection_status.md).

## Scope

- **In scope:** `api/mtd/vat.py`, `company_mtd_setting.js`, specs, Python tests.
- **Out of scope:** OAuth start, VAT proxy routes, connector HTTP client (passthrough unchanged).

## Implementation

### 1. Backend (`HMRCVATClient.get_connection_status`)

- [x] Passthrough connector `{ vrn, status, hmrc_environment }` on success.
- [x] Missing company VRN → `{ vrn: null, status: "not_connected" }`.
- [x] Probe failure (incomplete config, connector error, network) → `{ vrn, status: "unknown" }`.
- [x] Remove `connected` boolean from Frappe degrade responses.

### 2. UI (`company_mtd_setting.js`)

- [x] `connected` → green **Connected**; Reconnect HMRC; Open MTD Test Console when sandbox.
- [x] `not_connected` → red **Not Connected**; Connect HMRC.
- [x] `blocked` → red **Blocked**; no HMRC buttons; short over-limit help note.
- [x] `unknown` → grey **Unable to check**; no HMRC buttons.

## Acceptance criteria

- [x] UI uses `status` not `connected`.
- [x] `blocked` shows no Connect/Reconnect actions.
- [x] Test Console only when `status === "connected"` and `hmrc_environment === "sandbox"`.
- [x] Python tests cover connected, blocked, not_connected, and unknown degrade paths.

## Verification

- [ ] Manually verify Connected / Not Connected / Blocked states on Company MTD Setting.
- [ ] Manually verify Unable to check when subscription is EXPIRED.
