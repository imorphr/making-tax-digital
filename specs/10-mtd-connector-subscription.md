# MTD Connector Subscription Spec

## Objective
Integrate this Frappe app with the external `mtd_connector` service subscription flow so a site can subscribe through Stripe Checkout while keeping connector-owned subscription state in the connector.

## Current Modules
- `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/mtd_general_settings.json`
- `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/mtd_general_settings.py`
- `making_tax_digital/making_tax_digital/doctype/mtd_general_settings/mtd_general_settings.js`
- `making_tax_digital/api/subscription/connector_subscription.py` (`ConnectorSubscriptionClient` and whitelisted subscription APIs)
- `making_tax_digital/imorphr_mtd_connector/mtd_connector.py` (internal connector HTTP/JWT client and subscription/HMRC implementations)
- `making_tax_digital/imorphr_mtd_connector/mtd_connector_error_parser.py` (`MTDConnectorErrorParser` for connector error envelope parsing and user-facing formatting)

## Planned Modules
- None for subscription v1; see **Current Modules** above.

## Functional Requirements
1. `MTD General Settings` is the Frappe-native configuration surface for connector subscription setup.
2. Persist only site-owned connector configuration in Frappe:
   - connector base URL
   - connector tenant ID
   - selected connector plan ID
   - supported VRN quantity
   - connector key ID
   - connector private key
   - connector public key
3. Add `mtd_connector_vrn_quantity` to `MTD General Settings`.
   - Field type: integer.
   - Default: `1`.
   - Minimum: non-negative in DocType metadata, with backend validation requiring at least `1` before subscribe.
   - Suggested label: `Supported VRN Quantity`.
4. Do not persist connector-owned subscription status fields in Frappe, including:
   - subscription ID
   - subscription status
   - checkout URL
   - checkout expiry
   - subscription expiry
   - grace period end
   - VAT Registration Numbers used
   - VRN registrations (`vrn_registrations`)
5. Display connector-owned subscription state by calling `GET /api/v1/tenants/me/subscriptions/{plan_id}` from the Frappe backend and rendering the returned data on `MTD General Settings`.
6. Fetch plans from `GET /api/v1/plans?product_tag=mtd`; do not hardcode Stripe price IDs.
7. Use `frappe.utils.get_url()` as the site identity.
   - `client_base_url` = `frappe.utils.get_url()`.
   - `iss` = `frappe.utils.get_url()`.
8. Use `frappe.utils.get_url("/app/mtd-general-settings")` for both Stripe `success_url` and `cancel_url`.
9. Generate the RSA key pair only once during initial subscription setup when no connector keys exist.
10. Persist the selected plan ID, supported VRN quantity, key ID, private key, and public key before calling `mtd_connector` subscribe.
11. Treat key-ready setup without a connector tenant ID as a valid pending state:
   - key ID, private key, public key, plan ID, and supported VRN quantity are present
   - connector tenant ID is missing
   - the user may click Subscribe / Continue again and Frappe must reuse the persisted keys
12. Treat only inconsistent local connector configuration as invalid, for example:
   - only some key fields are present
   - connector tenant ID exists without the required plan/key fields
   - plan ID is missing while keys exist
   - private/public key fields do not form a complete pair with key ID
13. Do not provide a reset action in v1.

## Backend API Requirements
1. Expose whitelisted subscription APIs from `making_tax_digital/api/subscription/connector_subscription.py` via `ConnectorSubscriptionClient`, mirroring the `HMRCVATClient` pattern in `api/mtd/vat.py`.
2. Keep connector HTTP, JWT signing, nonce handling, and subscribe orchestration in non-whitelisted functions on `imorphr_mtd_connector/mtd_connector.py`.
3. Provide an authenticated whitelisted method to fetch connector plans for the settings form.
4. Provide an authenticated whitelisted method to subscribe or complete payment.
   - Generate and persist key ID, private key, public key, selected plan ID, and supported VRN quantity before calling the connector when no local keys exist.
   - Reuse persisted key ID, private key, public key, plan ID, and supported VRN quantity on retry when connector tenant ID is not yet present.
   - Generate a one-time challenge callback nonce before calling the connector.
   - Store only nonce metadata in Frappe cache with a short TTL, recommended `5` minutes; do not cache private or public key material.
   - Bind nonce metadata to the current key ID so the public callback can confirm the nonce belongs to the current subscribe attempt.
   - Send the nonce to `POST /api/v1/tenants/subscribe` as `challenge_callback_nonce`.
   - Send the Frappe challenge callback method path as `challenge_callback_path`.
   - On successful subscribe response, persist only connector tenant ID.
   - If subscribe fails after local setup is saved, keep the persisted setup so a later subscribe retry uses the same key ID and public key.
   - Return the connector `checkout_url` to the browser so the form script can immediately redirect to Stripe Checkout.
