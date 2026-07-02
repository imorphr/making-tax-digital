# HMRC VAT API Proxy

## Purpose

This app does **not** call HMRC VAT APIs directly. All HMRC VAT **data** operations — fetching obligations, submitting returns, checking VRNs, and fraud-prevention feedback — are proxied through the **iMORPHr MTD Connector**.

This spec defines the shared integration contract for those VAT proxy calls: authentication, headers, routes, validation, responses, errors, and where they are invoked in the product.

OAuth and connection-status routes use the same connector client but are documented in `03_hmrc_connection.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| Obligations fetch, VAT return submit, VRN check, fraud feedback | Site subscription (`02_mtd_connector_subscription.md`) |
| `HMRCVATClient` VAT methods and whitelisted wrappers | HMRC OAuth and connection status (`03_hmrc_connection.md`) |
| JWT + fraud-prevention header assembly for VAT routes | Fraud header field catalogue (`09_fraud_prevention_headers.md`) |
| `Gov-Test-Scenario` passthrough (sandbox) | Full obligation sync flow (`06_obligation_sync.md`) |
| Local payload validation before connector calls | Full submit UX and declaration (`08_vat_return_submission.md`) |
| Connector error envelope and user-facing formatting | Company box filters (`05_company_box_filter_settings.md`) |
| Integration points (who triggers which VAT call) | Liabilities, payments, penalties APIs |

## Prerequisites

1. **Complete site connector configuration** on MTD General Settings (tenant, plan, RSA keys) — see `02_mtd_connector_subscription.md`.
2. **Company VRN** on `Company.tax_id` (required for most operations; see Check VRN edge case).
3. **HMRC connection** for the company (`status: connected` on connection probe) — required in practice for successful VAT calls; enforced explicitly before obligation sync (see `03_hmrc_connection.md`).

## Identity and Configuration

| Concept | Source in Frappe | Used by connector |
|---------|------------------|-------------------|
| Company | Frappe company name | Internal only; not sent to connector |
| VRN | `Company.tax_id` (stripped) | URL path for VAT routes |
| Connector base URL | `MTD General Settings.mtd_connector_url` | HTTP base |
| Tenant ID | `MTD General Settings.mtd_connector_tenant_id` | JWT `tenant_id` |
| Plan ID | `MTD General Settings.mtd_connector_plan_id` | JWT `plan_id` |
| Signing key | `mtd_connector_key_id` + `mtd_connector_private_key` | RS256 JWT |

The connector does not accept a Frappe company code; VRN is the external identifier.

## Architecture

```mermaid
sequenceDiagram
    participant Client as DeskOrTestConsole
    participant API as WhitelistedOrInternal
    participant Builder as FraudPreventionBuilder
    participant Conn as mtd_connector
    participant MTDC as MTDConnector
    participant HMRC as HMRC

    Client->>API: frappe.call or internal call
    Note over Client,API: Optional custom headers from MTDUtils.getMTDHeaders
    API->>Conn: VAT helper e.g. fetch_hmrc_obligations
    Conn->>Builder: Build Gov headers from frappe.local.request
    Conn->>Conn: Build JWT RS256
    Conn->>MTDC: HTTP with Authorization + Gov headers
    MTDC->>HMRC: Proxied VAT API call
    MTDC-->>API: JSON response or error envelope
