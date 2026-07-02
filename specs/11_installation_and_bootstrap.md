# Installation and Bootstrap

## Purpose

When the **making_tax_digital** app is installed on a Frappe site (`bench install-app making_tax_digital`), automatic bootstrap runs to initialize site-wide defaults, register runtime hooks, ship the desk workspace, and load client asset bundles.

This spec covers:

- App dependencies and version requirements
- `after_install` hook and MTD General Settings defaults
- Registered Frappe hooks (`after_install`, `on_login`)
- Login-time MFA tracking bootstrap
- Making Tax Digital workspace shortcuts
- Desk and web client asset bundles
- Diagnostic www pages shipped with the app

Manual onboarding after install (connector subscription, company configuration, HMRC connection) is specified in specs `02` through `05`. Fraud header and MFA details are in `09_fraud_prevention_headers.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| `after_install` hook and MTD General Settings defaults | Subscription flow after install (`02_mtd_connector_subscription.md`) |
| `on_login` → MFA tracking | Full fraud header spec (`09_fraud_prevention_headers.md`) |
| Workspace shortcuts | Per-DocType permissions (`01_overview.md`, `05`, `10`) |
| Asset bundles (`MTDUtils`, report formatter) | Report behaviour (`10_reporting_and_evidence.md`) |
| Obligation sync default fields | Full sync spec (`06_obligation_sync.md`) |
| Diagnostic www pages | HMRC connection / test console (`03_hmrc_connection.md`) |

**Out of scope:** `bench install` / Docker setup instructions; uninstall (not implemented); legacy Frappe Connected App bootstrap (removed — see known gaps).

## Prerequisites and Dependencies

From [`hooks.py`](making_tax_digital/hooks.py) and [`pyproject.toml`](pyproject.toml):

| Requirement | Detail |
|-------------|--------|
| Frappe | `>=15.0.0,<16.0.0` |
| ERPNext | `required_apps = ["erpnext"]` — install blocked without it |
| Python | `>=3.10` |

## Post-Install Hook

Registered in hooks: `after_install = "making_tax_digital.install.after_install"`

Implementation: [`install.py`](making_tax_digital/install.py)

```mermaid
sequenceDiagram
    participant Bench
    participant Install as install.after_install
    participant Settings as MTD General Settings

    Bench->>Install: after_install
    Install->>Settings: initialize_multi_factor_header_reference_salt
    Install->>Settings: initialize_obligation_sync_settings
    Install->>Settings: initialize_mtd_connector_url
```

`frappe.get_single("MTD General Settings")` creates the single DocType record if it does not yet exist.

### `initialize_multi_factor_header_reference_salt`

| Aspect | Detail |
|--------|--------|
| Generates | `secrets.token_hex(32)` — 64-character hex string |
| Saves to | `MTD General Settings.multi_factor_header_reference_salt` (Password field, hidden) |
| When | **Always** on install — overwrites any existing value |

Used by `Gov-Client-Multi-Factor` unique-reference hashing — see `09_fraud_prevention_headers.md`.

### `initialize_obligation_sync_settings`

| Field | Value set |
|-------|-----------|
| `show_sync_warning_after_days` | `1` |
| `obligation_sync_lookback_years` | `2` |

**Always** runs on install (resets to defaults). Does not set `obligation_last_sync` (remains empty until first successful sync). See `06_obligation_sync.md`.

### `initialize_mtd_connector_url`

| Aspect | Detail |
|--------|--------|
| Default | `https://mtd.imorphr.com` |
| When | Only if `mtd_connector_url` is empty or whitespace |
| Reinstall | Preserves admin-configured URL |

See `02_mtd_connector_subscription.md`.

## Post-Install Defaults Summary

| Field | Set on install? | Default | Related spec |
|-------|-----------------|---------|--------------|
| `mtd_connector_url` | If empty | `https://mtd.imorphr.com` | `02` |
| `show_sync_warning_after_days` | Always | `1` | `06` |
| `obligation_sync_lookback_years` | Always | `2` | `06` |
| `multi_factor_header_reference_salt` | Always | Random 64-char hex | `09` |
| `obligation_last_sync` | No | empty | `06` |
| Subscription credentials | No | empty — user subscribes via UI | `02` |

## What Install Does Not Do

| Not bootstrapped | Notes |
|------------------|-------|
| Company MTD Setting records | Created manually per ERPNext company |
| HMRC OAuth / subscription | User-driven after install (`02`, `03`) |
| Scheduler / cron jobs | Obligation sync is manual (`06`) |
| Fixtures or data migrations | No `patches/` directory in app |
| Uninstall cleanup | `before_uninstall` / `after_uninstall` commented out in hooks |
| Frappe Connected App "MTD" | Legacy README claim; not in current `install.py` — OAuth via MTD Connector |

DocTypes and reports are installed via standard Frappe migrate when the app is installed; `after_install` only initializes MTD General Settings fields.

## Runtime Hooks

Registered in [`hooks.py`](making_tax_digital/hooks.py):

| Hook | Handler | Purpose |
|------|---------|---------|
| `after_install` | `making_tax_digital.install.after_install` | Post-install defaults on MTD General Settings |
| `on_login` | `making_tax_digital.login_handler.on_login` | Update Latest 2FA User Login when 2FA enabled |

### Not registered

| Hook type | Status |
|-----------|--------|
| `scheduler_events` | None — no scheduled obligation sync |
| `doc_events` | None |
| `before_request` / `after_request` | None |
| `before_uninstall` / `after_uninstall` | Commented out |

