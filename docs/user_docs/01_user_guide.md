# Making Tax Digital — User Guide

This guide explains how to use the **Making Tax Digital** app in ERPNext to file UK VAT returns to HMRC. It assumes you are familiar with ERPNext navigation (workspaces, list views, and forms) but are new to this app.

---

## Table of Contents

1. [What this app does](#1-what-this-app-does)
2. [Before you begin](#2-before-you-begin)
3. [Making Tax Digital workspace](#3-making-tax-digital-workspace)
4. [One-time site setup: Subscribe](#4-one-time-site-setup-subscribe)
5. [Per-company setup: Company MTD Setting](#5-per-company-setup-company-mtd-setting)
6. [Configure box filters](#6-configure-box-filters)
7. [Connect to HMRC](#7-connect-to-hmrc)
8. [Sync obligations](#8-sync-obligations)
9. [Prepare a VAT return](#9-prepare-a-vat-return)
10. [Review before submitting](#10-review-before-submitting)
11. [Submit to HMRC](#11-submit-to-hmrc)
12. [After submission](#12-after-submission)
13. [Working with multiple companies](#13-working-with-multiple-companies)
14. [Return status reference](#14-return-status-reference)
15. [Checklists](#15-checklists)
16. [Support](#16-support)

---

## 1. What this app does

The Making Tax Digital app lets you:

- Subscribe your ERPNext site to the iMORPHr MTD Connector
- Connect each company’s **VAT Registration Number** to HMRC
- Map your General Ledger data to HMRC VAT return boxes
- Pull VAT obligations from HMRC into local return records
- Prepare, review, and submit VAT returns to HMRC
- Keep a submission receipt on each filed return

The typical filing journey is:

1. Subscribe the site (one time)
2. Set up each company and configure box filters
3. Connect each company to HMRC
4. Sync obligations
5. Prepare the return
6. Review the evidence
7. Submit to HMRC
8. Sync again later to see when HMRC marks the period as fulfilled

---

## 2. Before you begin

The following should already be in place before you use this app:

| Requirement | Detail |
|-------------|--------|
| App installed | The **Making Tax Digital** app is installed on your ERPNext site |
| Your role | You have the **System Manager** role |
| Company records | Each company you will file for exists in ERPNext |
| VAT Registration Number | Each company’s **VAT Registration Number** is entered in the **Tax ID** field on the **Company** document |
| Posted transactions | Sales, purchases, and other transactions are posted to the General Ledger for the periods you will file |

![Company Tax ID field showing VAT Registration Number](images/06_company_tax_id_vrn.png)

<small>*The **Tax ID** field on the Company form where you enter the company's VAT Registration Number.*</small>

The **Tax ID** field on the Company form must contain the company’s VAT Registration Number. This value is used when connecting to HMRC and when filing returns.

---

## 3. Making Tax Digital workspace

Open the **Making Tax Digital** workspace from the ERPNext desk. It provides shortcuts to the screens you will use most often:

| Shortcut | Opens |
|----------|-------|
| **VAT Return** | List of **MTD VAT Return** records (your filing periods) |
| **General Settings** | **MTD General Settings** (site subscription and sync settings) |
| **Company Setting** | **Company MTD Setting** list (per-company configuration) |

![Making Tax Digital workspace](images/01_making_tax_digital_workspace.png)

<small>*The Making Tax Digital workspace with shortcuts to **VAT Return**, **General Settings**, and **Company Setting**.*</small>

---

## 4. One-time site setup: Subscribe

Subscription is done once per ERPNext site and covers all companies you file for. Open **MTD General Settings** from the workspace.

![MTD General Settings overview](images/02_mtd_general_settings_overview.png)

<small>*The **MTD General Settings** form showing subscription and obligation sync options.*</small>

### Subscribe

1. On **MTD General Settings**, click **Subscribe**.
2. In the subscribe dialog, select a plan and enter the **quantity** — the number of distinct **VAT Registration Numbers** (companies) you need to file for.
3. Contact [support@imorphr.com](mailto:support@imorphr.com) if you need help choosing a plan.
4. Complete payment on the Stripe checkout page when redirected.
5. After payment, you are returned to **MTD General Settings**. The subscription status should show as active.

If you leave Stripe Checkout without paying (for example with the browser **Back** button), status stays **Payment in progress**. On **MTD General Settings**, click **Complete Payment** to open the same Stripe Checkout session again — you do not need to wait for the session to expire.

![Subscribe dialog](images/03_subscribe_dialog.png)

<small>*The Subscribe dialog where you select a plan and enter the quantity of VAT Registration Numbers.*</small>

**Tip:** Purchase a quantity equal to the number of different **VAT Registration Numbers** / companies you will connect to HMRC and file for.

![Active subscription status](images/04_subscription_active.png)

<small>*The **MTD General Settings** form after a successful subscription showing active subscription status.*</small>

### Billing Portal

A **Billing Portal** link appears on **MTD General Settings** whenever subscription status is known (not unsubscribed or unknown). Use it to:

- Update your payment method (especially if payment failed / past due)
- View billing history
- Cancel your plan

If payment fails, status shows as **Past Due** with an orange note to update your card via **Billing Portal**. If the subscription is **Cancelled** or **Expired**, an orange note prompts you to **Resubscribe** to restore HMRC access.

### Billing help

The **Billing help** section on **MTD General Settings** explains how cards are charged (via Stripe), how to cancel through **Billing Portal**, and where to find invoices.

![Billing Portal](images/05_billing_portal.png)

<small>*The **Stripe Billing Portal** opened from **MTD General Settings** for managing payment and subscription.*</small>

### Obligation sync settings

The **MTD VAT Return Sync** section on **MTD General Settings** controls how obligations are fetched from HMRC:

| Field | Purpose |
|-------|---------|
| **Lookback Period (Years)** | How many years back to fetch obligations when you sync (default: 2) |
| **Show Sync Warning After (Days)** | After this many days since the last successful sync, the **Sync Now** button on the VAT Return list is highlighted as a reminder (default: 1) |

You can adjust the lookback period and warning days to suit your business.

---

## 5. Per-company setup: Company MTD Setting

Each company you file for needs its own **Company MTD Setting** record.

1. From the workspace, open **Company Setting**.
2. Click **New**.
3. Select the **Company**.
4. Save the document.

![New Company MTD Setting](images/07_company_mtd_setting_new.png)

<small>*A new **Company MTD Setting** document with the **Company** field selected before save.*</small>

After saving, the **Box Setup** section appears with a table of all nine HMRC VAT boxes. Boxes that pull data from your General Ledger have an **edit** icon. Calculated boxes (Box 3 and Box 5) show a formula and cannot be edited directly.

![Company MTD Setting box table](images/08_company_mtd_setting_box_table.png)

<small>*The **Box Setup** table on **Company MTD Setting** listing all nine HMRC VAT boxes.*</small>

Repeat this step for every company you will file for.

---

## 6. Configure box filters

Before you can prepare a return, you must configure box filters.

The walkthrough below uses **Box 1** as an example. Repeat the same steps for other boxes except Box 3 and Box 5 as they will be calculated using other box values.

### Configure Box 1 (example)

1. Open the saved **Company MTD Setting** for your company.
2. In the **Box Setup** table, click the **edit** icon on the **Box 1** row.
3. The **MTD Box Setting Report** opens with the company and box pre-filled.
4. Apply filter values according to your business setup.
5. Set a **From Date** and **To Date** to preview General Ledger data for a sample period. At the time of actual return generation, this date range will be taken from the date range of HMRC obligation for which return is being prepared.
6. Review the hierarchical tree of amounts. Expand rows to drill into accounts and General Ledger entries.
7. Tick **Show Line Items** to see invoice-level detail beneath General Ledger entries.
8. When you are satisfied with the filters, click **Save Box Filter Setting**. You are returned to **Company MTD Setting**.

![MTD Box Setting Report filters](images/09_mtd_box_setting_report_filters.png)

<small>*The **MTD Box Setting Report** with filters and a sample date range for previewing General Ledger data.*</small>

![MTD Box Setting Report tree preview](images/10_mtd_box_setting_report_tree.png)

<small>*The hierarchical tree on the **MTD Box Setting Report** showing amounts broken down by account.*</small>

![Show Line Items enabled on Box Setting Report](images/11_mtd_box_setting_report_line_items.png)

<small>*The **MTD Box Setting Report** with **Show Line Items** enabled to display invoice-level detail.*</small>

![After Save Box Filter Setting](images/12_after_save_box_filter_setting.png)

<small>*The **Company MTD Setting** form after saving box filter settings for a box.*</small>

Follow the same process as Box 1 for other boxes except Box 3 and Box 5. Each box has its own filter. Configure them to match how your business records VAT in ERPNext.

---

## 7. Connect to HMRC

Each company must be connected to HMRC before you can sync obligations or submit returns.

### Before you connect

Have the following ready:

- HMRC user ID
- HMRC password
- Your second-factor authentication device, if you have two-factor authentication enabled on your HMRC account

### Connect

1. Open the saved **Company MTD Setting** for the company.
2. Check the **HMRC Connection Status** section. If the company is not yet connected, click **Connect to HMRC**.
3. You are redirected to HMRC to sign in and authorise the connection.
4. After authorisation, you are redirected back to **Company MTD Setting**. The status should show **Connected** (green).

![Connect to HMRC](images/13_hmrc_connection_not_connected.png)

<small>*The **HMRC Connection Status** section before connection, with the **Connect to HMRC** button.*</small>

![HMRC sign-in page](images/14_hmrc_oauth_login.png)

<small>*The HMRC sign-in page where you authenticate and authorise the connection.*</small>

![HMRC connection connected](images/15_hmrc_connection_connected.png)

<small>*The **HMRC Connection Status** section showing **Connected** after successful authorisation.*</small>

### Disconnect a company from HMRC

There is no disconnect button in the app. To disconnect a company and free one subscription slot, email [support@imorphr.com](mailto:support@imorphr.com).

---

## 8. Sync obligations

HMRC publishes VAT filing periods (obligations) for each connected company. Syncing pulls those obligations into local **MTD VAT Return** records.

1. From the workspace, open **VAT Return** (the **MTD VAT Return** list).
2. Click **Sync Now**.
3. The app syncs obligations for every company that has a **Company MTD Setting** record and is connected to HMRC. App will fetch obligations for the number of years configured in MTD General Settings.
4. A summary dialog shows which companies were updated.

![MTD VAT Return list with Sync Now](images/16_mtd_vat_return_list.png)

<small>*The **MTD VAT Return** list with the **Sync Now** button for fetching obligations from HMRC.*</small>

---

## 9. Prepare a VAT return

1. Open an **MTD VAT Return** with status **Open** for the company and period you want to file.
2. Confirm the period dates (**Start**, **End**, **Due**) match the obligation from HMRC.
3. Click **Prepare Return**.
4. The app queries your General Ledger using the box filters configured (with this obligation's date range) on **Company MTD Setting**, calculates all nine box totals, and stores line-level evidence.
5. When preparation completes, the status changes to **Return Prepared** and the nine box amount fields are populated.

![Open MTD VAT Return with Prepare Return](images/17_mtd_vat_return_open.png)

<small>*An **Open** **MTD VAT Return** with period dates and the **Prepare Return** button.*</small>

![Return Prepared with box amounts](images/18_mtd_vat_return_prepared.png)

<small>*A **Prepared MTD VAT Return** with all nine box amount fields populated.*</small>

If the return is already **Prepared** and you need to recalculate, click **Regenerate Return**. This deletes the previous evidence and recalculates all boxes from scratch.

You cannot prepare or regenerate a return that has already been submitted (**Sent To HMRC** or **Fulfilled**).

---

## 10. Review before submitting

**Always review your return before submitting.** Use the **MTD VAT Return Report** to inspect the evidence behind each box total.

1. On a **Return Prepared** return, click **View Return** (or **View Return** as the primary action if the return has already been submitted).
2. The **MTD VAT Return Report** opens with evidence frozen at prepare time.
3. Review all boxes, or use the **Box Number** filter to focus on a single box.
4. Expand the tree to drill into accounts and General Ledger entries.
5. Tick **Show Line Items** to see invoice-level lines beneath General Ledger entries.
6. Compare box totals and underlying transactions against your expectations.

![MTD VAT Return Report — all boxes](images/19_mtd_vat_return_report_all_boxes.png)

<small>*The **MTD VAT Return Report** showing evidence for all nine boxes.*</small>

![MTD VAT Return Report — single box](images/20_mtd_vat_return_report_single_box.png)

<small>*The **MTD VAT Return Report** filtered to a single box using the **Box Number** filter.*</small>

![MTD VAT Return Report — Show Line Items](images/21_mtd_vat_return_report_line_items.png)

<small>*The **MTD VAT Return Report** with **Show Line Items** enabled for invoice-level evidence.*</small>

You can also open the **MTD Box Setting Report** from **Company MTD Setting** at any time to preview how live General Ledger data would map to a box using your current filters. The return report, however, reflects the evidence captured when you prepared the return.

You can submit return once you are satisfied that the box totals and underlying transactions are correct.

---

## 11. Submit to HMRC

When the return status is **Return Prepared** and you have completed your review:

1. Open the **MTD VAT Return**.
2. Click **Submit to HMRC**.
3. When submission succeeds, the status changes to **Sent To HMRC**.

Remember: submitting the return to HMRC is **filing only**. You must pay any VAT due to HMRC through your usual payment channels.

---

## 12. After submission

### Status changes

| When | Status |
|------|--------|
| Immediately after successful submission | **Sent To HMRC** |
| After a later obligation sync, when HMRC marks the period complete | **Fulfilled** |

Run **Sync Now** on the **MTD VAT Return** list periodically after filing to pick up status updates from HMRC.

### Submission Receipt

After submission, the **Submission Receipt** section appears on the **MTD VAT Return** form. This confirms that HMRC accepted your return.

![Submission Receipt section on MTD VAT Return](images/22_mtd_vat_return_submission_receipt.png)

<small>*The **Submission Receipt** section on a submitted **MTD VAT Return** confirming HMRC acceptance.*</small>

Once submitted, you can only **View Return** — you cannot prepare, regenerate, or submit again for the same period.

---

## 13. Working with multiple companies

| Aspect | How it works |
|--------|--------------|
| Subscription | One **MTD General Settings** record and one subscription for the entire site |
| Per company | One **Company MTD Setting**, box filter configuration, and HMRC connection per company |
| Obligation sync | **Sync Now** processes every company that has a **Company MTD Setting** record |
| Subscription quantity | Should match the number of **VAT Registration Numbers** you will connect and file for |

Set up each company independently: create **Company MTD Setting**, configure box filters, connect to HMRC, then sync and file returns per company.

---

## 14. Return status reference

| Status | Meaning | What you can do |
|--------|---------|-----------------|
| **Open** | Obligation synced from HMRC; return not yet prepared | **Prepare Return** |
| **Return Prepared** | Box totals calculated from General Ledger; evidence stored | **Regenerate Return**, **Submit to HMRC**, **View Return** |
| **Sent To HMRC** | Return submitted to HMRC; receipt stored | **View Return** only |
| **Fulfilled** | HMRC has marked the obligation as fulfilled | **View Return** only |

---

## 15. Checklists

### First-time setup

- [ ] Confirm you have the **System Manager** role
- [ ] Enter each company’s **VAT Registration Number** in the **Tax ID** field on the **Company** document
- [ ] Subscribe on **MTD General Settings** (quantity = number of companies / VAT Registration Numbers)
- [ ] Create a **Company MTD Setting** for each company
- [ ] Configure box filters for each company
- [ ] **Connect to HMRC** for each company
- [ ] Run **Sync Now** on the **MTD VAT Return** list

### Per-return filing

- [ ] Post all transactions for the return period in ERPNext
- [ ] Run **Sync Now** to ensure the latest obligation is present
- [ ] Open the correct **MTD VAT Return** for the company and period
- [ ] Click **Prepare Return**
- [ ] Review totals and evidence using **View Return** (**MTD VAT Return Report**)
- [ ] Use **Show Line Items** to verify invoice-level detail where needed
- [ ] Click **Submit to HMRC**
- [ ] Confirm status is **Sent To HMRC** and the **Submission Receipt** section is visible
- [ ] Arrange VAT payment to HMRC separately if amount is due
- [ ] Run **Sync Now** later to check for **Fulfilled** status

---

## 16. Support

For help with subscription plans, increasing the number of VAT Registration Numbers on your plan, or disconnecting a company from HMRC, contact [support@imorphr.com](mailto:support@imorphr.com) or visit [www.imorphr.com](https://www.imorphr.com).

---

*Making Tax Digital — User Guide*
