# HMRC Connection

## Purpose

After the site is subscribed to the MTD Connector, each company that will file VAT returns must be **connected to HMRC**. This area covers:

- Resolving a company VAT Registration Number (VRN) from ERPNext
- Probing live HMRC connection status via the connector
- Starting HMRC OAuth (connect and reconnect flows)
- Displaying connection status and actions on **Company MTD Setting**
- Gating downstream operations (such as obligation sync) on connection readiness
- Providing a sandbox **MTD Test Console** for manual API testing

HMRC access and refresh tokens are owned by the MTD Connector. This app never stores HMRC OAuth tokens.

## Scope

| In scope | Out of scope |
|----------|--------------|
| VRN resolution from `Company.tax_id` | Site subscription and RSA keys (`02_mtd_connector_subscription.md`) |
| Connection status probe and UI | VAT proxy routes beyond status/OAuth (`04_hmrc_vat_api_proxy.md`) |
| OAuth start (connect / reconnect) | Company box filter configuration (`05_company_box_filter_settings.md`) |
| Obligation-sync connection gating (summary) | Full obligation sync flow (`06_obligation_sync.md`) |
| Sandbox MTD Test Console entry point and behaviour | Fraud prevention header construction (`09_fraud_prevention_headers.md`) |
| Whitelisted `get_hmrc_connection_status` and `start_hmrc_oauth` | Self-service HMRC disconnection |

## Prerequisites

1. **MTD Connector subscription complete** — tenant ID, plan, and RSA keys persisted on MTD General Settings (see `02_mtd_connector_subscription.md`).
2. **Company MTD Setting** record exists for the company (autoname = company name; one record per company).
3. **VRN set** on the ERPNext **Company** document (`Company.tax_id`).
4. User has **System Manager** role (only role with access to Company MTD Setting).

## VRN Model

| Concept | Source | Notes |
|---------|--------|-------|
| VRN | `Company.tax_id` | Stripped of leading/trailing whitespace |
| Connector identity | VRN | Connector API paths use VRN, not Frappe company name |
| Entitlement | Subscription `quantity` | Each HMRC-connected VRN consumes one slot on the site subscription |

When a company registers more VRNs than the subscription supports, the connector marks excess VRNs as **blocked** (`status: "blocked"`). Entitled vs over-limit VRNs are also visible on the MTD General Settings subscription dashboard.

## Data Model

Connection status is **not persisted** on Company MTD Setting. The `hmrc_connection_status` field is an HTML field rendered live on each form refresh.

| Field | Type | Purpose |
|-------|------|---------|
| `company` | Link → Company | Unique key; autoname field |
| `hmrc_connection_status` | HTML | Live connection status pill, help notes, and action context |
| `vat_scheme` | Select | VAT scheme (required; unrelated to OAuth but on same form) |
| `box_settings_json` / `box_settings_html` | JSON / Text Editor | Box filters (see `05_company_box_filter_settings.md`) |

## Architecture

### Connection status probe

Probed on every **Company MTD Setting** form refresh (saved documents only).

```mermaid
sequenceDiagram
    participant Form as CompanyMTDSettingJS
    participant API as get_hmrc_connection_status
    participant Client as HMRCVATClient
    participant Conn as mtd_connector
    participant MTDC as MTDConnector

    Form->>API: company
    API->>Client: get_connection_status
    alt missing VRN or incomplete site config
        Client-->>Form: status unknown + warning_message
    else config OK
        Client->>Conn: fetch_hmrc_connection_status
        Conn->>MTDC: GET connection-status JWT oauth.read
        MTDC-->>Form: status + hmrc_environment
    end
```

### OAuth connect / reconnect

```mermaid
sequenceDiagram
    participant User
    participant Form as CompanyMTDSettingJS
    participant API as start_hmrc_oauth
    participant Conn as mtd_connector
    participant MTDC as MTDConnector
    participant HMRC as HMRC

    User->>Form: Connect or Reconnect HMRC
    Form->>API: company
    API->>Conn: start_hmrc_oauth_for_company
    Conn->>MTDC: POST oauth/start JWT oauth.manage
    Note over Conn,MTDC: Body includes redirect_url to Company MTD Setting
    MTDC-->>Form: authorization_url
    Form->>HMRC: Redirect user
    User->>HMRC: Authorise
    HMRC->>MTDC: OAuth callback
    MTDC->>MTDC: Complete token exchange
    MTDC->>Form: Redirect to redirect_url
    Form->>Form: Refresh connection status
```

