# Fraud Prevention Headers

## Purpose

HMRC requires **fraud prevention headers** (`Gov-*`) on VAT API calls. This app collects browser-sourced metadata on the client, passes it as custom HTTP headers on `frappe.call`, and assembles the full set of `Gov-*` headers on the Frappe server when calling the MTD Connector.

This spec covers:

- Client-side header and cookie collection (`MTDUtils`)
- Server-side `Gov-*` header catalogue and builder
- IP chain analysis and public IP resolution
- Display and window header validation
- Multi-factor authentication header (`Gov-Client-Multi-Factor`)
- Connector integration (`_build_hmrc_vat_jwt_headers`)
- Diagnostic utilities
- Failure and degradation behaviour

Which connector routes require fraud headers is specified in `04_hmrc_vat_api_proxy.md`. Desk callers (obligation sync, VAT submit) are specified in `06_obligation_sync.md` and `08_vat_return_submission.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| Client collection (`MTDUtils.getMTDHeaders`, device cookie) | Which connector routes require fraud headers (`04_hmrc_vat_api_proxy.md`) |
| Server builder (`FraudPreventionHeaderBuilder`) | JWT signing and connector HTTP (`04`) |
| IP chain analysis and server public IP resolution | OAuth routes — no fraud headers (`03_hmrc_connection.md`) |
| MFA header and login hook | Obligation sync / submit UX (`06`, `08`) |
| Display/window header validation | `Gov-Test-Scenario` passthrough (`04`) |
| Diagnostic pages (`mtd_test_headers.html`, connector feedback pane) | Site subscription (`02_mtd_connector_subscription.md`) |

**Out of scope:** Network-topology-perfect IP attribution for all VPN/proxy setups; connector-side header forwarding implementation (documented in `04`).

## Architecture

```mermaid
sequenceDiagram
    participant Browser
    participant Frappe as FrappeRequest
    participant Builder as FraudPreventionHeaderBuilder
    participant Conn as mtd_connector
    participant MTDC as MTDConnector

    Browser->>Browser: MTDUtils.getMTDHeaders
    Browser->>Frappe: frappe.call with ERPNext-MTD custom headers + cookie
    Frappe->>Builder: Factory reads request headers/cookies
    Builder->>Builder: set_all_fraud_prevention_headers
    Builder-->>Conn: Gov headers dict
    Conn->>Conn: merge JWT Authorization + Gov-Test-Scenario
    Conn->>MTDC: HTTP with Gov headers
