import json
from frappe import _
import frappe
from frappe.query_builder import Criterion
from frappe.utils.data import flt
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.api import VATBoxes, get_required_box_values

def get_columns_for_box_setting_report(filter):
	return get_columns(filter)

def get_columns_for_vat_return_report(filter):
	return get_columns(filter)

def get_columns(filter):
	columns = [
		{
			"label": _("Box"),
			"fieldname": "box",
			"fieldtype": "Data",
			"width": 80
		},
		# {	"label": "Parent Box",
		# 	"fieldname": "parent_box",
		# 	"fieldtype": "Data",
		# 	"hidden": 1
		# },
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
			"width": 180,					#TODO: Should it be link? But here we can have id of Purchase Invoice or Sales Invoice
		},
		{
			"label": _("Taxes And Charges Template"),
			"fieldname": "taxes_and_charges",
			"fieldtype": "Data",
			"width": 100,					#TODO: Should it be link?
		},
		{
			"label": _("Taxes Category"),
			"fieldname": "tax_category",
			"fieldtype": "Data",
			"width": 100,					#TODO: Should it be link?
		},
		{
			"label": _("Item Code"),
			"fieldname": "item_code",
			"fieldtype": "Link",
			"options": "Item",
			"width": 100,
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
			"width": 100,
		},
		{
			"label": _("Item Tax Template"),
			"fieldname": "item_tax_template",
			"fieldtype": "Data",				#TODO: Should it be link?
			"width": 100,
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
			"width": 100,
		}
	]
	return columns

def get_vat_return_data_and_summary(filters):
	company = filters.get("company")
	if not company:
		return None
	
	from_Date = filters.get("from_date")
	to_Date = filters.get("to_date")
	if not from_Date or not to_Date:
		frappe.throw(_("From Date and To Date are required to generate VAT return data."))
	# data = {}
	tree_rows = []
	summary = {}
	boxes = get_required_box_values()
	filtered_box = filters.get("box")
	box_settings = get_box_filter_settings(company)
	for box in boxes:
		if filtered_box != "All" and box != filtered_box:
			continue
		setting = box_settings.get(box)
		if not setting:
			frappe.throw(_("Box setting not found for box: {0}").format(box))
		filter = setting.filter
		if not filter:
			frappe.throw(_("Filter not found for box: {0}").format(box))
		filter = json.loads(filter)
		filter.update({
			"from_date": from_Date,
			"to_date": to_Date
		})
		box_data = get_data(box, filter)
		tree_rows.append({
            "box": box,
            "is_group": 1,
            "indent": 0,
        })
		for d in box_data:
			row = d.copy()
			row["parent_box"] = box  # important!
			row["indent"] = 1
			row["is_group"] = 0
			tree_rows.append(row)

		box_summary = get_summary(box, box_data)
		summary[box] = box_summary
	
	if filtered_box == "All":
		summary[VATBoxes.BOX_3.value] = get_summary_for_calculated_box_3(summary)
		summary[VATBoxes.BOX_5.value] = get_summary_for_calculated_box_5(summary)
	return { "data": tree_rows, "summary": summary }

def get_box_filter_settings(company):
	if not company:
		return None

	doc = frappe.get_doc("Company MTD Setting", company)
	doc.validate()
	return doc.get_box_settings_as_dictionary()

def get_data(box, filters):
	if not filters or not filters.get("company") or not box:
		return None
	
	data = get_gl_entries_and_child_invoice_items_with_tax_using_tax_template_rate(filters)
	add_box_number(data, box)
	return data

def get_summary(box, data):
	total = calculate_total(data)
	return {
			"label": f"{box}",
			"value": total,
			"datatype": "Currency",
 			"currency": "GBP"
		}	

def get_summary_for_calculated_box_3(summary):
	box_1_summary = summary.get(VATBoxes.BOX_1.value)
	box_2_summary = summary.get(VATBoxes.BOX_2.value)
	total = box_1_summary.get("value", 0.0) + box_2_summary.get("value", 0.0)
	return {
			"label": f"{VATBoxes.BOX_3.value}",
			"value": total,
			"datatype": "Currency",
 			"currency": "GBP"
		}	
	
