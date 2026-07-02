# VAT Return Submission

## Purpose

After a VAT return is prepared locally, the user submits it to HMRC via the **iMORPHr MTD Connector**. **Submit to HMRC** sends the nine-box finalised payload, persists the submission receipt for audit, sets status to **Sent To HMRC**, and submits the Frappe document.

This spec covers:

- Status guards and submit lifecycle
- Legal declaration gating in the desk UI
- Payload assembly from prepared return fields
- Local validation before the connector call
- Receipt persistence on the MTD VAT Return document
- Frappe document submission (`before_submit` guard)
- Form UX and error behaviour

Connector HTTP contract, JWT scope, and fraud headers are specified in `04_hmrc_vat_api_proxy.md`. Return preparation is specified in `07_vat_return_preparation.md`. The transition to **Fulfilled** after HMRC accepts the obligation is specified in `06_obligation_sync.md`.

## Scope

| In scope | Out of scope |
|----------|--------------|
| `send_vat_return_to_hmrc` orchestration | Connector HTTP contract, JWT, fraud headers (`04_hmrc_vat_api_proxy.md`) |
| Declaration dialog and `get_declaration_text` | Fraud header field catalogue (`09_fraud_prevention_headers.md`) |
| Payload build from prepared return fields | Return preparation (`07_vat_return_preparation.md`) |
| Receipt field mapping (`_update_submission_receipt`) | HMRC OAuth / connection UI (`03_hmrc_connection.md`) |
| Form UX: Submit to HMRC, receipt section | Sandbox test console submit tab (`04`) |
| `before_submit` guard on MTD VAT Return | Site subscription (`02_mtd_connector_subscription.md`) |
| Connector error surfacing (summary) | Amendment/correction after submission |

**Out of scope:** Amendment or correction after submission; idempotent retry; fetching a previously submitted return from HMRC (not implemented per spec `04`).

## Prerequisites

1. Return status is **Return Prepared** (see `07_vat_return_preparation.md`).
2. `period_key` and all nine box amount fields are populated on the return.
3. Company VRN is set on `Company.tax_id`.
4. Site connector configuration is complete (see `02_mtd_connector_subscription.md`).
5. HMRC is connected for the company — enforced by the connector at call time. There is no explicit connection pre-check in `send_vat_return_to_hmrc` (unlike obligation sync, which calls `assert_hmrc_connection_ready_for_obligation_sync` first).

## Architecture

```mermaid
sequenceDiagram
    participant User
    participant Form as MTDVATReturnForm
    participant Decl as get_declaration_text
    participant API as api.send_vat_return_to_hmrc
    participant Doc as MTDVATReturn
    participant Client as HMRCVATClient
    participant Conn as submit_hmrc_vat_return
    participant MTDC as MTDConnector

    User->>Form: Submit to HMRC
    Form->>Decl: fetch declaration text
    Decl-->>Form: business + agent text
    User->>Form: Confirm Yes
    Form->>API: send_vat_return_to_hmrc + MTDHeaders
    API->>Doc: send_vat_return_to_hmrc()
    Doc->>Doc: build payload finalised=true
    Doc->>Client: submit_tax_return(data)
    Client->>Client: validate keys and types
    Client->>Conn: POST returns
    Conn->>MTDC: JWT vat.submit + Gov headers
    MTDC-->>Conn: enriched success JSON
    Conn-->>Client: response
    Client->>Client: parse_submit_vat_return_receipt
    Client-->>Doc: VATReturnSubmissionReceipt
    Doc->>Doc: update receipt fields, status Sent To HMRC
    Doc->>Doc: submit docstatus=1
    Doc-->>Form: reload
```

The form passes `MTDUtils.getMTDHeaders()` on `frappe.call` so fraud-prevention headers are available when the connector request is built server-side (see `04_hmrc_vat_api_proxy.md`).

## Status Guards and Lifecycle

| Status | Submit allowed? | UI |
|--------|-----------------|-----|
| Open | No — throw | Primary **Prepare Return** |
| Return Prepared | Yes | Primary **Submit to HMRC** |
| Sent To HMRC | No — already submitted | Primary **View Return** |
| Fulfilled | No | Primary **View Return** |

### Post-submit state

| Change | Value |
|--------|-------|
| Local status | **Sent To HMRC** |
| `docstatus` | `1` (submitted) |
| **Fulfilled** | Set later when obligation sync sees HMRC status `F` (see `06_obligation_sync.md`) |

Re-prepare and re-submit are blocked by prepare and submit guards once the return is Sent To HMRC or Fulfilled.

### `before_submit` guard

