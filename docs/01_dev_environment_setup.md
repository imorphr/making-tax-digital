# Dev Environment Setup

Configuration guide for running the **making_tax_digital** app in a local development environment.

For behaviour and requirements, see [specs/index.md](../specs/index.md). This document covers practical setup only.

## Overview

This app does **not** call HMRC APIs directly. All HMRC traffic is routed through the **iMORPHr MTD Connector**, authenticated with RSA JWTs stored on **MTD General Settings**.

Typical dev onboarding order:

1. Install prerequisites and apps.
2. Configure networking (see scenarios below).
3. Set the MTD Connector URL and subscribe the site.
4. Configure companies (VRN, box filters).
5. Connect HMRC sandbox per company.

## Prerequisites

| Requirement | Detail |
|-------------|--------|
| Frappe | `>=15.0.0,<16.0.0` |
| ERPNext | Required — install blocked without it (`required_apps` in hooks) |
| Python | `>=3.10` |
| Site | Bench site with both `erpnext` and `making_tax_digital` installed |
| Role | **System Manager** — only role with access to MTD General Settings and Company MTD Setting |

Install the app:

```bash
bench --site <site_name> install-app making_tax_digital
```

Post-install bootstrap (`after_install` in `install.py`) runs automatically:

- Sets `mtd_connector_url` to `https://mtd.imorphr.com` if empty
- Initialises obligation sync defaults (`obligation_sync_lookback_years = 2`, `show_sync_warning_after_days = 1`)
- Generates the MFA header reference salt

## Networking Scenarios

How you configure URLs depends on where Frappe and mtd_connector run.

### Scenario 1: Frappe and MTD Connector both on the same dev machine

**Use this for local development.**

Both services run locally — for example Frappe at `http://<site>.localhost:8000` and mtd_connector on `localhost:<port>`.

| Service | Exposure |
|---------|----------|
| Frappe | Localhost only — **no ngrok required** |
| mtd_connector | Expose via **ngrok** |

**Why connector needs ngrok:** HMRC OAuth redirects to the connector after the user authorises on HMRC sandbox. A local connector listening on `localhost` is not reachable from HMRC unless it has a public HTTPS URL.

**Why Frappe does not need ngrok:** The only server-to-server call into Frappe is the subscribe **challenge callback**. When connector and Frappe share the same machine, the connector can reach `http://<site>.localhost:8000` directly. Stripe checkout return URLs and post-OAuth browser redirects also work on localhost because they are opened in your local browser.

**Steps:**

1. Start mtd_connector locally.
2. Expose it with ngrok (replace `<port>` with your connector port):

   ```bash
   ngrok http <port>
   ```

3. In Frappe, open **MTD General Settings** → menu **Set MTD Connector URL**.
4. Enter the ngrok HTTPS base URL (no `/api/v1` suffix — the app appends that automatically).

   Example: `https://abc123.ngrok-free.app`

5. Keep Frappe on its normal localhost URL. Do not change `host_name` unless you have a specific reason.

> **Free ngrok accounts:** The public URL changes each time you restart ngrok. Update **MTD Connector URL** in MTD General Settings whenever the ngrok URL changes.

### Scenario 2: Frappe on local machine, MTD Connector on another server

**This scenario is not yet addressed for development.**

Example: Frappe on `http://mysite.localhost:8000` and connector on a remote host such as `https://mtd.imorphr.com` or a colleague's server.

**The problem:** During site subscription, Frappe sends the site base URL to the connector as `client_base_url` and `iss`. These values come from `frappe.utils.get_url()` — which in local dev resolves to the **localhost URL** (e.g. `http://mysite.localhost:8000`), not a public address.

The remote connector must call back to Frappe to complete the subscribe challenge. It cannot reach `http://mysite.localhost:8000`.

Exposing Frappe through ngrok does not solve this by itself: unless `get_url()` returns that ngrok URL (for example via `host_name` in site config), tenant registration still uses the localhost URL. There is no supported workflow today to register a tenant with a public URL while continuing day-to-day development on localhost.

**Workaround for now:** Use Scenario 1 (both services on the same dev machine, connector exposed via ngrok), or develop against a fully deployed Frappe site that already has a public URL.

## MTD Connector URL

