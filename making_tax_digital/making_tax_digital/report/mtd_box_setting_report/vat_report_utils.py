import copy

import frappe
from frappe import _
from frappe.query_builder import Criterion
from frappe.utils.data import flt

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    AmountCalculationDirection,
    BoxKeyEnum,
    get_box_keys_of_type_fetch,
    get_box_label_with_box_number,
    get_box_number,
    get_box_metadata
)
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.company_mtd_setting import CompanyMTDSetting

def get_columns_for_box_setting_report(filter):
    return get_columns(filter)

def get_columns_for_vat_return_report(filter):
    return get_columns(filter)

def get_columns(filter):
    columns = [
        {
            "label": _("Box Key"),
            "fieldname": "box_key",
            "fieldtype": "Data",
            "width": 230,
            "hidden": True
        },
        {
            "label": _("Box"),
            "fieldname": "box_number",
            "fieldtype": "Data",
            "width": 80
        },
        {
            "label": _("Description"),
            "fieldname": "box_description",
            "fieldtype": "Data",
            "width": 250
        },
        {
            "label": _("GL Entry"),
            "fieldname": "gl_entry",
            "fieldtype": "Link",
            "options": "GL Entry",
            "width": 200
        },
        {
            "label": _("Posting Date"),
            "fieldname": "posting_date",
            "fieldtype": "Date",
            "width": 130
        },
        {
            "label": _("Account Type"),
            "fieldname": "account_type",
            "fieldtype": "Data",
            "width": 120,
        },
        {
            "label": _("Root Type"),
            "fieldname": "root_type",
            "fieldtype": "Data",
            "width": 100,
        },
        {
            "label": _("Account"),
            "fieldname": "account",
            "fieldtype": "Link",
            "options": "Account",
            "width": 200,
        },
        {
            "label": _("Debit"),
            "fieldname": "debit",
            "fieldtype": "Float",
            "width": 130,
        },
        {
            "label": _("Credit"),
            "fieldname": "credit",
            "fieldtype": "Float",
            "width": 130,
        },
        {
            "label": _("GL Entry Amount"),
            "fieldname": "gl_entry_amount",
            "fieldtype": "Float",
            "width": 130,
        },
        {
            "label": _("Company"),
            "fieldname": "company",
            "fieldtype": "Link",
            "options": "Company",
            "width": 180,
        },
        {
            "label": _("Voucher Type"),
            "fieldname": "voucher_type",
            "fieldtype": "Data",
            "width": 150,
        },
        {
            "label": _("Voucher Subtype"),
            "fieldname": "voucher_subtype",
            "fieldtype": "Small Text",
            "width": 150,
        },
        {
            "label": _("Voucher No"),
            "fieldname": "voucher_no",
            "fieldtype": "Dynamic Link",
            "options": "voucher_type",
            "width": 200,
        },
        {
            "label": _("Taxes And Charges Template"),
            "fieldname": "taxes_and_charges",
            "fieldtype": "Dynamic Link",
            "options": "taxes_and_charges_template_type",
            "width": 200,
        },
        {
            "label": _("Taxes And Charges Template Type"),
            "fieldname": "taxes_and_charges_template_type",
            "fieldtype": "Data",
            "width": 200,
        },
        {
            "label": _("Tax Category"),
            "fieldname": "tax_category",
            "fieldtype": "Data",
            "width": 130,
        },
        {
            "label": _("Item Code"),
            "fieldname": "item_code",
            "fieldtype": "Link",
            "options": "Item",
            "width": 150,
        },
        {
            "label": _("Item Name"),
            "fieldname": "item_name",
            "fieldtype": "Data",
            "width": 180,
        },
        {
            "label": _("Quantity"),
            "fieldname": "qty",
            "fieldtype": "Float",
            "width": 100,
        },
        {
            "label": _("Rate"),
            "fieldname": "rate",
            "fieldtype": "Float",
            "width": 100,
        },
        {
            "label": _("Amount"),
            "fieldname": "amount",
            "fieldtype": "Float",
            "width": 130,
        },
        {
            "label": _("Item Tax Template"),
            "fieldname": "item_tax_template",
            "fieldtype": "Link",
            "options": "Item Tax Template",
            "width": 200,
        },
        {
            "label": _("Tax Rate"),
            "fieldname": "tax_rate",
            "fieldtype": "Float",
            "width": 100,
        },
        {
            "label": _("Tax Amount"),
            "fieldname": "tax_amount",
            "fieldtype": "Float",
            "width": 130,
        }
    ]
    return columns