After HMRC authorisation, HMRC redirects the user to the **MTD Connector** OAuth callback URL. The connector completes the token exchange, stores HMRC tokens, then redirects the browser to `redirect_url` (the Company MTD Setting form for that company, supplied in the OAuth start request). Form refresh re-probes connection status.

## Connection Status

### Probe layers

`HMRCVATClient.get_connection_status` applies local checks before calling the connector:

| Condition | Connector called? | Response |
|-----------|-------------------|----------|
| Missing VRN (`Company.tax_id` empty) | No | `{ vrn: null, status: "unknown", warning_message: ... }` |
| Incomplete site connector config | No | `{ vrn, status: "unknown", warning_message: ... }` |
| Config OK | Yes | Connector response passthrough |

If the connector HTTP call fails, the whitelisted API **raises** an error. The frontend catches this and degrades to `{ status: "unknown", warning_message: <server messages> }`.

### Connector `status` values

| `status` | Meaning |
|----------|---------|
| `not_connected` | VRN is entitled but no valid HMRC OAuth token exists |
| `connected` | VRN is entitled and HMRC OAuth token is valid |
| `blocked` | VRN is registered but exceeds subscription `quantity` (not entitled) |

Successful connector responses also include `hmrc_environment` (`sandbox` or `production`).

### UI mapping

| `status` | Pill label | Colour | Connect HMRC | Reconnect HMRC | Open MTD Test Console |
|----------|------------|--------|--------------|----------------|----------------------|
| `connected` | Connected | Green | — | Yes | Yes, if `hmrc_environment === "sandbox"` |
| `not_connected` | Not Connected | Red | Yes* | — | No |
| `blocked` | Blocked | Red | No | No | No |
| `unknown` | Unable to check | Gray | No | No | No |
| *(loading)* | Checking... | Blue | — | — | — |

\* **Connect HMRC** is shown only when `status === "not_connected"` **and** `warning_message` is absent. Local degrades (missing VRN, incomplete config) set `unknown` with a `warning_message`, so Connect is hidden.

### Help notes

| Condition | Help text |
|-----------|-----------|
| `warning_message` present | Rendered as red help-box (HTML allowed; includes links to Company or MTD General Settings) |
| `connected` | Email support@imorphr.com to request disconnection; unregistration frees one VRN slot on the subscription |
| `blocked` | Increase plan on MTD General Settings or contact support@imorphr.com |

## OAuth Start Flow

### Trigger

- **Connect HMRC** — when `status` is `not_connected` (no warning).
- **Reconnect HMRC** — when `status` is `connected` (re-authorise with HMRC).

### Server flow (`start_hmrc_oauth_for_company`)

1. Resolve VRN from `Company.tax_id`; throw if missing (unlike status probe, OAuth does not degrade gracefully).
2. Validate complete site connector config.
3. Build JWT with scope `oauth.manage`.
4. `POST` to connector:

| Field | Value |
|-------|-------|
| `redirect_url` | Company MTD Setting form URL (`/app/company-mtd-setting/{company}`) |
| `scope` | `read:vat write:vat` (constant `HMRC_OAUTH_SCOPES`) |

5. Require `authorization_url` in response; return to client.

### Client flow

`company_mtd_setting.js` calls `start_hmrc_oauth`, then sets `window.location.href` to the returned `authorization_url`.

### Post-authorisation redirect chain

1. User authorises on HMRC.
2. HMRC redirects to the **MTD Connector** OAuth callback (connector-owned URL).
3. Connector exchanges the authorisation code for tokens and persists them.
4. Connector redirects the browser to `redirect_url` (Company MTD Setting form on the Frappe site).

### OAuth vs fraud prevention headers