def get_summary_for_calculated_box_5(summary):
	box_3_summary = summary.get(VATBoxes.BOX_3.value)
	box_4_summary = summary.get(VATBoxes.BOX_4.value)
	total = box_3_summary.get("value", 0.0) + box_4_summary.get("value", 0.0)
	return {
			"label": f"{VATBoxes.BOX_5.value}",
			"value": total,
			"datatype": "Currency",
 			"currency": "GBP"
		}	

# This method populate item level tax by taking rate from item level or invoice level tax template rate.
# Item level tax template rate is given precedence over invoice level tax template rate.
def get_gl_entries_and_child_invoice_items_with_tax_using_tax_template_rate(filters):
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

	query = f"""
		SELECT
			gle.name as name,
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
		INNER JOIN `tabAccount` acc ON	gle.account = acc.name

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
			gle.company=%(company)s {get_conditions(filters)}
		"""
	
	data = frappe.db.sql(query, filters, as_dict=True)
	populate_item_tax_details_using_tax_template_rate(data)
	return data

def populate_item_tax_details_using_tax_template_rate(data):
	for row in data:
		row["tax_rate"] = None
		row["tax_amount"] = None

		try:
			tax_rate = None
			if row.get("item_level_tax_rate"):				# Give first priority to item level tax rate
				tax_rate = row.get("item_level_tax_rate")
			elif row.get("invoice_level_tax_rate"):
				tax_rate = row.get("invoice_level_tax_rate")

			row["tax_rate"] = tax_rate

			if tax_rate is not None:
				tax_amount = flt(row.get("amount")) * (flt(tax_rate) / 100.0) if row.get("amount") else None
				tax_amount = flt(tax_amount, 2)  # Rounding to 2 decimal places
				row["tax_amount"] = tax_amount
		except Exception as e:
			get_logger().error("Error while calculating tax for gl entry: {0}, vaoucher no: {1}\nError: {2}".format(row.get("name"), row.get("voucher_no"), frappe.get_traceback()))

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
	for row in data:
		row["box"] = box
	return data

def calculate_total(data):
    seen_gl_entries = set()
    total = 0.0
    if data:
        for row in data:
            gl_entry_id = row.get("name")
            if gl_entry_id not in seen_gl_entries:
                seen_gl_entries.add(gl_entry_id)
                credit = row.get("credit") or 0.0
                debit = row.get("debit") or 0.0
                total += (credit - debit)  # TODO: Is this ok for all the boxes, for sales VAT as well as purchase VAT?

    total = flt(total, 2)  # Using flt at the end to do rounding only once at the end
    return total

def get_logger():
	return frappe.logger("vat_report_utils")

# # This method populate item level tax from item_wise_tax_detail field of tabSales Taxes and Charges or tabPurchase Taxes and Charges
# # It parses json present in item_wise_tax_detail field and populates tax_rate and tax_amount for each row.
# def get_gl_entries_and_child_invoice_items_with_tax_using_item_wise_tax_detail_field_json(filters):
# 	query = f"""
# 		SELECT
# 			gle.name as name,
# 			gle.posting_date as posting_date,
# 			acc.account_type as account_type,
# 			acc.root_type as root_type,
# 			gle.account as account,
# 			gle.debit as debit,
# 			gle.credit as credit,
# 			gle.company as company,
# 			gle.voucher_type as voucher_type,
# 			gle.voucher_subtype as voucher_subtype,
# 			gle.voucher_no as voucher_no,
# 			COALESCE(salinvo.taxes_and_charges, purinvo.taxes_and_charges) as taxes_and_charges,
# 			COALESCE(salinvo.tax_category, purinvo.tax_category) as tax_category,