5. Provide an authenticated whitelisted method to fetch subscription status.
   - Require complete local connector configuration.
   - Sign a fresh RS256 JWT with scope `tenant.status`.
   - Include `tenant_id`, `plan_id`, `iss`, `iat`, `exp`, and a unique `jti`.
   - Call `GET /api/v1/tenants/me/subscriptions/{plan_id}` and return the connector response.
6. Provide an authenticated whitelisted method to rotate connector keys.
   - Show/use this only when live subscription status is `ACTIVE`.
   - Generate a new key pair and key ID.
   - Sign the request with the current private key and scope `tenant.keys.rotate`.
   - Call `POST /api/v1/tenants/me/public-keys/rotate`.
   - Update local key ID, private key, and public key only after the connector accepts the new public key.
7. Provide an authenticated whitelisted method `get_billing_portal_url` to open the Stripe Customer Portal.
   - Require `write` permission on `MTD General Settings`.
   - Require complete local connector configuration.
   - Sign a fresh RS256 JWT with scope `tenant.billing`.
   - Include `tenant_id`, `plan_id`, `iss`, `iat`, `exp`, and a unique `jti`.
   - Call `POST /api/v1/tenants/me/billing-portal` with body `{ "return_url": frappe.utils.get_url("/app/mtd-general-settings") }`.
   - Return `{ "portal_url": "..." }` to the browser; do not cache `portal_url`.
   - Connector reference: [03_09_api_tenants_me_billing_portal.md](/home/vishal/projects/imorphr/elixir/mtd_connector/specs/03_09_api_tenants_me_billing_portal.md).
8. Provide a public whitelisted method for the connector challenge callback.
   - This method is public because it is called by `mtd_connector`, not by a logged-in Frappe user.
   - It must use the one-time nonce as custom authentication.

## Challenge Callback Requirements
1. The Frappe subscribe request must send this callback path to `mtd_connector`:
   - `/api/method/making_tax_digital.api.subscription.connector_subscription.connector_challenge`
2. `mtd_connector` calls the Frappe public method during subscribe with:
   - `subscription_session_id`
   - `challenge`
   - optional `challenge_enc`
   - `challenge_callback_nonce`
3. The Frappe callback must reject the request unless:
   - `challenge_callback_nonce` is present.
   - The nonce exists in Frappe cache for the active subscribe attempt.
   - The nonce has not already been consumed.
   - The nonce metadata matches the current local connector key ID.
   - local connector key ID and private key are available.
4. The callback must consume the nonce before or atomically with signing to prevent replay.
5. The callback must sign only the connector-defined message:
   - `{subscription_session_id}.{challenge}`
6. The callback response must include:
   - `subscription_session_id`
   - `kid`
   - `challenge`
   - `signature`
7. The callback must never sign arbitrary caller-provided fields or expose the private key.
8. No shared HMAC secret is required in v1.

### Subscribe Sequence
```mermaid
sequenceDiagram
    participant User
    participant SettingsUI as MTD General Settings
    participant Frappe as Frappe Backend
    participant Connector as mtd_connector
    participant Stripe

    User->>SettingsUI: Click Subscribe
    SettingsUI->>Frappe: subscribe(plan_id, quantity)
    Frappe->>Frappe: Validate local connector config
    Frappe->>Frappe: Generate keys if missing
    Frappe->>Frappe: Persist plan, quantity, kid, private key, public key before connector call
    Frappe->>Frappe: Generate and cache one-time nonce metadata bound to kid
    Frappe->>Connector: POST /api/v1/tenants/subscribe
    Note over Frappe,Connector: Includes client_base_url, iss, plan_id, quantity, public_key_pem, kid, callback path, nonce
    Connector->>Frappe: POST /api/method/...connector_challenge
    Note over Connector,Frappe: Includes subscription_session_id, challenge, nonce
    Frappe->>Frappe: Validate and consume nonce
    Frappe->>Frappe: Sign subscription_session_id.challenge
    Frappe-->>Connector: kid, challenge, signature
    Connector->>Connector: Verify challenge signature
    Connector->>Stripe: Create or reuse Checkout session
    Connector-->>Frappe: tenant_id, status, checkout_url, checkout_expires_at
    Frappe->>Frappe: Persist tenant_id only
    Frappe-->>SettingsUI: checkout_url
    SettingsUI->>Stripe: Redirect browser to Checkout
    Stripe-->>SettingsUI: Redirect to MTD General Settings success/cancel URL
```

