# Task 06 — Stripe billing portal

Add a **Billing portal** link on `MTD General Settings` that opens the Stripe Customer Portal via `mtd_connector` `POST /api/v1/tenants/me/billing-portal`, per [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md) and mtd_connector [03_09_api_tenants_me_billing_portal.md](/home/vishal/projects/imorphr/elixir/mtd_connector/specs/03_09_api_tenants_me_billing_portal.md).

## Task Status

- [ ] **Task 06 complete** (check when all acceptance criteria below are complete; then check task **06** in [index.md](./index.md))

## Related Specs

| Spec | Role |
|------|------|
| [10-mtd-connector-subscription.md](../10-mtd-connector-subscription.md) | Source of truth for billing portal UI and backend requirements |
| [08-test-policy.md](../08-test-policy.md) | Python unit test requirements |
| mtd_connector [03_09_api_tenants_me_billing_portal.md](/home/vishal/projects/imorphr/elixir/mtd_connector/specs/03_09_api_tenants_me_billing_portal.md) | Connector API contract |

## Depends On

- `mtd_connector` billing portal API (`POST /api/v1/tenants/me/billing-portal`, JWT scope `tenant.billing`).
- Existing subscription setup on `MTD General Settings` (connector URL, tenant ID, plan ID, key ID, private key, public key).
- Live subscription status refresh (`get_subscription_status`).

## Goal

Allow a user with `write` access to `MTD General Settings` to:

1. See a **Billing portal** text link in the subscription status HTML when status is `ACTIVE`, `UNDER_GRACE_PERIOD`, or `EXPIRED`.
2. Open the Stripe Customer Portal to view invoices, update payment methods, or cancel subscription.
3. Return to `MTD General Settings` after leaving Stripe.

## Out Of Scope

| Item | Reason |
|------|--------|
| Connector-hosted invoice list in Frappe | Stripe hosts billing UI in v1 |
| Caching `portal_url` | Portal sessions are short-lived; create per click |
| Browser-direct connector API calls | JWT must stay server-side |
| Mid-cycle quantity changes via portal | Connector v1 out of scope |
| Extra grace-period messaging | Link only for `UNDER_GRACE_PERIOD` in v1 |
| JavaScript unit tests | Project test policy requires only Python tests |

## Scope

- **In scope:** `imorphr_mtd_connector/mtd_connector.py`, `api/subscription/connector_subscription.py`, `mtd_general_settings.js`, Python unit tests.
- **Out of scope:** DocType field changes, persisting connector-owned billing state in Frappe.

## Module Layout

| Module/File | Responsibility |
|-------------|----------------|
| `imorphr_mtd_connector/mtd_connector.py` | `billing_portal()` URL helper, `fetch_billing_portal_url()`, JWT scope `tenant.billing` |
| `connector_subscription.py` | `ConnectorSubscriptionClient.get_billing_portal_url()`, whitelisted `get_billing_portal_url` |
| `mtd_general_settings.js` | Render **Billing portal** link beside refresh control; freeze, call backend, redirect |
| `test_connector_subscription.py` | API/client tests for billing portal success and error surfacing |
| `imorphr_mtd_connector/test_mtd_connector.py` | Unit tests for billing portal HTTP helper and JWT scope |

## Implementation Steps

### 1. Connector helper (`imorphr_mtd_connector/mtd_connector.py`)

- [x] Add `MTDConnectorURLs.billing_portal()` → `POST /api/v1/tenants/me/billing-portal`.
- [x] Add `fetch_billing_portal_url(settings)`:
  - Validate complete connector config.
  - Build JWT with scope `tenant.billing`.
  - POST `{ "return_url": frappe.utils.get_url("/app/mtd-general-settings") }`.
  - Return connector response (`portal_url`, `expires_at`).
- [x] Require `write` permission on `MTD General Settings` (via `ConnectorSubscriptionClient`).

### 2. Whitelisted API (`api/subscription/connector_subscription.py`)

- [x] Add `ConnectorSubscriptionClient.get_billing_portal_url()`.
- [x] Add whitelisted `get_billing_portal_url()` returning `{ "portal_url": "..." }` to the browser.

### 3. Form UI (`mtd_general_settings.js`)

- [x] In `render_subscription_status()`, when status is `ACTIVE`, `UNDER_GRACE_PERIOD`, or `EXPIRED`, render a **Billing portal** text link beside the refresh control on the **Subscription Status** row.
- [x] On click:
  - `frappe.dom.freeze(__("Opening billing portal…"))`
  - Call `get_billing_portal_url`
  - On success: `window.location.href = portal_url`
  - Always `frappe.dom.unfreeze()` on completion or error
- [x] On `422 billing.no_stripe_customer`: friendly `msgprint` — billing not available yet; complete payment or refresh status.
- [x] On `403 subscription.suspended`: `msgprint` must mention `support@imorphr.com`.
- [x] Other connector errors: use existing error surfacing (`MTDConnectorErrorParser` / default `frappe.call` error handling).
- [x] Do not show link for `PAYMENT_PENDING`, `PAYMENT_IN_PROGRESS`, `UNSUBSCRIBED`, or `UNKNOWN`.
- [x] Keep **Subscribe** / **Resubscribe** as existing custom buttons (unchanged placement).

### 4. Python unit tests

- [x] Test `fetch_billing_portal_url` success: correct URL, JWT scope `tenant.billing`, `return_url` body, returns `portal_url`.
- [x] Test permission denied without `write` on `MTD General Settings`.
- [x] Test connector error surfacing for `billing.no_stripe_customer`.
- [x] Test connector error surfacing for `subscription.suspended`.
- [x] Test `get_billing_portal_url` whitelisted method delegates to client and returns `portal_url` only.

## Acceptance Criteria

- [x] **Billing portal** link appears beside the refresh control when status is `ACTIVE`, `UNDER_GRACE_PERIOD`, or `EXPIRED`.
- [x] Link is hidden for `PAYMENT_PENDING`, `PAYMENT_IN_PROGRESS`, and unsubscribed states.
- [x] Click freezes the page with **Opening billing portal…**, then redirects to Stripe via `window.location`.
- [x] Backend uses JWT scope `tenant.billing` and does not expose private key or raw JWT to the browser.
- [x] `return_url` is `frappe.utils.get_url("/app/mtd-general-settings")`.
- [x] `422 billing.no_stripe_customer` shows a friendly message without crashing the form.
- [x] `403 subscription.suspended` message mentions `support@imorphr.com`.
- [x] **Resubscribe** remains available as a custom button when status is `EXPIRED`.
- [x] Connector-owned billing state is not persisted in Frappe.

## Verification

- [x] Run targeted Python tests for `connector_subscription` and `mtd_connector` billing portal helpers.
- [x] Run full app Python tests: `bench --site <site> run-tests --app making_tax_digital`.
- [ ] Manually verify billing portal opens on a dev site with `ACTIVE` subscription.
- [ ] Manually verify return redirect lands on `/app/mtd-general-settings`.
- [ ] Manually verify `EXPIRED` shows both **Resubscribe** and **Billing portal**.
- [ ] Manually verify error messages for suspended tenant and missing Stripe customer (if reproducible).