```

Headers are **never** assembled in the browser for production VAT routes. The server builder reads the active Frappe HTTP request and produces `Gov-*` headers for the connector.

## When Fraud Headers Are Required

Summary — full route table in `04_hmrc_vat_api_proxy.md`:

| Call path | Fraud headers? |
|-----------|----------------|
| Obligations fetch, VAT submit, VRN check | Yes — via `_build_hmrc_vat_jwt_headers` |
| Fraud prevention feedback (connector) | No — JWT `vat.read` only |
| OAuth / connection status | No |
| Return preparation | No connector call |
| `validate_fraud_prevention_headers` (diagnostic) | Builds headers; calls HMRC test API **directly** with app auth token (not connector) |

### Desk integration points

These flows pass `MTDUtils.getMTDHeaders()` on `frappe.call`:

| Trigger | File |
|---------|------|
| MTD VAT Return list — Sync Now | `mtd_vat_return_list.js` |
| MTD VAT Return form — Submit to HMRC | `mtd_vat_return.js` |
| Sandbox MTD Test Console (VAT tabs) | `mtd_test_api.html` |

The sandbox test console validation pane calls `get_fraud_prevention_header_feedback` **without** attaching `Gov-*` headers to that connector request.

## Client-Side Collection

Module: `making_tax_digital.MTDUtils` (`mtd_utils.js`)

`getMTDHeaders()` is async and returns custom headers for the active `frappe.call`:

| Custom header | Source |
|---------------|--------|
| `ERPNext-MTD-Gov-Client-Browser-JS-User-Agent` | `window.navigator.userAgent` |
| `ERPNext-MTD-Gov-Client-Screens` | `window.screen` — `width`, `height`, `scaling-factor` (`devicePixelRatio`), `colour-depth` (`colorDepth`); primary screen only |
| `ERPNext-MTD-Gov-Client-Timezone` | Local timezone offset as `UTC±hh:mm` |
| `ERPNext-MTD-Gov-Client-Window-Size` | `window.innerWidth` and `window.innerHeight` |
| `ERPNext-MTD-Gov-Vendor-Public-IP` | `UrlToIpResolver.resolvePublicIP(window.location.hostname)` |

Also included: `Accept: application/json`, `X-Frappe-CSRF-Token`.

### Device ID cookie

| Aspect | Detail |
|--------|--------|
| Cookie name | `ERPNext-MTD-Gov-Client-Device-Id` |
| Value | UUID (`crypto.randomUUID()`) |
| Lifetime | 20 years |
| Attributes | `path=/`, `SameSite=Lax` |
| Creation | Generated on first `getMTDHeaders()` call if absent |

The server reads this cookie when building `Gov-Client-Device-ID`.

### UrlToIpResolver

Module: `making_tax_digital.UrlToIpResolver` (`url_to_ip_resolver.js`)

Resolves the site hostname to a public IPv4 address via Google DNS-over-HTTPS (`https://dns.google/resolve`):

- Per-hostname cache: 15 minutes
- Up to 3 retries with 5-second timeout
- Never throws — returns fresh IP, stale cache, or `null`
- When `null`, `ERPNext-MTD-Gov-Vendor-Public-IP` is sent as empty string

Used as a fallback hint for server public IP when the reverse-proxy chain does not expose it.

## Server-Side Gov Header Catalogue

Built by `FraudPreventionHeaderBuilder.set_all_fraud_prevention_headers()` in this order:

| Gov header | Value source |
|------------|--------------|
| `Gov-Client-Connection-Method` | Constant `WEB_APP_VIA_SERVER` |
| `Gov-Client-Browser-JS-User-Agent` | Custom header `ERPNext-MTD-Gov-Client-Browser-JS-User-Agent` (required) |
| `Gov-Client-Device-ID` | Cookie `ERPNext-MTD-Gov-Client-Device-Id` (UUID validated) |
| `Gov-Client-Multi-Factor` | `get_gov_client_multi_factor_header_value(session user)` or `""` |
| `Gov-Client-Public-IP` | First public IP in XFF/Forwarded chain |
| `Gov-Client-Public-IP-Timestamp` | UTC ISO `yyyy-MM-ddTHH:mm:ss.sssZ` when client IP present; else `""` |
| `Gov-Client-Public-Port` | `X-Client-Port` header, else `REMOTE_PORT`, else `""` |
| `Gov-Client-Screens` | Custom header (validated) |
| `Gov-Client-Timezone` | Custom header (required; format not strictly validated) |
| `Gov-Client-User-IDs` | `iMORPHr-ERPNext={percent-encoded session user}` |
| `Gov-Client-Window-Size` | Custom header (validated) |
| `Gov-Vendor-Forwarded` | RFC-style hop chain when >1 public IP; else `""` |
| `Gov-Vendor-License-IDs` | Empty string (HMRC exemption pending) |
| `Gov-Vendor-Product-Name` | Percent-encoded `iMORPHr-ERPNext` |
| `Gov-Vendor-Public-IP` | Last public IP in chain or resolver / custom header fallback |
| `Gov-Vendor-Version` | `making_tax_digital={installed app version}` |

### Factory

`FraudPreventionHeaderBuilderFactory.create()` reads from the active Frappe request:

