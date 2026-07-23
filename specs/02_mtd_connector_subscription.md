# MTD Connector Subscription

## Purpose

Before any HMRC VAT operation can run, the ERPNext site must be subscribed to the **iMORPHr MTD Connector**. This area covers:

- Discovering connector plans and selecting a subscription
- Generating and persisting site RSA credentials
- Proving site ownership via a signed challenge callback
- Completing payment through Stripe Checkout (hosted by the connector)
- Viewing live subscription status, VRN entitlements, and billing options
- Rotating connector public keys

This spec covers site-level subscription only. Per-company HMRC OAuth is covered in `03_hmrc_connection.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| MTD General Settings subscription fields and UI | HMRC OAuth per company |
| Whitelisted subscription APIs | HMRC VAT API calls |
| `mtd_connector.py` subscription functions | Fraud prevention header construction |
| Challenge callback (`connector_challenge`) | Obligation sync settings (documented in `06_obligation_sync.md`) |
| Stripe Checkout redirect and billing portal | Stripe webhook handling (connector-side) |
| Connector error parsing for subscription calls | |

## Prerequisites

- App installed (`after_install` sets default connector URL to `https://mtd.imorphr.com` if empty).
- User has **System Manager** role (only role with access to MTD General Settings).
- MTD Connector URL configured (via menu action on the form if not already set).

## Data Model

Subscription state is stored on the **MTD General Settings** single DocType.

| Field | Type | Writable | Purpose |
|-------|------|----------|---------|
| `mtd_connector_url` | Data (URL) | Yes (via menu dialog) | Base URL of the MTD Connector (hidden on form; default `https://mtd.imorphr.com`) |
| `mtd_connector_tenant_id` | Data | No (set by subscribe) | Connector-assigned tenant identifier |
| `mtd_connector_plan_id` | Data | No (set by subscribe) | Selected Stripe plan / price ID |
| `mtd_connector_vrn_quantity` | Int | No (set by subscribe) | Number of VRNs the subscription supports |
| `mtd_connector_key_id` | Data | No (set by subscribe / rotate) | Key ID (`kid`) for JWT header and challenge signing |
| `mtd_connector_private_key` | Password | No (set by subscribe / rotate) | RSA private key PEM (site secret) |
| `mtd_connector_public_key` | Long Text | No (set by subscribe / rotate) | RSA public key PEM (registered with connector) |
| `mtd_connector_subscription_status_html` | HTML | N/A | Rendered subscription dashboard (client-side) |
| `mtd_support_note_html` | HTML | N/A | Support contact note |
| `mtd_billing_help_html` | HTML | N/A | Billing help FAQs (always visible) |

### Complete configuration check

Authenticated connector operations (status, billing portal, key rotation, and all HMRC calls) require all of the following to be non-empty:

- `mtd_connector_url`
- `mtd_connector_tenant_id`
- `mtd_connector_plan_id`
- `mtd_connector_key_id`
- `mtd_connector_private_key`
- `mtd_connector_public_key`

`mtd_connector_vrn_quantity` is not part of this completeness check.

If configuration is incomplete, the app throws a user-facing message linking to MTD General Settings.

## Architecture

```mermaid
sequenceDiagram
    participant User
    participant Form as MTD General Settings (JS)
    participant API as connector_subscription.py
    participant Conn as mtd_connector.py
    participant Cache as Frappe Cache
    participant MTDC as MTD Connector
    participant Stripe as Stripe Checkout

    User->>Form: Subscribe (plan + VRN quantity)
    Form->>API: subscribe(plan_id, quantity)
    API->>Conn: subscribe_to_connector()
    Conn->>Conn: Generate/reuse RSA keys
    Conn->>Conn: save_subscribe_setup()
    Conn->>Cache: Cache challenge nonce (300s)
    Conn->>Conn: db.commit()
    Conn->>MTDC: POST /api/v1/tenants/subscribe
    MTDC->>API: connector_challenge (guest, nonce-secured)
    API->>Conn: process_connector_challenge()
    Conn->>Cache: Pop nonce (one-time use)
    Conn-->>MTDC: RS256 signature
    MTDC-->>Conn: tenant_id, checkout_url
    Conn->>Conn: save_subscribe_tenant_id()
    Conn-->>API: checkout_url
    API-->>Form: checkout_url
    Form->>Stripe: Redirect user

    User->>Stripe: Complete payment
    Stripe-->>User: Redirect to success_url (MTD General Settings)
    User->>Form: Refresh subscription status
    Form->>API: get_subscription_status(reconcile_checkout=true)
    API->>MTDC: GET subscription status (JWT)
```