### Other hooks settings

| Setting | Value |
|---------|-------|
| `export_python_type_annotations` | `True` |
| `app_include_js` | `making_tax_digital.bundle.js` |
| `app_include_css` | `/assets/making_tax_digital/css/making_tax_digital.css` |
| `web_include_js` | `making_tax_digital-web.bundle.js` |

## Login Bootstrap

[`login_handler.on_login`](making_tax_digital/login_handler.py) calls `update_latest_mfa_login(login_manager.user)` on every successful login:

| Condition | Behaviour |
|-----------|-----------|
| User is Guest | Skipped |
| `should_run_2fa(user)` is false | No update |
| 2FA enabled for user | Upsert **Latest 2FA User Login** with method and timestamp |

Full MFA header behaviour: `09_fraud_prevention_headers.md`.

## Workspace

Shipped as module JSON: `making_tax_digital/workspace/making_tax_digital/making_tax_digital.json`

| Property | Value |
|----------|-------|
| Label | Making Tax Digital |
| Public | Yes |
| Role restrictions | None (`roles: []`) |
| Icon | table |

### Shortcuts

| Card | Links |
|------|-------|
| Return | MTD VAT Return |
| Settings | MTD General Settings, Company MTD Setting |

Reports (MTD Box Setting Report, MTD VAT Return Report) are not linked from the workspace. They are reachable via DocType form actions or direct query-report routes — see `10_reporting_and_evidence.md`.

## Client Asset Bundles

### Desk bundle (`making_tax_digital.bundle.js`)

Loaded on all desk pages via `app_include_js`:

| Module | Purpose |
|--------|---------|
| `vat_report_client_helper.js` | Shared tree report formatter |
| `url_to_ip_resolver.js` | Hostname → public IP for fraud headers |
| `mtd_utils.js` | `MTDUtils.getMTDHeaders()` for sync/submit |

### Web bundle (`making_tax_digital-web.bundle.js`)

Loaded on website pages via `web_include_js`:

| Module | Purpose |
|--------|---------|
| `url_to_ip_resolver.js` | DNS resolution for diagnostic pages |
| `mtd_utils.js` | Fraud header collection on www pages |

### Desk CSS

`making_tax_digital.css` loaded via `app_include_css`.

## Diagnostic www Pages

Non-production pages shipped under `www/`:

| Page | Purpose | Related spec |
|------|---------|--------------|
| `mtd_test_api.html` | Sandbox MTD Test Console | `03_hmrc_connection.md` |
| `mtd_test_headers.html` | Direct HMRC fraud-header validate test | `09_fraud_prevention_headers.md` |

These are not part of standard onboarding. They require an authenticated Frappe session and (for the test console) an HMRC sandbox-connected company.

## Module and DocTypes Shipped

Single Frappe module: **Making Tax Digital** (`modules.txt`)

DocTypes installed via migrate:

| DocType | Type |
|---------|------|
| MTD General Settings | Single |
| Company MTD Setting | Per company |
| MTD VAT Return | Per obligation |
| MTD VAT Return Entry | Evidence rows |
| Latest 2FA User Login | Per user (2FA tracking) |

Reports: MTD Box Setting Report, MTD VAT Return Report — see `10_reporting_and_evidence.md`.

## Edge Cases

| Scenario | Behaviour |
|----------|-----------|
| Reinstall app | Connector URL preserved if set; salt and sync settings reset to defaults |
| Install without ERPNext | Blocked by `required_apps` |
| MTD General Settings already customized | Salt and sync lookback/warning overwritten on reinstall |
| First login after install | `on_login` may create Latest 2FA User Login if 2FA enabled |

## Known Gaps

| Gap | Notes |
|-----|-------|
| No uninstall hook | App data and DocType records remain on uninstall |
| No `before_tests` hook | Commented out in hooks |
| README Connected App section | Outdated — claims install creates Frappe Connected App "MTD"; current architecture uses MTD Connector OAuth (`03`) |
| Reinstall rotates MFA salt | May change `Gov-Client-Multi-Factor` unique-reference hashes for existing 2FA login records |
| No dedicated install tests | `initialize_*` functions called from MFA test setUp only |

## Related Specs

| Spec | Relationship |
|------|--------------|
| `01_overview.md` | Post-install defaults summary; workspace overview |
| `02_mtd_connector_subscription.md` | Connector URL default; subscription after install |
| `06_obligation_sync.md` | Obligation sync settings initialized on install |
| `09_fraud_prevention_headers.md` | MFA salt and login hook |
| `10_reporting_and_evidence.md` | Reports shipped with app; workspace does not link them |

## Acceptance Criteria

- [ ] `after_install` runs three initialize functions in order.
- [ ] Empty `mtd_connector_url` defaults to `https://mtd.imorphr.com`.
- [ ] `show_sync_warning_after_days` and `obligation_sync_lookback_years` set to 1 and 2.
- [ ] `multi_factor_header_reference_salt` generated and stored on MTD General Settings.
- [ ] `on_login` hook registered and updates Latest 2FA User Login when 2FA enabled.
- [ ] Workspace exposes MTD VAT Return, MTD General Settings, and Company MTD Setting.
- [ ] Desk bundle includes MTDUtils and vat report client helper.
- [ ] `required_apps` includes erpnext.
- [ ] No scheduler, fixtures, or uninstall hooks are registered.