def get_vat_return_entries_and_summary_for_box(company, box, box_setting, from_date, to_date):
    boxes = get_box_keys_of_type_fetch()
    if box not in boxes:
        frappe.throw(_("Invalid box: {0}").format(box))
    if not box_setting:
        frappe.throw(_("Box setting not found for box: {0}").format(box))

    filter = copy.deepcopy(box_setting.get("filter"))
    filter.update({
        "company": company,
        "from_date": from_date,
        "to_date": to_date
    })
    box_data = get_data(box, filter)
    box_summary = get_summary(box, box_data)
    return {"data": box_data, "summary": box_summary}

def get_box_filter_settings(company):
    if not company:
        return None

    doc = frappe.get_doc("Company MTD Setting", company)
    doc.validate()
    doc.ensure_filter_exists_for_each_box()
    return doc.get_box_settings_as_dictionary()

def get_data(box, filters):
    if not filters or not filters.get("company") or not box:
        return None
    amount_calculation_direction = get_box_metadata().get(box)["amount_calculation_direction"]
    data = get_gl_entries_and_child_invoice_items_with_tax_using_tax_template_rate(filters, amount_calculation_direction)
    add_box_number(data, box)
    return data

def get_summary(box_key, data):
    total = calculate_total(data)
    box_label = get_box_label_with_box_number(box_key) if box_key else None
    return {
            "label": f"{box_label}",
            "value": total,
            "datatype": "Currency",
             "currency": "GBP"
        }

def get_total_vat_due_box3_summary(summary):
    box_1_summary = summary.get(BoxKeyEnum.VAT_DUE_SALES.value)
    box_2_summary = summary.get(BoxKeyEnum.VAT_DUE_ACQUISITIONS.value)
    total = box_1_summary.get("value", 0.0) + box_2_summary.get("value", 0.0)
    return {
            "label": f"{BoxKeyEnum.TOTAL_VAT_DUE.value}",
            "value": total,
            "datatype": "Currency",
             "currency": "GBP"
        }	
    
#TODO: Need to check this calculation and get more understanding about nature of positive and negative amounts
def get_net_vat_due_box5_summary(summary):
    box_3_summary = summary.get(BoxKeyEnum.TOTAL_VAT_DUE.value)
    box_4_summary = summary.get(BoxKeyEnum.VAT_RECLAIMED_CURR_PERIOD.value)
    total = abs(box_3_summary.get("value", 0.0) - box_4_summary.get("value", 0.0))		#TODO: Is this correct? Should it be box_3 - box_4?
    return {
            "label": f"{BoxKeyEnum.NET_VAT_DUE.value}",
            "value": total,
            "datatype": "Currency",
             "currency": "GBP"
        }