## Cryptography

### RSA key pair

- Algorithm: **RSA 2048**, public exponent 65537
- Private key format: PKCS8 PEM (unencrypted)
- Public key format: SubjectPublicKeyInfo PEM
- Key ID format: `frappe-mtd-{YYYYMMDDHHMMSS}-{8 hex chars}`

Keys are generated on first subscribe if any of `kid`, private key, or public key is missing. On retry after a failed subscribe, existing persisted keys are **reused**.

### Challenge signing

The connector verifies site ownership by calling back with a challenge. The site signs:

```
{subscription_session_id}.{challenge}
```

using RS256 (PKCS1v15 + SHA256), returning a base64url signature.

### JWT for authenticated connector calls

Subscription status, billing portal, and key rotation use RS256 JWTs:

| Claim | Value |
|-------|-------|
| `alg` | `RS256` |
| `kid` | `mtd_connector_key_id` |
| `iss` | Site base URL (`get_url()`) |
| `tenant_id` | `mtd_connector_tenant_id` |
| `plan_id` | `mtd_connector_plan_id` (when required) |
| `scope` | Operation-specific (see below) |
| `iat` / `exp` | Issued now; expires in **300 seconds** |
| `jti` | Random UUID |

| Operation | JWT scope |
|-----------|-----------|
| Subscription status | `tenant.status` |
| Billing portal | `tenant.billing` |
| Key rotation | `tenant.keys.rotate` |

JWT is sent as `Authorization: Bearer {token}`.

## Subscribe Flow

### 1. User initiates subscribe

From MTD General Settings, the user opens the subscribe dialog when:

- No `mtd_connector_tenant_id` exists, **or**
- Subscription status is `PAYMENT_PENDING` or `EXPIRED`

Dialog fields:

| Field | Description |
|-------|-------------|
| Plan | Fetched from connector (`product_tag=mtd`) |
| Supported VRN quantity | Minimum 1; each company connected to HMRC consumes one VRN slot |
| Total cost | Read-only; `plan.price × quantity` |

Primary action redirects the browser to Stripe Checkout.

### 2. Server-side subscribe (`subscribe_to_connector`)

1. Validate quantity ≥ 1.
2. Resolve or generate RSA key pair.
3. Persist plan, quantity, and keys via `save_subscribe_setup()`.
4. Generate a challenge callback nonce; cache `{kid}` in Frappe cache for **300 seconds**.
5. **Commit the database** so the challenge callback (which may run immediately) can read persisted keys.
6. `POST` subscribe payload to connector:

| Field | Value |
|-------|-------|
| `client_base_url` | Site base URL |
| `iss` | Site base URL |
| `public_key_pem` | Site public key |
| `kid` | Key ID |
| `plan_id` | Selected plan |
| `quantity` | VRN quantity |
| `success_url` | MTD General Settings form URL |
| `cancel_url` | MTD General Settings form URL |
| `challenge_callback_path` | `/api/method/making_tax_digital.api.subscription.connector_subscription.connector_challenge` |
| `challenge_callback_nonce` | One-time nonce |

7. Require `checkout_url` in response; throw if missing.
8. Persist `tenant_id` from response via `save_subscribe_tenant_id()`.
9. Return checkout URL and metadata to the client.

### Subscribe persistence rules

| Event | Keys / plan / quantity | Tenant ID |
|-------|------------------------|-----------|
| Subscribe request sent | Saved **before** connector call | Not yet set |
| Subscribe succeeds | Retained | Saved **after** connector call |
| Subscribe fails (connector error) | Retained (keys reused on retry) | Not set |
| Missing `tenant_id` in success response | — | Throws error |

### 3. Challenge callback (`connector_challenge`)

- **Whitelisted with `allow_guest=True`** — secured by one-time nonce, not session auth.
- Connector calls with `subscription_session_id`, `challenge`, and `challenge_callback_nonce`.
- Nonce is popped from cache (single use); must match current `mtd_connector_key_id`.
- Returns `{subscription_session_id, kid, challenge, signature}`.
- Invalid, missing, or expired nonce throws an error.

### 4. Post-checkout

User returns to MTD General Settings via `success_url` or `cancel_url`. The form refresh action calls `get_subscription_status` with `reconcile_checkout=true` to ask the connector to reconcile Stripe checkout state.