Connection status and OAuth start use **JWT only** (`Authorization: Bearer`). They do **not** attach HMRC fraud-prevention `Gov-*` headers. VAT read/submit routes attach fraud headers (see `04_hmrc_vat_api_proxy.md`).

## Whitelisted APIs

Module: `making_tax_digital.api.mtd.vat`

| Method | Permission | Description |
|--------|------------|-------------|
| `get_hmrc_connection_status(company)` | Company MTD Setting read | Live connection probe; local degrade or connector passthrough |
| `start_hmrc_oauth(company)` | Company MTD Setting write | Start HMRC OAuth; returns `authorization_url` |

`HMRCVATClient` is instantiated with a company name for OAuth (validates VRN on construction). `get_connection_status` is a class method that does not require client instantiation.

## Connector HTTP API

| Method | Path | JWT scope | Request body |
|--------|------|-----------|--------------|
| GET | `/api/v1/hmrc/vat/{vrn}/connection-status` | `oauth.read` | — |
| POST | `/api/v1/hmrc/vat/{vrn}/oauth/start` | `oauth.manage` | `{ redirect_url, scope }` |

VRN in the path is URL-encoded. JWT includes `iss` (site URL), `tenant_id`, `plan_id`, `kid`, and 300-second TTL (same crypto as subscription; see `02_mtd_connector_subscription.md`).

### Example successful connection-status response

```json
{
  "vrn": "123456789",
  "status": "connected",
  "hmrc_environment": "sandbox"
}
```

### Example OAuth start response

```json
{
  "authorization_url": "https://test-api.service.hmrc.gov.uk/oauth/authorize?...",
  "oauth_session_id": "oauth_01JABC",
  "expires_at": "2026-06-15T12:15:00Z"
}
```

## Downstream Gating

`assert_hmrc_connection_ready_for_obligation_sync(company)` in `obligation_sync.py` is called before fetching obligations for a company:

| Probe result | Behaviour |
|--------------|-----------|
| `warning_message` present | Throw warning (missing VRN or incomplete site config) |
| `status === "connected"` | Proceed |
| `status === "not_connected"` | Throw with link to Company MTD Setting |
| `status === "blocked"` | Throw with link to MTD General Settings (over subscription quantity) |
| Otherwise (`unknown`) | Throw generic "try again later" message |

Full obligation sync behaviour is specified in `06_obligation_sync.md`.

## Sandbox MTD Test Console

### Purpose

Manual testing of HMRC VAT APIs in the **sandbox** environment. Not used in production filing workflows.

### Entry point

**Company MTD Setting** → **Open MTD Test Console** button → navigates to:

```
/mtd_test_api?company={url_encoded_company_name}
```

### Visibility rules

| Condition | Test console shown? |
|-----------|---------------------|
| `status === "connected"` and `hmrc_environment === "sandbox"` | Yes |
| `hmrc_environment === "production"` | No |
| `status` is not `connected` | No |
| `status === "unknown"` (probe failure) | No |
| Frappe `developer_mode` | Not a factor |

### Page behaviour (`www/mtd_test_api.html`)

- Requires `company` query parameter; alerts and stops if missing.
- Displays company name in sidebar.
- Uses `fetch` to `/api/v2/method/making_tax_digital.api.mtd.vat.{method}` (not `frappe.call`) so custom headers can be sent.
- Attaches `MTDUtils.getMTDHeaders()` on every API call (fraud prevention headers from the browser).
- Optional `Gov-Test-Scenario` header per tab (passthrough to connector; see `04_hmrc_vat_api_proxy.md`).

### Tabs and APIs

| Tab | Whitelisted method | Notes |
|-----|-------------------|-------|
| Check VAT | `lookup_number` | Target VRN (required), requester VRN (optional) |
| Get VAT Obligations | `fetch_obligations` | From/to dates, status filter (`O` / `F`); HMRC test scenario dropdown |
| Submit VAT Return | `submit_return` | JSON return payload; HMRC test scenario dropdown |

### Fraud prevention feedback

Separate validation pane calls `get_fraud_prevention_header_feedback` via `frappe.call` to display connector/HMRC header feedback.

## Security

