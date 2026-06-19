# Task 02: Persisted Subscribe Setup

Update the Frappe-side `mtd_connector` subscription lifecycle so site-owned setup is persisted before calling the connector subscribe API, and only connector tenant ID is written after a successful subscribe response.

## Task Status

- [x] **Task 02 complete** (check when all acceptance criteria below are complete; then check task **02** in [index.md](./index.md))

## Related Specs

| Spec | Role |
|------|------|
| [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md) | Source of truth for the updated subscribe lifecycle |
| [01-overview.md](../01-overview.md) | App purpose and Frappe/ERPNext flow context |
| [08-test-policy.md](../08-test-policy.md) | Python unit test requirements |

## Goal

Allow subscribe retries to reuse the same persisted key ID, private key, and public key when a previous subscribe attempt failed before `mtd_connector` returned a tenant ID.

## Implementation Steps

### 1. Configuration State Model

- [x] Add explicit backend helpers for local connector setup states:
  - not configured
  - key-ready pending setup
  - complete subscribed setup
  - invalid partial setup
- [x] Treat key ID, private key, public key, plan ID, and supported VRN quantity without tenant ID as valid pending setup.
- [x] Treat only inconsistent local state as invalid.
- [x] Keep tenant ID required for status refresh and key rotation.

### 2. Subscribe Persistence Flow

- [x] Generate key ID, private key, and public key when no complete key set exists.
- [x] Persist selected plan ID, supported VRN quantity, key ID, private key, and public key before calling `POST /api/v1/tenants/subscribe`.
- [x] Reuse persisted plan ID, supported VRN quantity, key ID, private key, and public key on retry.
- [x] On successful subscribe response, persist only `mtd_connector_tenant_id`.
- [x] If subscribe fails, keep the persisted setup and surface the connector error.

### 3. Nonce Cache

- [x] Stop caching private key or public key material for challenge callbacks.
- [x] Cache only one-time nonce metadata, including the current key ID.
- [x] In `connector_subscription.connector_challenge` (delegating to `mtd_connector.process_connector_challenge`), load the persisted private key from `MTD General Settings`.
- [x] Reject nonce use when cached key ID does not match current `mtd_connector_key_id`.
- [x] Continue consuming nonce before or atomically with signing.

### 4. Form UI

- [x] Detect key-ready pending setup without tenant ID.
- [x] Show setup-pending copy instead of invalid configuration copy for this state.
- [x] Show Subscribe / Continue action for key-ready pending setup.
- [x] Do not call subscription status refresh until tenant ID is present.
- [x] Continue showing status refresh and status-driven actions only for complete subscribed setup.

### 5. Tests

- [x] Update tests for partial vs valid pending local setup.
- [x] Add subscribe success test proving setup fields are persisted before connector call and tenant ID is written after success.
- [x] Add subscribe failure test proving key ID, private key, public key, plan ID, and quantity remain persisted while tenant ID remains empty.
- [x] Add retry test proving subscribe reuses the persisted key ID and public key after a previous failure.
- [x] Add challenge callback test proving nonce cache contains no key material and callback signs with persisted private key.
- [x] Update UI-adjacent/backend behavior tests where existing assumptions considered keys without tenant ID invalid.

## Acceptance Criteria

- [x] Keys, plan ID, and supported VRN quantity are persisted before connector subscribe is called.
- [x] Subscribe success writes only connector tenant ID after the connector response.
- [x] Subscribe failure leaves key-ready pending setup available for retry.
- [x] Retrying Subscribe uses the same persisted key ID and public key.
- [x] Public challenge callback signs with the persisted private key and rejects stale/mismatched nonce metadata.
- [x] Status refresh and key rotation still require complete setup including tenant ID.
- [x] User-facing UI treats key-ready pending setup as recoverable, not invalid.
- [x] Python unit tests cover the new lifecycle.

## Verification

- [x] Run targeted Python tests for `mtd_general_settings` connector code.
- [ ] Run all Python tests for the app when Docker container ID/name and site name are available.
- [ ] Manually verify a failed subscribe can be retried from `MTD General Settings` without generating a new key.