# 			-- Item Details
# 			COALESCE(salinvoitem.item_code, purinvoitem.item_code) as item_code,
# 			COALESCE(salinvoitem.item_name, purinvoitem.item_name) as item_name,
# 			COALESCE(salinvoitem.qty, purinvoitem.qty) as qty,
# 			COALESCE(salinvoitem.rate, purinvoitem.rate) as rate,
# 			COALESCE(salinvoitem.amount, purinvoitem.amount) as amount,
# 			COALESCE(salinvoitem.item_tax_template, purinvoitem.item_tax_template) as item_tax_template,

# 			-- Tax Detail (for parsing item-wise tax)
# 			COALESCE(saltc.item_wise_tax_detail, purtc.item_wise_tax_detail) as item_wise_tax_detail

# 		FROM `tabGL Entry` gle
# 		INNER JOIN `tabAccount` acc ON	gle.account = acc.name

# 		-- Sales Invoice Related Joins
# 		LEFT JOIN `tabSales Invoice`  salinvo ON gle.voucher_type = 'Sales Invoice' AND gle.voucher_no = salinvo.name
# 		LEFT JOIN `tabSales Invoice Item` salinvoitem ON salinvoitem.parent = salinvo.name AND salinvoitem.parentfield = 'items' AND salinvoitem.parenttype = 'Sales Invoice'
# 		LEFT JOIN `tabSales Taxes and Charges` saltc ON saltc.parent = salinvo.name AND saltc.account_head = gle.account AND saltc.parentfield = 'taxes' AND saltc.parenttype = 'Sales Invoice'

# 		-- Purchase Invoice Related Joins
# 		LEFT JOIN `tabPurchase Invoice` purinvo ON gle.voucher_type = 'Purchase Invoice' AND gle.voucher_no = purinvo.name
# 		LEFT JOIN `tabPurchase Invoice Item` purinvoitem ON purinvoitem.parent = purinvo.name AND purinvoitem.parentfield = 'items' AND purinvoitem.parenttype = 'Purchase Invoice'
# 		LEFT JOIN `tabPurchase Taxes and Charges` purtc ON purtc.parent = purinvo.name AND purtc.account_head = gle.account AND purtc.parentfield = 'taxes' AND purtc.parenttype = 'Purchase Invoice'

# 		WHERE 
# 			gle.company=%(company)s {get_conditions(filters)}
# 		"""
	
# 	data = frappe.db.sql(query, filters, as_dict=True)
# 	populate_item_tax_details_using_item_wise_tax_detail_field_json(data)
# 	return data

# def populate_item_tax_details_using_item_wise_tax_detail_field_json(data):
# 	for row in data:
# 		row["tax_rate"] = None
# 		row["tax_amount"] = None

# 		item_code = row.get("item_code")
# 		tax_json = row.get("item_wise_tax_detail")

# 		if item_code and tax_json:
# 			try:
# 				tax_map = frappe.parse_json(tax_json)	# tax_map format: {"ITEM-001": [5.0, 10.0], "ITEM-002": [2.0, 8.0], ...}
				
# 				tax_data = tax_map.get(item_code)
# 				tax_rate = None
# 				if tax_data and isinstance(tax_data, list):
# 					if len(tax_data) == 2:
# 						tax_rate = flt(tax_data[0])
# 				else:
# 					tax_rate = flt(tax_data)

# 				if tax_rate is not None:
# 					row["tax_rate"] = tax_rate
# 					# tax_amount is calculated here instead of directly using flt(tax_data[1]) because the same item can appear multiple times in the invoice.
# 					# In such cases, tax_data[1] represents the total tax for all occurrences of that item (e.g., for quantities with amounts 100 and 200, it gives tax based on 300).
# 					# However, we need to compute tax_amount for each row individually based on its own amount.
# 					# For example, if "Note Book" appears twice with amounts 100 and 200, we should calculate tax separately for each line, not on the combined 300.
# 					row["tax_amount"] = flt(row.get("amount")) * (flt(tax_rate) / 100.0) if row.get("amount") else None
# 			except Exception as e:
# 				# TODO: log malformed JSON
# 				pass