| Aspect | Detail |
|--------|--------|
| Field | `MTD General Settings.mtd_connector_url` |
| Default after install | `https://mtd.imorphr.com` |
| How to change | MTD General Settings → menu **Set MTD Connector URL** |
| Format | Base URL only — do not include `/api/v1` |

All connector API calls use `{mtd_connector_url}/api/v1`.

## Site Subscription

After the connector URL is set, subscribe the site on **MTD General Settings**:

1. Open **MTD General Settings** (System Manager).
2. Click **Subscribe** — select a plan and VRN quantity.
3. Complete payment on Stripe Checkout (hosted by the connector).
4. Return to MTD General Settings and refresh until subscription status is **ACTIVE**.

Complete site configuration requires all of the following to be non-empty:

- `mtd_connector_url`
- `mtd_connector_tenant_id`
- `mtd_connector_plan_id`
- `mtd_connector_key_id`
- `mtd_connector_private_key`
- `mtd_connector_public_key`

If any are missing, HMRC operations are blocked with a link back to MTD General Settings.

See [specs/02_mtd_connector_subscription.md](../specs/02_mtd_connector_subscription.md) for full subscription behaviour.

## Company Setup

Per company that will file VAT returns:

1. Set **VRN** on the ERPNext **Company** document (`Company.tax_id`).
2. Open **Company MTD Setting** for that company (autoname = company name).
3. Configure **box filter settings** (required before return preparation).
4. Ensure the VRN count across connected companies does not exceed the subscription quantity.

See [specs/05_company_box_filter_settings.md](../specs/05_company_box_filter_settings.md).

## HMRC Sandbox Connection

HMRC OAuth is handled by mtd_connector — not by Frappe Connected App. The app does not store HMRC tokens.

1. Complete site subscription (above).
2. Open **Company MTD Setting** for the company.
3. Click **Connect HMRC** and complete authorisation on HMRC sandbox.
4. After redirect back, form refresh should show status **Connected** with `hmrc_environment: sandbox`.
5. Use **Open MTD Test Console** for manual sandbox API testing.

You will need HMRC Developer Hub sandbox test user credentials. HMRC application registration and OAuth credentials are configured on the connector side.

See [specs/03_hmrc_connection.md](../specs/03_hmrc_connection.md).

## Verify End-to-End

Once connected:

1. **Sync obligations** — MTD VAT Return list or Company MTD Setting.
2. **Prepare return** — open an obligation record and run Prepare Return.
3. **Submit to HMRC** — from a prepared return, complete the declaration and submit.

See specs `06` through `08` for each step.

## Unit Tests

Run tests inside the Frappe dev Docker container:

```bash
# Enable tests (once per site)
docker exec -i <container> bash -lc 'cd /workspace/development/frappe-bench && bench --site <site_name> set-config allow_tests true'

# Run all app tests
docker exec -i <container> bash -lc 'cd /workspace/development/frappe-bench && bench --site <site_name> run-tests --app making_tax_digital'

# Run a specific module
docker exec -i <container> bash -lc 'cd /workspace/development/frappe-bench && bench --site <site_name> run-tests --app making_tax_digital --module <module_path>'
```

## Troubleshooting

| Symptom | Likely cause |
|---------|--------------|
| Subscribe fails during challenge | Remote connector cannot reach Frappe localhost URL — see Scenario 2 |
| Could not reach MTD Connector | Wrong `mtd_connector_url`; local connector not running or ngrok URL stale |
| Connect HMRC hidden or blocked | Site subscription incomplete, or VRN missing on Company |
| VRN blocked | More VRNs connected than subscription quantity allows |
| Challenge nonce expired | Subscribe took longer than 300 seconds, or Redis/cache unavailable |

## Related Documentation

| Document | Topic |
|----------|-------|
| [specs/02_mtd_connector_subscription.md](../specs/02_mtd_connector_subscription.md) | Subscription flow and connector credentials |
| [specs/03_hmrc_connection.md](../specs/03_hmrc_connection.md) | Per-company HMRC OAuth |
| [specs/11_installation_and_bootstrap.md](../specs/11_installation_and_bootstrap.md) | Post-install defaults and hooks |

> **Note:** The dev section in [README.md](../README.md) describes the legacy Frappe Connected App OAuth flow and is out of date. Use this document instead.