## Subscription Status

### Fetching status

`get_subscription_status` calls:

```
GET /api/v1/tenants/me/subscriptions/{plan_id}?reconcile_checkout=true|false
```

with JWT scope `tenant.status`.

If the status call throws any exception, the API layer returns `{"status": "UNKNOWN"}` rather than failing the form.

### Status values and UI behaviour

| Status | Pill colour | Subscribe button | Billing portal | Rotate keys menu |
|--------|-------------|------------------|----------------|------------------|
| *(no tenant)* `UNSUBSCRIBED` | Red | Subscribe | Hidden | Hidden |
| `ACTIVE` | Green | Hidden | Shown | Shown |
| `PAST_DUE` | Orange | Hidden | Shown | Hidden |
| `PAYMENT_PENDING` | Orange | Complete Payment | Shown | Hidden |
| `PAYMENT_IN_PROGRESS` | Blue | Complete Payment (resume Checkout) | Shown | Hidden |
| `CANCELLED` | Orange | Resubscribe | Shown | Hidden |
| `EXPIRED` | Red | Resubscribe | Shown | Hidden |
| `UNKNOWN` | Gray | Hidden | Hidden | Hidden |

### Status dashboard (when subscribed)

When status is not `UNSUBSCRIBED`, the HTML dashboard shows:

- Subscription status pill with refresh button
- Plan name, price, and renewal duration (fetched via `get_connector_plan`)
- When `ACTIVE`:
  - Subscription expiry datetime
  - VRN usage: `{vrn_used} of {quantity}`
  - Entitled VRN pills (green)
  - Over-limit VRN pills (red), if any
  - Over-limit help note when `vrn_used > quantity`
- When `PAST_DUE`: orange inline note — payment issue; update payment method via Billing Portal to restore HMRC access
- When `CANCELLED`: orange inline note — subscription cancelled; Resubscribe to restore HMRC access
- When `EXPIRED`: orange inline note — subscription expired; Resubscribe to restore HMRC access

Refresh with `reconcile_checkout=true` is used after returning from Stripe.

### VRN entitlements

`quantity` on subscribe sets how many VRNs the tenant may use for HMRC connection and filing. The connector returns:

- `vrn_used` — total registered VRNs
- `vrn_registrations` — list of `{vrn, entitled}` entries

VRNs marked `entitled: false` are over the subscription limit. HMRC operations for those companies are blocked (see `03_hmrc_connection.md`).

## Billing Portal

Shown on the status dashboard for every status except `UNSUBSCRIBED` and `UNKNOWN`. The connector accepts portal sessions when status is `ACTIVE`, `PAST_DUE`, `CANCELLED`, or `EXPIRED` and a Stripe customer exists; other statuses may return `billing.no_stripe_customer` or `subscription.status_forbidden` (handled as friendly messages where known).

`get_billing_portal_url` calls:

```
POST /api/v1/tenants/me/billing-portal
Body: { "return_url": "<MTD General Settings URL>" }
```

JWT scope: `tenant.billing`.

Opens returned `portal_url` in a new browser tab.

### Known billing errors (client-handled)

| Error code | User message |
|------------|--------------|
| `billing.no_stripe_customer` | Complete subscription payment first, or refresh status |
| `subscription.suspended` | Contact support@imorphr.com |

## Key Rotation

Available from the form menu when status is `ACTIVE`.

1. Generate new RSA key pair and key ID locally.
2. `POST /api/v1/tenants/me/public-keys/rotate` with new public key, `kid`, and `algorithm: RS256`.
3. JWT scope: `tenant.keys.rotate` (signed with **current** private key).
4. On success, persist new `kid`, private key, and public key on MTD General Settings.

User must confirm before rotation. Future connector API calls use the new key.

## Whitelisted APIs

Module: `making_tax_digital.api.subscription.connector_subscription`

| Method | Permission | Description |
|--------|------------|-------------|
| `get_connector_plans` | MTD General Settings read | List MTD plans |
| `get_connector_plan` | read | Fetch single plan by ID |
| `subscribe` | write | Start subscribe flow; returns `checkout_url` |
| `get_subscription_status` | read | Live status; swallows errors → `UNKNOWN` |
| `get_billing_portal_url` | write | Stripe billing portal URL |
| `rotate_connector_keys` | write | Rotate site public key on connector |
| `connector_challenge` | **guest** (nonce) | Challenge callback for connector |