The MTD VAT Return DocType is submittable (`is_submittable: 1`), but the standard Frappe **Submit** action cannot be used directly. `before_submit` throws unless status is already **Sent To HMRC**:

> While submitting return it should be sent to HMRC too. Use send_vat_return_to_hmrc api to send the return to HMRC and submit it.

Only the `send_vat_return_to_hmrc` path may submit the document: it calls HMRC first, sets status to Sent To HMRC, then calls `self.submit()`.

## Submit Orchestration

Entry point: `send_vat_return_to_hmrc` (whitelisted API) → `MTDVATReturn.send_vat_return_to_hmrc()`.

### Step-by-step flow

1. **Validate status** — must be Return Prepared; else throw.
2. **Build payload** from document fields:

| Payload key | Document field |
|-------------|----------------|
| `periodKey` | `period_key` |
| `vatDueSales` | `vat_due_sales` |
| `vatDueAcquisitions` | `vat_due_acquisitions` |
| `totalVatDue` | `total_vat_due` |
| `vatReclaimedCurrPeriod` | `vat_reclaimed_curr_period` |
| `netVatDue` | `net_vat_due` |
| `totalValueSalesExVAT` | `total_value_sales_ex_vat` |
| `totalValuePurchasesExVAT` | `total_value_purchases_ex_vat` |
| `totalValueGoodsSuppliedExVAT` | `total_value_goods_supplied_ex_vat` |
| `totalAcquisitionsExVAT` | `total_acquisitions_ex_vat` |
| `finalised` | `True` (always) |

3. **`HMRCVATClient(self.company).submit_tax_return(data)`** — local validation then connector call.
4. **`_update_submission_receipt(submission_receipt)`** — map receipt onto document fields.
5. **`self.status = Sent To HMRC`**
6. **`self.submit()`** — Frappe document submission.

### Failure behaviour

On connector or validation failure:

- Exception propagates to the UI.
- Status remains **Return Prepared**.
- `docstatus` stays `0`.
- Receipt fields are not set.

## Payload Validation

`HMRCVATClient.submit_tax_return` validates before calling the connector:

| Key | Expected type |
|-----|---------------|
| `periodKey` | `str` |
| `vatDueSales`, `vatDueAcquisitions`, `totalVatDue`, `vatReclaimedCurrPeriod`, `netVatDue` | `int` or `float` |
| `totalValueSalesExVAT`, `totalValuePurchasesExVAT`, `totalValueGoodsSuppliedExVAT`, `totalAcquisitionsExVAT` | `int` or `float` |
| `finalised` | `bool` |

| Validation failure | Exception |
|--------------------|-----------|
| Missing required key | `ValueError` |
| Wrong type | `TypeError` |

The connector is **not** called if local validation fails.

Full payload schema and connector route: `POST /api/v1/hmrc/vat/{vrn}/returns`, JWT scope `vat.submit` — see `04_hmrc_vat_api_proxy.md`.

## Receipt Persistence

### Success response (connector-enriched JSON)

| Location | Fields |
|----------|--------|
| Root HMRC body | `processingDate`, `paymentIndicator`, `formBundleNumber`, `chargeRefNumber` |
| `receiptFieldsFromHmrcResponseHeaders` | `receiptId`, `receiptTimestamp`, `correlationId` (empty string when HMRC did not return a header) |

### Field mapping

`parse_submit_vat_return_receipt` → `_update_submission_receipt`:

| Document field | Source |
|----------------|--------|
| `submission_receipt_json` | Full connector JSON (`frappe.as_json`) |
| `correlation_id` | `receiptFieldsFromHmrcResponseHeaders.correlationId` |
| `receipt_id` | `receiptFieldsFromHmrcResponseHeaders.receiptId` |
| `receipt_timestamp` | `receiptFieldsFromHmrcResponseHeaders.receiptTimestamp` |
| `processing_date` | Root `processingDate` |
| `form_bundle_number` | Root `formBundleNumber` |
| `payment_indicator` | Root `paymentIndicator` |
| `charge_ref_number` | Root `chargeRefNumber` |

All receipt fields are read-only on the form. The **Submission Receipt** section (`submission_receipt_section`) is visible when status is Sent To HMRC or Fulfilled.

## Declaration Gating

Before submit, the form requires legal declaration confirmation.

### Flow

1. User clicks **Submit to HMRC**.
2. `get_declaration_text(company)` fetches static declaration text (no connector call).
3. **Confirm** dialog displays taxpayer and agent declarations.
4. **Yes** (secondary action) proceeds; **No** (primary action) cancels.
5. On confirmation: `MTDUtils.getMTDHeaders()` then `frappe.call` to `api.send_vat_return_to_hmrc`.

### Declaration content