## Form UI Requirements
1. On `MTD General Settings` refresh, if connector tenant ID, plan ID, key ID, private key, and public key are present, fetch live subscription status.
2. Show connector-owned status data from the live status response without persisting it.
3. Show plan choices only when:
   - the site is not subscribed/configured, or
   - local setup is key-ready but tenant ID is missing, or
   - live subscription status is `EXPIRED`.
4. Show the Subscribe action only when:
   - the site is not configured, or
   - local setup is key-ready but tenant ID is missing, or
   - live subscription status is `PAYMENT_PENDING`, or
   - live subscription status is `EXPIRED`.
5. When Subscribe succeeds and returns `checkout_url`, immediately redirect the browser to Stripe Checkout.
6. Provide a Check Subscription Status action whenever complete local connector configuration exists.
7. Show Rotate Keys only when live subscription status is `ACTIVE`.
8. Display connector error codes and messages to the user via `MTDConnectorErrorParser` (meaningful modal title plus multi-line body when structured `details` are present).
9. When live subscription status is `ACTIVE`, render VRN entitlement from the status response `vrn_registrations` list (connector-owned; not persisted in Frappe):
   - Show **VAT Registration Numbers Used** as `{vrn_used} of {quantity}` with a red indicator when `vrn_used >= quantity`, otherwise green.
   - Split `vrn_registrations` by the connector `entitled` flag (`entitled = index < quantity`).
   - Show **Entitled VRNs** as green `indicator-pill` elements (one pill per entitled VRN).
   - Show **Over-limit VRNs** as red `indicator-pill` elements only when at least one registration has `entitled = false`.
   - When `vrn_used > quantity`, show a help note explaining that over-limit VRNs cannot be used for HMRC until the subscription quantity is increased or unused VRNs are disconnected via support.
   - Do **not** show entitled or over-limit VRN pills when status is not `ACTIVE`, even though the connector returns `vrn_registrations` for all stored statuses.
   - When `vrn_registrations` is absent (older connector), show only **VAT Registration Numbers Used** without VRN pill lists.
10. Show a **Billing portal** text link in the subscription status HTML block when live subscription status is `ACTIVE`, `UNDER_GRACE_PERIOD`, or `EXPIRED`.
    - Place the link beside the refresh subscription status control on the **Subscription Status** row.
    - Do not show the link for `PAYMENT_PENDING`, `PAYMENT_IN_PROGRESS`, `UNSUBSCRIBED`, or `UNKNOWN`.
    - Keep **Subscribe** / **Resubscribe** / **Complete Payment** as separate custom form buttons; do not duplicate those actions in the status HTML block.
    - On click, freeze the page with copy **Opening billing portal…**, call `get_billing_portal_url`, then redirect the browser with `window.location` to the returned `portal_url`.
    - On `422 billing.no_stripe_customer`, show a friendly `msgprint` explaining billing is not available yet and the user should complete payment or refresh status.
    - On `403 subscription.suspended`, show a `msgprint` that must mention `support@imorphr.com`.
    - Do not add extra grace-period copy for `UNDER_GRACE_PERIOD` in v1.

## Subscription Status Refresh Flow
1. Browser JavaScript must not call `mtd_connector` directly for subscription status.
2. On `MTD General Settings` form refresh, the client script must first determine whether local connector configuration is complete:
   - connector tenant ID
   - selected plan ID
   - connector key ID
   - connector private key
   - connector public key