`ConnectorSubscriptionClient` is the server-side facade; whitelisted methods delegate to it.

## Connector HTTP API

Base URL: `{mtd_connector_url}/api/v1` (trailing `/api/v1` on the configured URL is stripped).

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| GET | `/plans?product_tag=mtd` | None | Plan catalog |
| GET | `/plans/{plan_id}` | None | Plan detail |
| POST | `/tenants/subscribe` | None (challenge proves site) | Create tenant + Stripe checkout |
| GET | `/tenants/me/subscriptions/{plan_id}` | JWT `tenant.status` | Subscription status |
| POST | `/tenants/me/billing-portal` | JWT `tenant.billing` | Billing portal session |
| POST | `/tenants/me/public-keys/rotate` | JWT `tenant.keys.rotate` | Register new public key |

HTTP timeout: **60 seconds** for all connector requests.

## Error Handling

Errors are parsed by `MTDConnectorErrorParser` (`mtd_connector_error_parser.py`).

### Error structure

Connector errors return JSON:

```json
{
  "error": {
    "code": "subscription.plan_not_found",
    "message": "Plan not found",
    "correlation_id": "...",
    "retry_after_seconds": 60,
    "details": { }
  }
}
```

### User-facing behaviour

- Connection failures → title "Connection Error"
- Codes prefixed `subscription.`, `plans.`, `auth.`, `billing.`, etc. → mapped titles
- HMRC nested errors, validation fields, and OAuth details appended when present
- All errors logged via `frappe.log_error` with code and correlation ID

### Subscribe-specific errors

If subscribe fails after keys are persisted, the user can retry without regenerating keys. `tenant_id` remains unset until a successful subscribe response.

## Frontend

File: `mtd_general_settings.js`

| Concern | Implementation |
|---------|----------------|
| Connector URL | Menu item → dialog → save and reload |
| Subscribe dialog | Plan select, quantity, total cost, redirect to Stripe |
| Complete Payment (`PAYMENT_IN_PROGRESS`) | Custom button resumes existing Checkout via idempotent `subscribe` (no plan dialog) |
| Status dashboard | HTML field with pills, VRN lists, billing portal link, status notes |
| Status notes | Orange inline notes for `PAST_DUE`, `CANCELLED`, and `EXPIRED` |
| Refresh | Calls status with `reconcile_checkout=true` |
| Support note | Static HTML with support@imorphr.com |
| Billing help | Always-visible HTML FAQs (card charging, cancel, invoices) below the support note |
| Missing URL | Dashboard headline prompting user to set connector URL |

## Permissions

- **MTD General Settings**: System Manager only (read/write).
- **connector_challenge**: Guest allowed; protected by nonce + key ID match.

## Related Specs

| Spec | Relationship |
|------|--------------|
| `01_overview.md` | End-to-end flow; subscription is step 2 |
| `03_hmrc_connection.md` | Requires active subscription and complete connector config |
| `04_hmrc_vat_api_proxy.md` | All HMRC calls use JWT from subscription credentials |
| `06_obligation_sync.md` | Obligation sync settings live on same DocType but different section |

## Acceptance Criteria

- [ ] User can set MTD Connector URL and subscribe with plan + VRN quantity.
- [ ] Subscribe persists keys before connector call and commits DB before subscribe HTTP request.
- [ ] Challenge callback validates nonce, signs challenge, and consumes nonce on success.
- [ ] Successful subscribe returns Stripe `checkout_url` and persists `tenant_id`.
- [ ] Failed subscribe retains keys for retry without regenerating.
- [ ] Status dashboard reflects connector status, plan, expiry, and VRN entitlements.
- [ ] When status is `PAYMENT_IN_PROGRESS`, **Complete Payment** resumes the existing Stripe Checkout URL via idempotent subscribe.
- [ ] When status is `PAST_DUE`, an orange note prompts updating payment via Billing Portal; portal link is shown.
- [ ] When status is `CANCELLED` or `EXPIRED`, an orange note prompts Resubscribe; **Resubscribe** and Billing Portal are shown.
- [ ] Billing Portal link is shown for all statuses except `UNSUBSCRIBED` and `UNKNOWN`.
- [ ] Billing help FAQs (card charging, cancel, invoices) are always visible below the support note.
- [ ] Billing portal opens for eligible statuses; known billing errors show friendly messages.
- [ ] Key rotation updates local and connector keys when subscription is `ACTIVE`.
- [ ] Incomplete connector config blocks authenticated connector operations with a clear message.