| Rule | Implementation |
|------|----------------|
| HMRC tokens never in Frappe | Connector stores tokens in `hmrc_token_store` |
| Site private key never in browser | JWT signed server-side only |
| OAuth URL only exposure | Browser receives `authorization_url`, not tokens or JWT |
| Challenge / subscription keys | Separate from HMRC OAuth (spec `02`) |
| Disconnect | No in-app disconnect; user emails support@imorphr.com |

## Edge Cases

| Scenario | Behaviour |
|----------|-----------|
| Company has no `tax_id` | Status probe: `unknown` + warning; Connect hidden; OAuth throws |
| Site connector config incomplete | Status probe: `unknown` + link to MTD General Settings; connector not called |
| VRN over subscription quantity | Connector returns `status: "blocked"` (HTTP 200, not 403) |
| No OAuth token for entitled VRN | Connector returns `status: "not_connected"` |
| Connector error on status probe | API throws; JS degrades to `unknown` with server message |
| OAuth start without VRN | `ValidationError`: company does not have valid tax ID |
| Production `hmrc_environment` | Test console hidden even when connected |
| Company exists but no Company MTD Setting | Obligation sync skips or warns separately; connection UI requires the DocType record |
| Token refresh failure on VAT routes | `503 hmrc.token_refresh_failed` on VAT calls — separate from connection-status probe (spec `04`) |
| Reconnect while connected | Same OAuth start flow as initial connect |

## Disconnection

There is no self-service disconnect in the app. When connected, the form shows a note directing users to email **support@imorphr.com**. After the connector unregisters the VRN, the **VAT Registration Numbers Used** count on MTD General Settings decreases by one.

## Frontend

File: `company_mtd_setting.js`

| Concern | Implementation |
|---------|----------------|
| Status on load | `refresh_hmrc_connection_status` on form `refresh` |
| Loading state | Blue "Checking..." pill while API call in flight |
| Error degrade | Catch XHR; parse `_server_messages`; build `unknown` response |
| Connect / Reconnect | Custom buttons driven by `update_hmrc_connection_actions` |
| Test console | Button when connected + sandbox |
| Box settings | Shown only on saved documents (separate from connection; spec `05`) |

## Permissions

- **Company MTD Setting**: System Manager only (read for status probe, write for OAuth start).
- **MTD Test Console**: Web page; relies on logged-in Frappe session and whitelisted API permissions.

## Related Specs

| Spec | Relationship |
|------|--------------|
| `01_overview.md` | End-to-end flow; HMRC connection is step 3 per company |
| `02_mtd_connector_subscription.md` | Prerequisite: site credentials and VRN quantity |
| `04_hmrc_vat_api_proxy.md` | VAT API calls after connection; fraud headers on VAT routes |
| `06_obligation_sync.md` | Uses connection gating before fetching obligations |
| `09_fraud_prevention_headers.md` | Headers sent from test console and VAT routes |

## Acceptance Criteria

- [ ] `get_hmrc_connection_status` returns `unknown` with `warning_message` when VRN is missing; connector is not called.
- [ ] `get_hmrc_connection_status` returns `unknown` with `warning_message` when site connector config is incomplete; connector is not called.
- [ ] `get_hmrc_connection_status` passthrough includes `status` and `hmrc_environment` on successful connector probe.
- [ ] Connection status JWT uses scope `oauth.read` and does not include fraud-prevention headers.
- [ ] `start_hmrc_oauth` returns `authorization_url` and redirects the browser to HMRC.
- [ ] OAuth JWT uses scope `oauth.manage`; request body includes `redirect_url` and `scope: read:vat write:vat`.
- [ ] `start_hmrc_oauth` throws when company has no VRN.
- [ ] Company MTD Setting shows Connect only for `not_connected` without `warning_message`.
- [ ] Company MTD Setting shows Reconnect for `connected`.
- [ ] Company MTD Setting shows Open MTD Test Console only for `connected` + `sandbox`.
- [ ] No Connect/Reconnect for `blocked` or `unknown`.
- [ ] Obligation sync throws actionable errors for not_connected, blocked, unknown, and warning states.
- [ ] HMRC OAuth tokens are not stored in any Frappe DocType.