| Section | Header | Purpose |
|---------|--------|---------|
| Business | "Declaration for Business" | Taxpayer confirms information is true and complete |
| Agent | "Declaration for Agent" | Agent confirms client received and approved the return |

The `company` parameter on `get_declaration_text` is accepted but **not used** today (static text for all companies).

### Submit UX

- Screen frozen with message "Submitting VAT Return to HMRC..."
- Primary button disabled during call
- Success: msgprint "VAT Return submitted to HMRC." and `frm.reload_doc()`

## Whitelisted APIs

| Method | Module | Args | Notes |
|--------|--------|------|-------|
| `send_vat_return_to_hmrc` | `making_tax_digital.making_tax_digital.doctype.mtd_vat_return.api` | `return_name` | Production submit path |
| `get_declaration_text` | `making_tax_digital.api.mtd.vat` | `company` | Declaration dialog only |
| `submit_return` | `making_tax_digital.api.mtd.vat` | `company_name`, `return_data` | Sandbox test console; same client validation |

Fraud headers from the client are required for production submit (see `04`).

## Error Handling

Summary — full detail in `04_hmrc_vat_api_proxy.md`:

| Behaviour | Detail |
|-----------|--------|
| Connector non-2xx | `frappe.throw` via `MTDConnectorErrorParser` |
| User message | Mapped title + multi-line message (HMRC errors, validation fields, retry hint) |
| Common failure | `hmrc.not_connected` — status unchanged; user can retry after connecting |
| Correlation ID | Logged server-side; not shown to user |

On failure, the return remains in **Return Prepared** state with no receipt data.

## Post-Submit Behaviour

| Aspect | Behaviour |
|--------|-----------|
| Document | `docstatus = 1`; Cancel button hidden (`hide_standard_actions_if_submitted`) |
| Prepare | Blocked — status is Sent To HMRC |
| Re-submit | No submit action in UI |
| Evidence | `MTD VAT Return Entry` rows retained |
| Box snapshot | Frozen `box_settings_json` / `box_settings_html` unchanged |
| View Return | MTD VAT Return Report drill-down still available (spec `10`) |
| Headline | "This VAT Return has already been submitted to HMRC." |

## Edge Cases

| Scenario | Behaviour |
|----------|-----------|
| Status not Return Prepared | Throw before connector call |
| Connector error mid-submit | No receipt; status Return Prepared; `docstatus` 0 |
| Missing receipt headers in response | Empty strings in `correlation_id`, `receipt_id`, `receipt_timestamp` |
| HMRC marks obligation fulfilled on later sync | Status may move to Fulfilled (spec `06`); receipt section remains visible |
| Manual Frappe Submit without HMRC send | Blocked by `before_submit` |
| User cancels declaration | Submit aborted; no API call |

## Known Gaps

| Gap | Notes |
|-----|-------|
| Money decimal formatting | TODO in `submit_tax_return` — HMRC requires at most 2 decimal places; boxes 6–9 whole-number rules not enforced at validation |
| Amendment after submit | Not supported |
| Idempotent retry | Not implemented |
| `get_declaration_text(company)` | Company parameter unused |
| No explicit connection pre-check | Relies on connector `hmrc.not_connected` error at submit time |
| Fetch submitted return from HMRC | `GET .../returns/{period_key}` not implemented (spec `04`) |

## Related Specs

| Spec | Relationship |
|------|--------------|
| `04_hmrc_vat_api_proxy.md` | Connector submit route, validation, error envelope |
| `06_obligation_sync.md` | Fulfilled status after HMRC accepts obligation |
| `07_vat_return_preparation.md` | Return Prepared prerequisite and box amounts |
| `09_fraud_prevention_headers.md` | `MTDUtils.getMTDHeaders()` on submit call |
| `10_reporting_and_evidence.md` | View Return after submit |

## Acceptance Criteria

- [ ] Submit blocked when status is not Return Prepared.
- [ ] Payload includes all required keys and `finalised: true`.
- [ ] Local validation prevents connector call on missing keys or wrong types.
- [ ] Successful submit sets status Sent To HMRC and `docstatus = 1`.
- [ ] Receipt fields populated from enriched connector JSON.
- [ ] `submission_receipt_json` stores full connector response including `receiptFieldsFromHmrcResponseHeaders`.
- [ ] Connector failure leaves status Return Prepared and receipt empty.
- [ ] Declaration dialog required before submit; cancel aborts.
- [ ] Form passes `MTDUtils.getMTDHeaders()` on submit call.
- [ ] `before_submit` prevents manual document submit without HMRC send.
- [ ] Submitted return cannot be re-prepared via standard actions.
- [ ] Receipt section visible for Sent To HMRC and Fulfilled.