# This method populate item level tax by taking rate from item level or invoice level tax template rate.
# Item level tax template rate is given precedence over invoice level tax template rate.
def get_gl_entries_and_child_invoice_items_with_tax_using_tax_template_rate(filters, amount_calculation_direction: AmountCalculationDirection):
    # ⚠️ PERFORMANCE / ACCURACY / TESTING NOTES:
    # 1. Potential Row Multiplication:
    #    If an invoice has multiple items and multiple tax rows (matching same account_head),
    #    this LEFT JOIN setup may create Cartesian-like combinations (e.g., 3 items × 2 taxes = 6 rows).
    
    # 2. Filtering to Sales/Purchase Invoices:
    #    GL Entries may include other voucher types (e.g., Journal Entry, Payment Entry).
    #    To restrict the scope of this report, it's recommended to add:
    #    "AND gle.voucher_type IN ('Sales Invoice', 'Purchase Invoice')"
    #    to ensure joins and fields don't unexpectedly return NULL or unrelated data

    # 3. Take care of cancelled entries. iscancelled flag?

    # 4. Need to check scenario of multi currency where transaction currency is different than UK GBP currency.

    # 5. Need to check scenario with Discount

    # 6. Need to check scenario with Tax template chekboxes - "Is this Tax included in Basic Rate?, Considered In Paid Amount"

    if not amount_calculation_direction:
        frappe.throw(_("Amount Calculation Direction is required."))
        
    query = f"""
        SELECT
            gle.name as gl_entry,
            gle.posting_date as posting_date,
            acc.account_type as account_type,
            acc.root_type as root_type,
            gle.account as account,
            gle.debit as debit,
            gle.credit as credit,
            gle.company as company,
            gle.voucher_type as voucher_type,
            gle.voucher_subtype as voucher_subtype,
            gle.voucher_no as voucher_no,
            COALESCE(salinvo.taxes_and_charges, purinvo.taxes_and_charges) as taxes_and_charges,
            COALESCE(salinvo.tax_category, purinvo.tax_category) as tax_category,

            -- Item Details
            COALESCE(salinvoitem.item_code, purinvoitem.item_code) as item_code,
            COALESCE(salinvoitem.item_name, purinvoitem.item_name) as item_name,
            COALESCE(salinvoitem.qty, purinvoitem.qty) as qty,
            COALESCE(salinvoitem.rate, purinvoitem.rate) as rate,
            COALESCE(salinvoitem.amount, purinvoitem.amount) as amount,
            COALESCE(salinvoitem.item_tax_template, purinvoitem.item_tax_template) as item_tax_template,

            -- Tax Rates
            COALESCE(saltaxtempltdetail.rate, purtaxtempltdetail.rate) as invoice_level_tax_rate,
            itmtaxtempltdetail.tax_rate as item_level_tax_rate

        FROM `tabGL Entry` gle
        INNER JOIN `tabAccount` acc ON gle.account = acc.name

        -- Sales Invoice Related Joins
        LEFT JOIN `tabSales Invoice`  salinvo ON gle.voucher_type = 'Sales Invoice' AND gle.voucher_no = salinvo.name
        LEFT JOIN `tabSales Invoice Item` salinvoitem ON salinvoitem.parent = salinvo.name AND salinvoitem.parentfield = 'items' AND salinvoitem.parenttype = 'Sales Invoice'
        LEFT JOIN `tabSales Taxes and Charges Template` saltaxtemplt ON salinvo.taxes_and_charges = saltaxtemplt.name
        LEFT JOIN `tabSales Taxes and Charges` saltaxtempltdetail ON saltaxtempltdetail.parent = saltaxtemplt.name AND saltaxtempltdetail.account_head = gle.account AND saltaxtempltdetail.parentfield = 'taxes' AND saltaxtempltdetail.parenttype = 'Sales Taxes and Charges Template'

        -- Purchase Invoice Related Joins
        LEFT JOIN `tabPurchase Invoice` purinvo ON gle.voucher_type = 'Purchase Invoice' AND gle.voucher_no = purinvo.name
        LEFT JOIN `tabPurchase Invoice Item` purinvoitem ON purinvoitem.parent = purinvo.name AND purinvoitem.parentfield = 'items' AND purinvoitem.parenttype = 'Purchase Invoice'
        LEFT JOIN `tabPurchase Taxes and Charges Template` purtaxtemplt ON purinvo.taxes_and_charges = purtaxtemplt.name
        LEFT JOIN `tabPurchase Taxes and Charges` purtaxtempltdetail ON purtaxtempltdetail.parent = purtaxtemplt.name AND purtaxtempltdetail.account_head = gle.account AND purtaxtempltdetail.parentfield = 'taxes' AND purtaxtempltdetail.parenttype = 'Purchase Taxes and Charges Template'

        -- Item Tax Template (common for both types)
        LEFT JOIN `tabItem Tax Template` itmtaxtemplt ON itmtaxtemplt.name = COALESCE(salinvoitem.item_tax_template, purinvoitem.item_tax_template)
        LEFT JOIN `tabItem Tax Template Detail` itmtaxtempltdetail ON itmtaxtempltdetail.parent = itmtaxtemplt.name AND itmtaxtempltdetail.tax_type = gle.account AND itmtaxtempltdetail.parentfield = 'taxes' AND itmtaxtempltdetail.parenttype = 'Item Tax Template'


        WHERE 
            gle.company=%(company)s  AND gle.is_cancelled = 0 {get_conditions(filters)}

        ORDER BY
            gle.posting_date,
            gle.name
        """
    
    data = frappe.db.sql(query, filters, as_dict=True)
    process_rows(data, amount_calculation_direction)
    return data

def process_rows(data, amount_calculation_direction: AmountCalculationDirection):
    for row in data:
        populate_gl_entry_amount(row, amount_calculation_direction)
        populate_item_level_tax_rate_and_tax_amount_for_row(row)
        populate_taxes_and_charges_template_type_for_row(row)