| Input | Source |
|-------|--------|
| User | `frappe.session.user` |
| Headers | `frappe.local.request.headers` |
| Cookies | `frappe.local.request.cookies` |
| Remote address | `frappe.local.request.remote_addr` |
| Remote port | `frappe.local.request.environ.REMOTE_PORT` |

The builder must run in the **same HTTP request** as the desk `frappe.call` that triggers the connector. Client custom headers must be present on that request.

## IP Chain Analysis

Module: `IPChainAnalyzer` (`ip_chain_analyzer.py`)

### Chain construction

1. Prefer `X-Forwarded-For` (comma-separated list).
2. If absent, parse `Forwarded` header (`for=` fields, RFC 7239).
3. Append `remote_addr` if not already in the chain.
4. Filter to **public IPs only** (exclude private, loopback, link-local).

### Derived values

| Value | Rule |
|-------|------|
| Client public IP | First public IP in chain |
| Server public IP | Last public IP when chain has >1 hop; else `ERPNext-MTD-Gov-Vendor-Public-IP` custom header or `ServerPublicIPResolver` |
| `Gov-Vendor-Forwarded` | Built when chain has >1 public hop: `by={server}&for={client}` plus intermediate hops |

### ServerPublicIPResolver

Class-level resolver using `https://api64.ipify.org?format=json`:

- 15-minute cache (shared across callers)
- Up to 3 retries, 3-second timeout
- Never raises exceptions
- On failure: returns stale cache if available, else `None`

Containers and cloud VMs typically cannot determine their public IP locally; ipify provides the outward-facing address.

## Display Header Validation

`DisplayHeaderValidator` validates `Gov-Client-Screens` and `Gov-Client-Window-Size` before they are copied to `Gov-*` headers.

### Format

Key-value pairs separated by `&` (e.g. `width=1920&height=1080&scaling-factor=1&colour-depth=24`).

### Rules

| Key | Validation |
|-----|------------|
| `width`, `height` | Required; positive whole numbers |
| `scaling-factor` | Decimal number (screens only) |
| `colour-depth` | Integer (screens only) |

Invalid format → `frappe.throw` (`ValidationError`).

Missing required custom headers or invalid device cookie UUID → `ValueError` (build fails before connector call).

## Multi-Factor Header

`Gov-Client-Multi-Factor` records the user's latest 2FA login for HMRC compliance.

### Login tracking

| Component | Detail |
|-----------|--------|
| Hook | `on_login` in `hooks.py` → `login_handler.on_login` |
| Function | `update_latest_mfa_login(user)` |
| Condition | User is not Guest and `should_run_2fa(user)` is true |
| Storage | **Latest 2FA User Login** DocType (autoname = user; at most one record per user) |
| Fields | `method` (OTP App / SMS / Email), `latest_2fa_login_time` |

### Header value format

When a 2FA login record exists:

```
type={method}&timestamp={utc}&unique-reference={hash}
```

All components are percent-encoded.

| Component | Detail |
|-----------|--------|
| Method mapping | OTP App → `TOTP`; Email/SMS → `AUTH_CODE`; other → `OTHER` |
| Timestamp | Latest 2FA login converted to UTC `yyyy-MM-ddTHH:MMZ` |
| Unique reference | SHA-256 hex of `{user}|{mtd_method}|{salt}` |
| Salt | `MTD General Settings.multi_factor_header_reference_salt` (64-char hex, set on post-install) |

When 2FA is disabled or no record exists: header value is `""`.

## Connector Assembly

`_build_hmrc_vat_jwt_headers` in `mtd_connector.py`:

1. Build RS256 JWT with route-specific scope (`vat.read`, `vat.submit`, etc.).
2. `FraudPreventionHeaderBuilderFactory.create().set_all_fraud_prevention_headers().build()`.
3. Set `Authorization: Bearer {jwt}`.
4. Forward inbound `Gov-Test-Scenario` header if present on the Frappe request (sandbox test scenarios — see `04`).