3. If configuration is complete, the client script calls the authenticated Frappe backend status method.
4. If key-ready setup exists without connector tenant ID, the client script must not call status because no JWT can include a connector tenant ID yet.
5. In key-ready pending state, the client script must show setup-pending copy and allow Subscribe / Continue to retry using persisted keys.
6. The Frappe backend loads `MTD General Settings`, signs a fresh RS256 JWT with the stored private key, and calls `GET /api/v1/tenants/me/subscriptions/{plan_id}`.
7. The Frappe backend returns the connector response to the form script without returning the private key, public key, or raw JWT.
8. The form script renders the live connector status in a dashboard or HTML section on the settings page.
9. The rendered live status controls UI actions:
   - `PAYMENT_PENDING` shows Subscribe / Complete Payment.
   - `PAYMENT_IN_PROGRESS` hides Subscribe and indicates payment is still in progress.
   - `ACTIVE` shows Rotate Keys.
   - `UNDER_GRACE_PERIOD` shows status but does not show Subscribe.
   - `EXPIRED` shows plan choices and Subscribe / Resubscribe.
10. The form must also provide a manual Refresh Subscription Status action whenever local connector configuration is complete.
11. Manual refresh and automatic refresh must call the same backend status method.
12. Status refresh must not write connector-owned status fields to `MTD General Settings`.

### Subscription Status Refresh Sequence
```mermaid
sequenceDiagram
    participant User
    participant SettingsUI as MTD General Settings
    participant Frappe as Frappe Backend
    participant Connector as mtd_connector

    User->>SettingsUI: Open or refresh settings form
    SettingsUI->>SettingsUI: Check tenant_id, plan_id, key_id, private_key, public_key
    alt Complete local config
        SettingsUI->>Frappe: get_subscription_status()
        Frappe->>Frappe: Load MTD General Settings
        Frappe->>Frappe: Sign fresh JWT with tenant.status scope
        Frappe->>Connector: GET /api/v1/tenants/me/subscriptions/{plan_id}
        Connector-->>Frappe: Live subscription status
        Frappe-->>SettingsUI: Status response only
        SettingsUI->>SettingsUI: Render status and update actions
    else Key-ready pending setup
        SettingsUI->>SettingsUI: Show setup pending and Subscribe / Continue action
    else Missing or partial config
        SettingsUI->>SettingsUI: Show setup or invalid-config state
    end

    User->>SettingsUI: Click Refresh Subscription Status
    SettingsUI->>Frappe: get_subscription_status()
    Frappe->>Connector: GET /api/v1/tenants/me/subscriptions/{plan_id}
    Connector-->>Frappe: Live subscription status
    Frappe-->>SettingsUI: Status response only
    SettingsUI->>SettingsUI: Re-render status and actions
```

### Key Rotation Sequence
```mermaid
sequenceDiagram
    participant User
    participant SettingsUI as MTD General Settings
    participant Frappe as Frappe Backend
    participant Connector as mtd_connector

    SettingsUI->>Frappe: get_subscription_status()
    Frappe->>Connector: GET /api/v1/tenants/me/subscriptions/{plan_id}
    Connector-->>Frappe: status ACTIVE
    Frappe-->>SettingsUI: status ACTIVE
    SettingsUI->>SettingsUI: Show Rotate Keys action

    User->>SettingsUI: Click Rotate Keys
    SettingsUI->>Frappe: rotate_connector_keys()
    Frappe->>Frappe: Generate new key pair and new kid
    Frappe->>Frappe: Sign JWT with current private key and tenant.keys.rotate scope
    Frappe->>Connector: POST /api/v1/tenants/me/public-keys/rotate
    Note over Frappe,Connector: Body includes new public_key_pem, new kid, algorithm RS256
    Connector->>Connector: Verify JWT with current active key
    Connector->>Connector: Activate new key and retire old key
    Connector-->>Frappe: new kid, previous_kid, grace_period_ends_at
    Frappe->>Frappe: Persist new private key, public key, and kid
    Frappe-->>SettingsUI: Rotation result
    SettingsUI->>Frappe: get_subscription_status()
    Frappe->>Connector: GET /api/v1/tenants/me/subscriptions/{plan_id}
    Connector-->>Frappe: Live subscription status
    Frappe-->>SettingsUI: Status response only
```

