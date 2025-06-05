# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

# import frappe

import frappe
from frappe import _
from frappe.query_builder import Criterion


def execute(filters=None):
	columns = get_columns(filters)
	data = get_result(filters)
	return columns, data

def get_columns(filter):
	columns = [
		{
			"label": _("ID"),
			"fieldname": "name",
			"fieldtype": "Data",
			"width": 100
		},
		{
			"label": _("Posting Date"),
			"fieldname": "posting_date",
			"fieldtype": "Date",
			"width": 100
		},
		{
			"label": _("Account Type"),
			"fieldname": "account_type",
			"fieldtype": "Data",
			"width": 100,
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
			"width": 180,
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
			"width": 100,
		},
		{
			"label": _("Voucher Subtype"),
			"fieldname": "voucher_subtype",
			"fieldtype": "Data",
			"width": 100,
		},
		{
			"label": _("Voucher No"),
			"fieldname": "voucher_no",
			"fieldtype": "Data",
			"width": 180,
		},
		{
			"label": _("Taxes And Charges Template"),
			"fieldname": "taxes_and_charges",
			"fieldtype": "Data",
			"width": 100,
		},
		{
			"label": _("Taxes Category"),
			"fieldname": "tax_category",
			"fieldtype": "Data",
			"width": 100,
		}
	]
	return columns

#TODO: Add check for iscancelled flag
#TODO: Allow partial filters
def get_result(filters):
	print("@@@@@@@@@@@@@@@@@@GET RESULT CALLED @@@@@@@@@@@@@@@@@@@@@@")
	print(filters)
	if not filters or not filters.get("company") or not filters.get("box_id"):
		print("@@@@@@@@@@@@@@@@@@ RETURNING NONE @@@@@@@@@@@@@@@@@@@@@@")
		return None
	query = f"""
		SELECT
			`tabGL Entry`.name,
			`tabGL Entry`.posting_date,
			`tabAccount`.account_type,
			`tabAccount`.root_type,
			`tabGL Entry`.account,
			`tabGL Entry`.debit,
			`tabGL Entry`.credit,
			`tabGL Entry`.company,
			`tabGL Entry`.voucher_type,
			`tabGL Entry`.voucher_subtype,
			`tabGL Entry`.voucher_no,
			COALESCE(`tabSales Invoice`.taxes_and_charges,`tabPurchase Invoice`.taxes_and_charges) as taxes_and_charges,
			COALESCE(`tabSales Taxes and Charges Template`.tax_category, `tabPurchase Taxes and Charges Template`.tax_category) as tax_category
		FROM `tabGL Entry`
		INNER JOIN `tabAccount` ON	`tabGL Entry`.account = `tabAccount`.name
		LEFT JOIN `tabSales Invoice` ON `tabGL Entry`.voucher_type = 'Sales Invoice' AND `tabGL Entry`.voucher_no = `tabSales Invoice`.name
		LEFT JOIN `tabSales Taxes and Charges Template` ON `tabSales Invoice`.taxes_and_charges = `tabSales Taxes and Charges Template`.name
		LEFT JOIN `tabPurchase Invoice` ON `tabGL Entry`.voucher_type = 'Purchase Invoice' AND `tabGL Entry`.voucher_no = `tabPurchase Invoice`.name
		LEFT JOIN `tabPurchase Taxes and Charges Template` ON `tabPurchase Invoice`.taxes_and_charges = `tabPurchase Taxes and Charges Template`.name
		WHERE 
			`tabGL Entry`.company=%(company)s {get_conditions(filters)}
		"""
	data = frappe.db.sql(query, filters, as_dict=True)
	return data

def get_conditions(filters):
	conditions = []

	if filters.get("account_type"):
		conditions.append("`tabAccount`.account_type LIKE %(account_type)s")

	if filters.get("account"):
		filters.account = get_accounts_with_children(filters.account)
		if filters.account:
			conditions.append("account in %(account)s")

	if filters.get("voucher_type"):
		conditions.append("`tabGL Entry`.voucher_type LIKE %(voucher_type)s")

	if filters.get("taxes_and_charges"):
		conditions.append("(`tabSales Invoice`.taxes_and_charges LIKE %(taxes_and_charges)s) OR (`tabPurchase Invoice`.taxes_and_charges LIKE %(taxes_and_charges)s)")

	if filters.get("tax_category"):
		conditions.append("(`tabSales Taxes and Charges Template`.tax_category LIKE %(tax_category)s) OR (`tabPurchase Taxes and Charges Template`.tax_category LIKE %(tax_category)s)")
	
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