def populate_gl_entry_amount(row, amount_calculation_direction: AmountCalculationDirection):
    if amount_calculation_direction == "CREDIT_MINUS_DEBIT":
        row["gl_entry_amount"] = flt(row.get("credit", 0.0)) - flt(row.get("debit", 0.0))
    elif amount_calculation_direction == "DEBIT_MINUS_CREDIT":
        row["gl_entry_amount"] = flt(row.get("debit", 0.0)) - flt(row.get("credit", 0.0))
        
def populate_item_level_tax_rate_and_tax_amount_for_row(row):
    row["tax_rate"] = None
    row["tax_amount"] = None

    try:
        tax_rate = None
        if row.get("item_level_tax_rate") is not None:				# Give first priority to item level tax rate
            tax_rate = row.get("item_level_tax_rate")
        elif row.get("invoice_level_tax_rate") is not None:
            tax_rate = row.get("invoice_level_tax_rate")

        row["tax_rate"] = tax_rate

        if tax_rate is not None:
            tax_amount = flt(row.get("amount")) * (flt(tax_rate) / 100.0) if row.get("amount") else None
            tax_amount = flt(tax_amount, 2)  # Rounding to 2 decimal places
            row["tax_amount"] = tax_amount
    except Exception as e:
        get_logger().error("Error while calculating tax for gl entry: {0}, vaoucher no: {1}\nError: {2}".format(row.get("gl_entry"), row.get("voucher_no"), frappe.get_traceback()))

def populate_taxes_and_charges_template_type_for_row(row):
    if not row["taxes_and_charges"]:
        return
    
    if row["voucher_type"] == "Purchase Invoice":
        row["taxes_and_charges_template_type"] = "Purchase Taxes and Charges Template"
    elif row["voucher_type"] == "Sales Invoice":
        row["taxes_and_charges_template_type"] = "Sales Taxes and Charges Template"

def get_conditions(filters):
    conditions = []

    if filters.get("account_type"):
        conditions.append("acc.account_type LIKE CONCAT('%%', %(account_type)s, '%%')")

    if filters.get("account"):
        filters["account"] = get_accounts_with_children(filters.get("account"))
        if filters.get("account"):
            conditions.append("gle.account in %(account)s")

    if filters.get("voucher_type"):
        conditions.append("gle.voucher_type LIKE CONCAT('%%', %(voucher_type)s, '%%')")

    if filters.get("taxes_and_charges"):
        conditions.append("(salinvo.taxes_and_charges LIKE CONCAT('%%', %(taxes_and_charges)s, '%%')) OR (purinvo.taxes_and_charges LIKE CONCAT('%%', %(taxes_and_charges)s, '%%'))")

    if filters.get("tax_category"):
        conditions.append("(salinvo.tax_category LIKE CONCAT('%%', %(tax_category)s, '%%')) OR (purinvo.tax_category LIKE CONCAT('%%', %(tax_category)s, '%%'))")
    
    if filters.get("from_date"):
        conditions.append("gle.posting_date >= %(from_date)s")
    
    if filters.get("to_date"):
        conditions.append("gle.posting_date <= %(to_date)s")

    conditionStr = "and {}".format(" and ".join(conditions)) if conditions else ""
    return conditionStr

def get_accounts_with_children(accounts):
    if not isinstance(accounts, list):
        accounts = [d.strip() for d in accounts.strip().split(",") if d]

    if not accounts:
        return

    doctype = frappe.qb.DocType("Account")
    accounts_data = (
        frappe.qb.from_(doctype)
        .select(doctype.lft, doctype.rgt)
        .where(doctype.name.isin(accounts))
        .run(as_dict=True)
    )

    conditions = []
    for account in accounts_data:
        conditions.append((doctype.lft >= account.lft) & (doctype.rgt <= account.rgt))

    return frappe.qb.from_(doctype).select(doctype.name).where(Criterion.any(conditions)).run(pluck=True)

def add_box_number(data, box):
    box_description = get_box_label_with_box_number(box)
    box_number = get_box_number(box)
    for row in data:
        row["box_key"] = box
        row["box_number"] = box_number
        row["box_description"] = box_description
    return data

def calculate_total(data):
    seen_gl_entries = set()
    total = 0.0
    if data:
        for row in data:
            gl_entry_id = row.get("gl_entry")
            if gl_entry_id not in seen_gl_entries:
                seen_gl_entries.add(gl_entry_id)
                total += row.get("gl_entry_amount")

    total = flt(total, 2)  # Using flt at the end to do rounding only once at the end
    return total

def get_logger():
    return frappe.logger("mtd_vat_report")