### Billing Portal Sequence
```mermaid
sequenceDiagram
    participant User
    participant SettingsUI as MTD General Settings
    participant Frappe as Frappe Backend
    participant Connector as mtd_connector
    participant Stripe as Stripe_Portal

    Note over SettingsUI: Status is ACTIVE, UNDER_GRACE_PERIOD, or EXPIRED
    SettingsUI->>SettingsUI: Show Billing portal link beside refresh control

    User->>SettingsUI: Click Billing portal
    SettingsUI->>SettingsUI: Freeze page (Opening billing portal…)
    SettingsUI->>Frappe: get_billing_portal_url()
    Frappe->>Frappe: Sign fresh JWT with tenant.billing scope
    Frappe->>Connector: POST /api/v1/tenants/me/billing-portal
    Note over Frappe,Connector: Body includes return_url for /app/mtd-general-settings
    Connector->>Stripe: BillingPortal.Session.create
    Stripe-->>Connector: portal_url
    Connector-->>Frappe: portal_url, expires_at
    Frappe-->>SettingsUI: portal_url only
    SettingsUI->>SettingsUI: Unfreeze page
    SettingsUI->>Stripe: window.location redirect
    User->>Stripe: Invoices, payment methods, cancel subscription
    Stripe-->>SettingsUI: Redirect to return_url
```

## Security Considerations
1. Browser code must never receive the connector private key or raw JWTs.
2. All connector API calls that need JWT authentication must happen on the Frappe backend.
3. The public challenge callback is safe only when guarded by a high-entropy, short-lived, single-use nonce.
4. Nonce values must not be stored permanently.
5. Private key values must not be logged.
6. Raw connector errors may be displayed, but secrets, JWTs, private keys, and authorization headers must still be redacted from logs.

## Edge Cases
- Connector URL is missing.
- Plan catalog is empty.
- User selects no plan.
- Supported VRN quantity is missing or less than `1`.
- Local connector configuration is partial or inconsistent.
- Local setup has keys, plan ID, and quantity but no connector tenant ID because an earlier subscribe attempt failed.
- Subscribe succeeds but no `checkout_url` is returned.
- Stripe redirects back before webhook or checkout TTL reconciliation activates the subscription.
- Subscription status remains `PAYMENT_IN_PROGRESS`.
- Status endpoint returns `PAYMENT_PENDING`, allowing the user to complete payment.
- Status endpoint returns `EXPIRED`, allowing resubscribe.
- Status response includes `vrn_registrations` with `entitled` derived from registration order and `quantity`; UI shows VRN pills only when status is `ACTIVE`.
- `vrn_used > quantity` with over-limit registrations; UI shows red over-limit pills and an explanatory help note.
- Key rotation succeeds in connector but local save fails; surface a clear error because future JWT calls depend on local key state.
- Billing portal link is shown for an allowed status but connector returns `422 billing.no_stripe_customer` because payment has not completed yet.
- Connector returns `403 subscription.suspended`; user must be directed to `support@imorphr.com`.
- Connector returns `403 subscription.status_forbidden` for `PAYMENT_PENDING` or `PAYMENT_IN_PROGRESS` if the link is clicked before status refresh updates the UI.
- Stripe portal session expires before redirect; create a new session on each click (do not cache `portal_url`).

## Testing Requirements
1. Add Python unit tests for pure helper logic such as connector URL construction, JWT generation, nonce cache keys, and partial-config validation.
2. Add DocType/API tests for:
   - plan fetch success and connector error surfacing
   - subscribe success path
   - subscribe failure after pre-persisting setup, followed by retry using the same key ID and public key
   - subscribe validation failures
   - public challenge callback success with valid nonce
   - public challenge callback rejection for missing, invalid, or reused nonce
   - status fetch with complete config
   - key rotation success and connector error surfacing
   - billing portal URL fetch success and connector error surfacing (`billing.no_stripe_customer`, `subscription.suspended`)
3. Mock external connector HTTP calls in unit tests.
4. Do not add JavaScript unit tests.

## Acceptance Criteria
1. A user with access to `MTD General Settings` can select a connector plan and subscribe through Stripe Checkout.
2. The site persists only connector configuration required for future authenticated connector calls.
3. Subscription status is shown from live connector state, not from duplicated Frappe fields.
4. The public challenge callback cannot be used to sign arbitrary messages without an active one-time nonce.
5. Key rotation is available only for an `ACTIVE` subscription and switches local signing to the new key after connector success.
6. Connector raw error codes/messages are visible to the user when operations fail.
7. When subscription status is `ACTIVE`, entitled and over-limit VRNs from `vrn_registrations` are shown as colored pills without persisting connector-owned state in Frappe.
8. A user with `write` access to `MTD General Settings` can open the Stripe Customer Portal from a **Billing portal** link when subscription status is `ACTIVE`, `UNDER_GRACE_PERIOD`, or `EXPIRED`, and return to `MTD General Settings` after leaving Stripe.
