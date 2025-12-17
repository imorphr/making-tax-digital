from frappe import _
import frappe
from frappe.query_builder import Criterion
import copy

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    AmountCalculationDirection,
    get_box_label_with_box_number,
    get_box_metadata, get_box_number
)
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.company_mtd_setting import CompanyMTDSetting
from making_tax_digital.report_utils.vat.amount_calculator import (
    populate_gl_entry_amount,
    populate_item_level_tax_rate_and_tax_amount_for_row
)


def get_vat_report_columns(filters):
    """
    Define column configuration for the VAT report.

    Includes metadata fields for hierarchical grouping and financial fields for debit/credit/tax info.
    Certain columns like 'entity_name' and 'record_type' are not fetched from DB but computed during processing.

    :param filters: Dictionary of user-supplied filters.
    :return: List of column dicts.
    """
    columns = [
        {
            # This column is used to prepare tree view for the report.
            # So database query will not return this field. Group helper will populate it.
            "label": _("Entity Name"),
            "fieldname": "entity_name",
            "fieldtype": "Data",
            "width": 330,
        },
        {
            # This column is used to prepare tree view for the report.
            # So database query will not return this field. Group helper will populate it.
            "label": _("Parent Entity Name"),
            "fieldname": "parent_entity_name",
            "fieldtype": "Data",
            "width": 230,
            "hidden": True
        },
        {
            # Database query will not return this field. Group helper will populate it.
            "label": _("Record Type"),
            "fieldname": "record_type",
            "fieldtype": "Data",
            "width": 100,
            "hidden": True
        },
        {
            # Database query will not return this field. Group helper will populate it.
            "label": _("Indent"),
            "fieldname": "indent",
            "fieldtype": "Float",
            "width": 20,
            "hidden": True
        },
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
            "width": 80,
            "hidden": True
        },
        {
            "label": _("Description"),
            "fieldname": "box_description",
            "fieldtype": "Data",
            "width": 250,
            "hidden": True
        },
        {
            "label": _("Account"),
            "fieldname": "account",
            "fieldtype": "Link",
            "options": "Account",
            "width": 200,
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
            "label": _("Amount"),
            "fieldname": "amount",
            "fieldtype": "Float",
            "width": 130,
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
        }
    ]

    item_level_columns = [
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
            "label": _("Item Amount"),
            "fieldname": "item_amount",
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

    if filters.get("show_line_items") == 1:
        columns.extend(item_level_columns)
    return columns

def get_data_using_box_setting_filter(company, box_key, from_date, to_date):
    all_box_settings = CompanyMTDSetting.get_box_filter_settings(company)
    box_setting = all_box_settings.get(box_key)
    if not box_setting:
        frappe.throw(_("Box setting not found for company: {0} box: {1}").format(company, box_key))

    filter = copy.deepcopy(box_setting.get("filter")) if box_setting.get("filter") else {}
    if not filter:
        # Method CompanyMTDSetting.get_box_filter_settings is checking that filter
        # should be present for all mandatory boxes but for non mandatory boxes
        # it is possible that filter is not configured. So in that case when filter
        # is not defined return empty list as data for that box.
        return []
    
    filter.update({
        "company": company,
        "from_date": from_date,
        "to_date": to_date
    })
    
    data = get_data(box_key, filter)
    return data
    
def get_data(box_key, filters):
    """
    Get processed GL Entry data with related invoice items and taxes for a specific VAT box.

    :param box: VAT box key.
    :param filters: Dictionary containing user filters such as company, date range.
    :return: List of processed rows (as dicts) or None if inputs are invalid.
    """
    if not filters or not filters.get("company") or not box_key:
        return None
    amount_calculation_direction = get_box_metadata().get(
        box_key)["amount_calculation_direction"]
    data = get_gl_entries_and_child_invoice_items_with_tax_using_tax_template_rate(
        filters, amount_calculation_direction)
    add_box_number(data, box_key)
    return data


def get_gl_entries_and_child_invoice_items_with_tax_using_tax_template_rate(filters, amount_calculation_direction: AmountCalculationDirection):
    """
    Core SQL query to join GL Entries with related invoice, item, and tax template data.

    This method populate item level tax by taking rate from item level or invoice level tax template rate.
    Item level tax template rate is given precedence over invoice level tax template rate.
    """
    # ⚠️ PERFORMANCE / ACCURACY / TESTING NOTES:
    # 1. Potential Row Multiplication:
    #    If an invoice has multiple items and multiple tax rows (matching same account_head),
    #    this LEFT JOIN setup may create Cartesian-like combinations (e.g., 3 items × 2 taxes = 6 rows).

    # 2. Filtering to Sales/Purchase Invoices:
    #    GL Entries may include other voucher types (e.g., Journal Entry, Payment Entry).
    #    To restrict the scope of this report, it's recommended to add:
    #    "AND gle.voucher_type IN ('Sales Invoice', 'Purchase Invoice')"
    #    to ensure joins and fields don't unexpectedly return NULL or unrelated data

    # 3. Need to check scenario of multi currency where transaction currency is different than UK GBP currency.

    # 4. Need to check scenario with Discount

    # 5. Need to check scenario with Tax template chekboxes - "Is this Tax included in Basic Rate?, Considered In Paid Amount"

    # === IMPORTANT ===:
    # The ORDER BY sequence is critical when rendering data using the DataTable tree view.
    # DataTable does NOT understand parent–child relationships based on data fields.
    # Instead, the tree structure is inferred purely from:
    #   1) the order of records, and
    #   2) the indent value (which is assigned later).
    #
    # For the tree to render correctly, child records MUST immediately follow
    # their corresponding parent records in the result set.
    #
    # Therefore, records must be ordered in the same sequence as the intended
    # tree hierarchy. In this report, the hierarchy is:
    #   Box → Account → GL Entry → Item
    #
    # The ORDER BY clause below must follow this exact hierarchy so that
    # parent and child rows appear together and the DataTable tree behaves correctly.
    # Little clearification: In order by clause of sql query, box is not included 
    # because all records returned by sql query belong to single box
    # And box is added later. That is why box is not present in sql query order by clause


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
            COALESCE(salinvoitem.amount, purinvoitem.amount) as item_amount,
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
            account,
            gl_entry,
            item_code
        """

    data = frappe.db.sql(query, filters, as_dict=True)
    process_rows(data, amount_calculation_direction)
    return data


def get_conditions(filters):
    """
    Build SQL WHERE clause from user filters.
    """
    conditions = []

    if filters.get("account_type"):
        conditions.append(
            "acc.account_type LIKE CONCAT('%%', %(account_type)s, '%%')")

    if filters.get("account"):
        filters["account"] = get_accounts_with_children(filters.get("account"))
        if filters.get("account"):
            conditions.append("gle.account in %(account)s")

    if filters.get("voucher_type"):
        conditions.append(
            "gle.voucher_type LIKE CONCAT('%%', %(voucher_type)s, '%%')")

    if filters.get("taxes_and_charges"):
        conditions.append(
            "(salinvo.taxes_and_charges LIKE CONCAT('%%', %(taxes_and_charges)s, '%%')) OR (purinvo.taxes_and_charges LIKE CONCAT('%%', %(taxes_and_charges)s, '%%'))")

    if filters.get("tax_category"):
        conditions.append(
            "(salinvo.tax_category LIKE CONCAT('%%', %(tax_category)s, '%%')) OR (purinvo.tax_category LIKE CONCAT('%%', %(tax_category)s, '%%'))")

    if filters.get("from_date"):
        conditions.append("gle.posting_date >= %(from_date)s")

    if filters.get("to_date"):
        conditions.append("gle.posting_date <= %(to_date)s")

    conditionStr = "and {}".format(
        " and ".join(conditions)) if conditions else ""
    return conditionStr


def process_rows(data, amount_calculation_direction: AmountCalculationDirection):
    for row in data:
        populate_gl_entry_amount(row, amount_calculation_direction)
        populate_item_level_tax_rate_and_tax_amount_for_row(row)
        populate_taxes_and_charges_template_type_for_row(row)


def populate_taxes_and_charges_template_type_for_row(row):
    if not row["taxes_and_charges"]:
        return

    if row["voucher_type"] == "Purchase Invoice":
        row["taxes_and_charges_template_type"] = "Purchase Taxes and Charges Template"
    elif row["voucher_type"] == "Sales Invoice":
        row["taxes_and_charges_template_type"] = "Sales Taxes and Charges Template"


def add_box_number(data, box):
    box_description = get_box_label_with_box_number(box)
    box_number = get_box_number(box)
    for row in data:
        row["box_key"] = box
        row["box_number"] = box_number
        row["box_description"] = box_description
    return data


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
        conditions.append((doctype.lft >= account.lft) &
                          (doctype.rgt <= account.rgt))

    return frappe.qb.from_(doctype).select(doctype.name).where(Criterion.any(conditions)).run(pluck=True)