The returned header dict is sent on connector HTTP requests for Pattern A VAT routes (obligations, submit, VRN check).

## Diagnostic Utilities

Non-production tools for header validation and debugging:

| Utility | Path / API | Behaviour |
|---------|------------|-----------|
| Header test page | `mtd_test_headers.html` | Manual web page; user supplies HMRC application auth token; calls `validate_fraud_prevention_headers` which builds `Gov-*` headers and GETs HMRC test endpoint `/test/fraud-prevention-headers/validate` **directly** (not via connector) |
| Test console validation pane | `mtd_test_api.html` | Calls `get_fraud_prevention_header_feedback` via connector; **no** `Gov-*` headers on that connector request |

These are for sandbox diagnostics only. Production VAT flows use the connector path with full fraud headers.

## Failure and Degradation Behaviour

| Condition | Behaviour |
|-----------|-----------|
| Missing browser custom header | `ValueError` — build fails |
| Invalid device cookie UUID | `ValueError` |
| Invalid screens/window format | `ValidationError` |
| No public client IP in chain | `Gov-Client-Public-IP` and timestamp set to `""` |
| Single public-hop chain | `Gov-Vendor-Forwarded` set to `""` |
| ipify / DNS resolver outage | Empty or stale cached IP; VAT request continues |
| 2FA not enabled / no login record | `Gov-Client-Multi-Factor` set to `""` |
| Missing `X-Client-Port` and `REMOTE_PORT` | `Gov-Client-Public-Port` set to `""` |

Optional network attributes degrade gracefully; required client-sourced headers fail fast.

## Edge Cases and Known Gaps

| Gap | Notes |
|-----|-------|
| VPN / private network client | May yield incorrect client public IP if reverse proxy does not set XFF correctly |
| Multi-monitor setup | Only primary `window.screen` values sent; HMRC docs allow all screens |
| Timezone format | Not strictly validated server-side beyond presence check |
| `Gov-Vendor-License-IDs` | Empty string; HMRC exemption pending |
| Builder negative tests | TODO in `test_fraud_prevention_header_builder.py` — only positive cases today |
| `validate_fraud_prevention_headers` | Direct HMRC test API call; not the production connector path |
| Frappe Cloud `X-Client-Port` | Relies on reverse proxy forwarding true client port |

## Related Specs

| Spec | Relationship |
|------|--------------|
| `02_mtd_connector_subscription.md` | Post-install MFA salt on MTD General Settings |
| `03_hmrc_connection.md` | Test console; OAuth routes without fraud headers |
| `04_hmrc_vat_api_proxy.md` | Which VAT routes attach headers; `Gov-Test-Scenario` |
| `06_obligation_sync.md` | Sync Now passes `MTDUtils.getMTDHeaders()` |
| `08_vat_return_submission.md` | Submit passes `MTDUtils.getMTDHeaders()` |

## Acceptance Criteria

- [ ] `MTDUtils.getMTDHeaders()` supplies all required custom headers and device cookie.
- [ ] Builder produces all `Gov-*` headers in documented order via `set_all_fraud_prevention_headers`.
- [ ] Missing custom headers or invalid device UUID fail fast.
- [ ] Screens and window-size headers validated by `DisplayHeaderValidator`.
- [ ] Client public IP derived from first public IP in XFF/Forwarded chain.
- [ ] `Gov-Vendor-Forwarded` populated only when multiple public hops exist.
- [ ] MFA header empty when 2FA disabled; non-empty with correct format when 2FA login recorded.
- [ ] Unique reference hash uses site salt from MTD General Settings.
- [ ] `_build_hmrc_vat_jwt_headers` merges fraud headers with JWT for Pattern A VAT routes.
- [ ] Desk sync and submit pass `MTDUtils.getMTDHeaders()` on `frappe.call`.
- [ ] Fraud feedback route does not attach `Gov-*` headers.
- [ ] Resolver failures degrade gracefully without crashing VAT calls.