```

Desk flows (submit return, sync obligations) call `MTDUtils.getMTDHeaders()` and pass the result as custom headers on `frappe.call`. The server-side `FraudPreventionHeaderBuilder` reads those values from `frappe.local.request` when assembling `Gov-*` headers. The sandbox test console uses `fetch` instead of `frappe.call` for the same reason.

## Request Authentication

### Pattern A: JWT + fraud prevention headers

Used by **obligations**, **submit return**, and **check VRN**.

1. Build RS256 JWT with route-specific `scope`, `tenant_id`, `plan_id`, `kid`, `iss` (site URL), 300-second TTL.
2. Build all allowlisted `Gov-*` headers via `FraudPreventionHeaderBuilderFactory` on the Frappe backend.
3. Set `Authorization: Bearer {jwt}`.
4. If the inbound Frappe request includes `Gov-Test-Scenario`, forward it on the connector HTTP request (sandbox test scenarios).

Helper: `_build_hmrc_vat_jwt_headers` in `mtd_connector.py`.

### Pattern B: JWT only

Used by **fraud-prevention-header feedback**.

- `Authorization: Bearer {jwt}` with scope `vat.read`.
- No `Gov-*` headers on the connector request.

### OAuth and connection routes

Documented in `03_hmrc_connection.md` — JWT only (`oauth.read`, `oauth.manage`), no fraud headers.

### Security rules

- Private keys, raw JWTs, and HMRC access tokens are **never** returned to the browser.
- All connector HMRC VAT calls that require authentication are signed on the Frappe backend.

## Implemented Connector Routes

Base path: `{mtd_connector_url}/api/v1`

| Operation | Method | Path | JWT scope | Fraud headers |
|-----------|--------|------|-----------|---------------|
| Fetch obligations | GET | `/hmrc/vat/{vrn}/obligations` | `vat.read` | Yes |
| Submit return | POST | `/hmrc/vat/{vrn}/returns` | `vat.submit` | Yes |
| Check VRN (simple) | GET | `/hmrc/vat/check-vrn/{target_vrn}` | `vat.read` | Yes |
| Check VRN (with requester) | GET | `/hmrc/vat/{requester_vrn}/check-vrn/{target_vrn}` | `vat.read` | Yes |
| Fraud feedback | GET | `/hmrc/vat/{vrn}/fraud-prevention-header-feedback` | `vat.read` | No |

VRN path segments are URL-encoded.

---

### Fetch obligations

**Connector:** `GET /hmrc/vat/{vrn}/obligations`

**Query parameters:**

| Parameter | Required | Format | Notes |
|-----------|----------|--------|-------|
| `from` | Yes*, | `YYYY-MM-DD` | Start of date range |
| `to` | Yes* | `YYYY-MM-DD` | End of date range |
| `status` | No | `O` or `F` | Open or Fulfilled |

\* Both `from` and `to` are required unless `status` is `O` (open obligations only).

**Local validation** (`HMRCVATClient.fetch_obligations`):

- `status` must be `O` or `F` if provided; otherwise `ValueError`.
- If `status` is not `O`, both `from_date` and `to_date` are required; otherwise `ValueError`.

**Response** (typed as `HMRCObligationResponse`):

```json
{
  "obligations": [
    {
      "periodKey": "26A1",
      "start": "2026-01-01",
      "end": "2026-03-31",
      "due": "2026-05-07",
      "status": "O",
      "received": null
    }
  ]
}
```

**Typical connector errors:** `409 hmrc.not_connected`, `403 auth.vrn_forbidden`, `503 hmrc.token_refresh_failed`, `422 hmrc.validation_failed`.

---

### Submit VAT return

**Connector:** `POST /hmrc/vat/{vrn}/returns`

**Request body** (HMRC return schema; validated locally before the connector call):

| Field | Type | Notes |
|-------|------|-------|
| `periodKey` | string | HMRC period key |
| `vatDueSales` | number | Box 1 |
| `vatDueAcquisitions` | number | Box 2 |
| `totalVatDue` | number | Box 3 |
| `vatReclaimedCurrPeriod` | number | Box 4 |
| `netVatDue` | number | Box 5 |
| `totalValueSalesExVAT` | number | Box 6 |
| `totalValuePurchasesExVAT` | number | Box 7 |
| `totalValueGoodsSuppliedExVAT` | number | Box 8 |
| `totalAcquisitionsExVAT` | number | Box 9 |
| `finalised` | boolean | Must be `true` for submission |

**Local validation** (`HMRCVATClient.submit_tax_return`):

- All keys above must be present; missing keys → `ValueError`.
- Each value must match the expected type; wrong type → `TypeError`.
- Connector is not called if validation fails.

**Production payload** is built in `MTDVATReturn.send_vat_return_to_hmrc` from the prepared return document fields with `finalised: true`.

**Success response** (connector-enriched JSON):

- HMRC body fields at root: `processingDate`, `paymentIndicator`, `formBundleNumber`, `chargeRefNumber`, etc.
- Nested `receiptFieldsFromHmrcResponseHeaders`: `receiptId`, `receiptTimestamp`, `correlationId` (empty string if HMRC did not return a header).

**Receipt mapping** (`parse_submit_vat_return_receipt` → `VATReturnSubmissionReceipt`):

| Receipt field | Source |
|---------------|--------|
| `receipt_json` | Full connector JSON (as string) |
| `correlation_id`, `receipt_id`, `receipt_timestamp` | `receiptFieldsFromHmrcResponseHeaders` |
| `processing_date`, `form_bundle_number`, `payment_indicator`, `charge_ref_number` | Root response fields |

The full success JSON is stored in `MTD VAT Return.submission_receipt_json`.

---

### Check VRN

**Connector paths:**

- Without requester: `GET /hmrc/vat/check-vrn/{target_vrn}`
- With requester: `GET /hmrc/vat/{requester_vrn}/check-vrn/{target_vrn}`

**Local behaviour:**

- `target_vrn` is required (throws if blank after strip).
- `HMRCVATClient.lookup` (whitelisted `lookup_number`): requires company VRN on client construction; defaults `target_vrn` to company VRN when omitted; passes optional `requester_vrn`.
- Low-level `check_hmrc_vrn(company, target_vrn, ...)` does **not** read company VRN for the path when a target is provided (company parameter is unused for URL construction).

**Response:** Passthrough HMRC lookup JSON (e.g. includes `consultationNumber` when returned).

---

### Fraud prevention header feedback

**Connector:** `GET /hmrc/vat/{vrn}/fraud-prevention-header-feedback`

**Headers:** JWT only (`vat.read`); no `Gov-*` headers.

**Response:** Passthrough connector feedback (e.g. list of recent requests and validation results).

Used by the sandbox test console validation pane.

## Whitelisted APIs

Module: `making_tax_digital.api.mtd.vat`

| Method | Delegates to | Typical caller |
|--------|--------------|----------------|
| `lookup_number(company_name, target_vat_number?, requester_vat_numer?)` | `HMRCVATClient.lookup` | Sandbox test console |
| `fetch_obligations(company_name, from_date?, to_date?, status?)` | `HMRCVATClient.fetch_obligations` | Test console; obligation sync (internal) |
| `submit_return(company_name, return_data)` | `HMRCVATClient.submit_tax_return` | Test console; production submit (internal) |
| `get_fraud_prevention_header_feedback(company_name)` | `HMRCVATClient.get_fraud_prevention_header_feedback` | Test console validation pane |

### Not a connector call: `get_declaration_text`

`get_declaration_text(company)` returns static taxpayer and agent declaration text for the submit confirmation dialog. It does not call the connector. The `company` parameter is accepted but not used today. Full submit UX is specified in `08_vat_return_submission.md`.

### Connection routes (spec 03)

| Method | Document |
|--------|----------|
| `get_hmrc_connection_status` | `03_hmrc_connection.md` |
| `start_hmrc_oauth` | `03_hmrc_connection.md` |

## Preconditions

Every VAT proxy helper in `mtd_connector.py` applies these guards before calling the connector:

| Guard | Behaviour |
|-------|-----------|
| Company VRN missing | Throws for obligations, submit, fraud feedback |
| Target VRN missing | Throws for check VRN only |
| Incomplete site connector config | Throws with link to MTD General Settings |
| HMRC not connected / VRN not entitled | Connector HTTP error (e.g. `hmrc.not_connected`, `auth.vrn_forbidden`) |

Obligation sync additionally calls `assert_hmrc_connection_ready_for_obligation_sync` before `fetch_hmrc_obligations` (see `03_hmrc_connection.md`).

## Gov-Test-Scenario (sandbox)

For Pattern A routes, when the inbound Frappe HTTP request includes header `Gov-Test-Scenario`, the value is forwarded unchanged on the connector request. This enables HMRC sandbox test scenarios from:

- MTD Test Console (per-tab scenario dropdown)
- Any desk `frappe.call` that supplies the header

## Error Handling

Connector errors use a standard JSON envelope:

```json
{
  "error": {
    "code": "hmrc.not_connected",
    "message": "HMRC is not connected for this VRN.",
    "correlation_id": "...",
    "retry_after_seconds": 60,
    "details": { }
  }
}
```

`MTDConnectorErrorParser` handles parsing and user-facing display:

| Behaviour | Detail |
|-----------|--------|
| Title | Mapped from error code prefix (`hmrc.`, `subscription.`, `auth.`, etc.) |
| Message format | `message (code)`; HMRC line first when `details.hmrc_code` + `details.hmrc_message` present |
| Nested HMRC errors | Up to 10 items from `details.hmrc_errors`; overflow summarised |
| Validation fields | `details.fields` rendered as separate lines |
| OAuth details | `oauth_error`, `oauth_error_description` when present |
| Retry | `retry_after_seconds` shown when set |
| Correlation ID | Logged only; not shown to user |
| Connection failures | Title "Connection Error"; see also `02_mtd_connector_subscription.md` |

Non-2xx responses throw via `frappe.throw`. Multi-line messages use `as_list=True`.

**Bulk obligation sync:** Per-company exceptions are caught; failed companies are listed in the final error. Successful companies may be committed before throw (see `06_obligation_sync.md`).

## Integration Points

| User / system trigger | VAT operation | Fraud headers from client |
|----------------------|---------------|---------------------------|
| MTD VAT Return list — **Sync Now** | `fetch_hmrc_obligations` (after connection gating) | Yes (`MTDUtils.getMTDHeaders`) |
| MTD VAT Return form — **Submit to HMRC** | `submit_hmrc_vat_return` via `send_vat_return_to_hmrc` | Yes (`MTDUtils.getMTDHeaders`) |
| Sandbox test console — Check VAT | `lookup_number` | Yes (`fetch` + `MTDUtils`) |
| Sandbox test console — Get obligations | `fetch_obligations` | Yes + optional `Gov-Test-Scenario` |
| Sandbox test console — Submit return | `submit_return` | Yes + optional `Gov-Test-Scenario` |
| Sandbox test console — Validation pane | `get_fraud_prevention_header_feedback` | No (JWT-only route) |

Internal obligation sync calls `fetch_hmrc_obligations` directly (not the whitelisted wrapper), after connection checks.

## Not Implemented

The following HMRC VAT routes are **not** implemented in this app or connector integration today:

| Route | Scope | Notes |
|-------|-------|-------|
| `GET .../hmrc/vat/{vrn}/returns/{period_key}` | `vat.read` | Fetch a submitted return |
| Liabilities, payments, penalties | — | Out of current product scope |

## Known Gaps

| Gap | Location | Notes |
|-----|----------|-------|
| Money decimal validation | `HMRCVATClient.submit_tax_return` | TODO: HMRC requires at most 2 decimal places; trailing zeros for boxes 6–9 not enforced |
| Declaration company param | `get_declaration_text` | `company` accepted but unused |
| Date types on whitelisted APIs | `fetch_obligations` | Dates passed as strings (`YYYY-MM-DD`); not typed as date objects |

## Related Specs

| Spec | Relationship |
|------|--------------|
| `02_mtd_connector_subscription.md` | Site credentials and JWT signing keys |
| `03_hmrc_connection.md` | OAuth, connection status, test console entry, connection gating before sync |
| `06_obligation_sync.md` | Uses `fetch_hmrc_obligations` after gating |
| `08_vat_return_submission.md` | Uses `submit_hmrc_vat_return`; declaration dialog |
| `09_fraud_prevention_headers.md` | How `Gov-*` headers are built from client + server inputs |

## Acceptance Criteria

- [ ] Obligations, submit, and check-VRN do not call HMRC directly; all go through MTD Connector.
- [ ] Obligations, submit, and check-VRN use JWT with scopes `vat.read` or `vat.submit` respectively.
- [ ] Obligations, submit, and check-VRN forward fraud-prevention `Gov-*` headers on connector requests.
- [ ] Fraud feedback uses JWT `vat.read` only; no `Gov-*` headers on the connector request.
- [ ] Inbound `Gov-Test-Scenario` is forwarded on Pattern A routes when present.
- [ ] `fetch_obligations` validates date/status rules locally before calling the connector.
- [ ] `submit_tax_return` validates required keys and types locally before calling the connector.
- [ ] Submit success maps `receiptFieldsFromHmrcResponseHeaders` and root fields into `VATReturnSubmissionReceipt`.
- [ ] Connector errors surface `message (code)` to users without exposing secrets or correlation IDs in the UI.
- [ ] Desk submit and obligation sync pass `MTDUtils.getMTDHeaders()` on `frappe.call`.
- [ ] OAuth and connection-status routes remain documented in `03_hmrc_connection.md` only.
