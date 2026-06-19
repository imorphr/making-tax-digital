# Task 01: MTD Connector Subscription

Implement Frappe-native subscription to `mtd_connector` with Stripe Checkout, live subscription status refresh, and key rotation per [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md).

## Task Status

- [x] **Task 01 complete** (check when all acceptance criteria below are complete; then check task **01** in [index.md](./index.md))

## Related Specs

| Spec | Role |
|------|------|
| [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md) | Source of truth for this task |
| [01-overview.md](../01-overview.md) | App purpose and Frappe/ERPNext flow context |
| [08-test-policy.md](../08-test-policy.md) | Python unit test requirements |
| [09-known-gaps.md](../09-known-gaps.md) | Existing test coverage gaps |

## Depends On

- `mtd_connector` task **24**: subscribe challenge callback path and nonce support.
- Existing `MTD General Settings` DocType fields for connector URL, tenant ID, plan ID, key ID, private key, and public key.

## Goal

Allow a user with access to `MTD General Settings` to:

1. Fetch available `mtd_connector` plans.
2. Subscribe or complete payment through Stripe Checkout.
3. Return to `MTD General Settings` after success/cancel redirect.
4. See live connector subscription status without persisting connector-owned state in Frappe.
5. Rotate connector keys when the subscription is `ACTIVE`.

## Out Of Scope

| Item | Reason |
|------|--------|
| Reset subscription config action | Explicitly deferred for v1 |
| Persisting subscription status/checkouts in Frappe | Connector owns subscription state |
| Browser-side calls directly to `mtd_connector` | Backend must hold private key/JWT responsibility |
| Shared HMAC callback secret | Nonce-only callback protection selected for v1 |
| JavaScript unit tests | Project test policy requires only Python tests |
| Changing HMRC VAT submission behavior | Subscription setup is separate from HMRC VAT flows |

## Scope

1. Add DocType field `mtd_connector_vrn_quantity`.
2. Add backend module `api/subscription/connector_subscription.py` for whitelisted subscription APIs.
3. Add connector HTTP helper functions in `imorphr_mtd_connector/mtd_connector.py`.
4. Add RSA key generation and RS256 signing helpers.
5. Add nonce cache helpers for challenge callback.
6. Add whitelisted backend methods for plans, subscribe, status refresh, key rotation, and public challenge callback.
7. Add `MTD General Settings` form UI behavior.
8. Add Python unit tests.

## Module Layout

| Module/File | Responsibility |
|-------------|----------------|
| `mtd_general_settings.json` | Add `mtd_connector_vrn_quantity` field and order it with connector fields |
| `mtd_general_settings.py` | Type hints for new field; keep existing obligation sync helpers |
| `connector_subscription.py` | `ConnectorSubscriptionClient` and whitelisted subscription APIs |
| `imorphr_mtd_connector/mtd_connector.py` | Connector URLs, HTTP calls, JWT signing, nonce handling, internal subscription/HMRC implementations |
| `mtd_general_settings.js` | Form refresh, plan loading, status rendering, subscribe redirect, key rotation action |
| `test_connector_subscription.py` | Unit/API tests for subscription client and whitelisted methods |
| `imorphr_mtd_connector/test_mtd_connector.py` | Unit/API tests for connector helper and VAT proxy HTTP methods |
| `test_mtd_general_settings.py` | DocType/default validation tests if needed |

## Implementation Steps

### 1. DocType Updates

- [x] Add `mtd_connector_vrn_quantity`.
- [x] Use field type `Int`.
- [x] Set default to `1`.
- [x] Set non-negative metadata.
- [x] Use label `Supported VRN Quantity` unless a better Frappe-native label is chosen during implementation.
- [x] Place the field in the connector section near `mtd_connector_plan_id`.
- [x] Regenerate or update the auto-generated type block if this project requires generated DocType typing.

### 2. Connector Configuration Validation

- [x] Add helper to load `MTD General Settings`.
- [x] Add helper to determine if connector config is complete:
  - connector URL
  - tenant ID
  - plan ID
  - key ID
  - private key
  - public key
- [x] Add helper to detect partial/invalid config.
- [x] Reject partial config with a clear Frappe error.
- [x] Validate subscribe quantity is at least `1`.
- [x] Validate connector URL before making HTTP calls.

### 3. Connector URL Helpers

- [x] Normalize `mtd_connector_url` by trimming trailing slash.
- [x] Avoid double `/api/v1` if the user stores a URL ending in `/api/v1`.
- [x] Build:
  - `GET /api/v1/plans?product_tag=mtd`
  - `POST /api/v1/tenants/subscribe`
  - `GET /api/v1/tenants/me/subscriptions/{plan_id}`
  - `POST /api/v1/tenants/me/public-keys/rotate`
- [x] Use structured JSON parsing for connector responses.
- [x] Surface connector error codes/messages to users via `MTDConnectorErrorParser`.
- [x] Never log secrets, JWTs, private keys, or authorization headers.

### 4. RSA Key And JWT Helpers

- [x] Generate 2048-bit RSA key pairs.
- [x] Store private key in existing `Password` field.
- [x] Store public key in existing long text field.
- [x] Generate unique key IDs suitable for connector `kid`.
- [x] Sign connector JWTs with RS256.
- [x] Include fresh `iat`, `exp`, and `jti` per request.
- [x] Add status JWT with scope `tenant.status` and `plan_id`.
- [x] Add key rotation JWT with scope `tenant.keys.rotate` and no required `plan_id`.

### 5. Nonce-Protected Public Challenge Callback

- [x] Generate nonce with high entropy, e.g. `secrets.token_urlsafe(32)`.
- [x] Store nonce in Frappe cache with TTL of about `5` minutes.
- [x] Send nonce to connector as `challenge_callback_nonce`.
- [x] Send challenge callback path as:
  - `/api/method/making_tax_digital.api.subscription.connector_subscription.connector_challenge`
- [x] Implement public whitelisted `connector_challenge`.
- [x] Reject missing/invalid/reused nonce.
- [x] Consume nonce before or atomically with signing.
- [x] Sign only `{subscription_session_id}.{challenge}`.
- [x] Return `subscription_session_id`, `kid`, `challenge`, and `signature`.

### 6. Plans API

- [x] Implement authenticated whitelisted `get_connector_plans`.
- [x] Call `GET /api/v1/plans?product_tag=mtd`.
- [x] Return plan list to form JS.
- [x] Show connector error title and message on failure via `MTDConnectorErrorParser`.
- [x] Do not require JWT for plan fetch because connector plan API is public.

### 7. Subscribe / Complete Payment API

- [x] Implement authenticated whitelisted `subscribe`.
- [x] Generate keys only when local connector keys are absent.
- [x] Treat partial config as invalid.
- [x] Use `frappe.utils.get_url()` for `client_base_url` and `iss`.
- [x] Use `frappe.utils.get_url("/app/mtd-general-settings")` for success and cancel URLs.
- [x] Send selected `plan_id` and `mtd_connector_vrn_quantity` as connector `quantity`.
- [x] Persist only after connector subscribe success:
  - tenant ID
  - plan ID
  - VRN quantity
  - key ID
  - private key
  - public key
- [x] Return `checkout_url` to JS.
- [x] JS redirects immediately to Stripe Checkout.

### 8. Subscription Status API

- [x] Implement authenticated whitelisted `get_subscription_status`.
- [x] Require complete local connector config.
- [x] Sign fresh JWT with `tenant.status`.
- [x] Call `GET /api/v1/tenants/me/subscriptions/{plan_id}`.
- [x] Return connector status response without key or JWT material.
- [x] Do not persist connector-owned status fields.

### 9. Key Rotation API

- [x] Implement authenticated whitelisted `rotate_connector_keys`.
- [x] Require complete local connector config.
- [x] Require live status `ACTIVE` before showing/using rotation.
- [x] Generate new key pair and key ID.
- [x] Sign rotate request with current private key.
- [x] Call `POST /api/v1/tenants/me/public-keys/rotate`.
- [x] Persist new key ID, private key, and public key only after connector success.
- [x] Return raw connector result to JS.

### 10. Form UI

- [x] Add `refresh(frm)` handler in `mtd_general_settings.js`.
- [x] On refresh, detect local connector config state.
- [x] If complete, call backend status method automatically.
- [x] Render status in a dashboard or HTML area without saving it to the DocType.
- [x] Add manual `Refresh Subscription Status` action when complete config exists.
- [x] Show plan choices only when not configured or status is `EXPIRED`.
- [x] Show Subscribe / Complete Payment when:
  - not configured
  - status is `PAYMENT_PENDING`
  - status is `EXPIRED`
- [x] Hide Subscribe when status is `PAYMENT_IN_PROGRESS`, `ACTIVE`, or `UNDER_GRACE_PERIOD`.
- [x] Show Rotate Keys only when status is `ACTIVE`.
- [x] Display connector error title and message via `MTDConnectorErrorParser`.

### 11. Tests

- [x] Add tests for connector URL normalization and path construction.
- [x] Add tests for complete vs partial local config validation.
- [x] Add tests for JWT payload/header shape without exposing raw private key.
- [x] Add tests for nonce cache success, missing nonce, invalid nonce, and reuse rejection.
- [x] Add tests for plan fetch success and connector error surfacing.
- [x] Add tests for subscribe success:
  - nonce generated
  - callback path sent
  - tenant/key fields persisted after success
  - checkout URL returned
- [x] Add tests for subscribe failure without persisting partial connector response state.
- [x] Add tests for status fetch with signed JWT.
- [x] Add tests for key rotation success and connector error surfacing.
- [x] Use `FrappeTestCase`.
- [x] Mock external HTTP calls.

## Acceptance Criteria

- [x] `MTD General Settings` has `mtd_connector_vrn_quantity` defaulting to `1`.
- [x] Plans are fetched from `mtd_connector`, not hardcoded.
- [x] Subscribe sends `challenge_callback_path` and one-time `challenge_callback_nonce`.
- [x] Public challenge callback rejects missing, invalid, or reused nonce.
- [x] Public challenge callback signs only connector challenge input.
- [x] Subscribe redirects user to returned Stripe Checkout URL.
- [x] Subscription status refresh happens through Frappe backend and does not expose keys/JWTs to browser JS.
- [x] Connector-owned status fields are not persisted in Frappe.
- [x] Rotate Keys is available only when live status is `ACTIVE`.
- [x] Raw connector error codes/messages are surfaced.
- [x] Python unit tests cover success and failure paths.

## Verification

- [x] Run targeted Python tests for `mtd_general_settings` connector code.
- [ ] Run all Python tests for the app when Docker container ID/name and site name are available.
- [ ] Manually verify Subscribe UI in a dev site against local `mtd_connector`.
- [ ] Manually verify Stripe success/cancel returns to `/app/mtd-general-settings`.
- [ ] Manually verify status refresh after returning from Stripe.
