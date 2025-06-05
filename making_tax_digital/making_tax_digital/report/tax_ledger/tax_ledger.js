// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

// function load_filter_and_refresh(report) {
// 	const queryParams = frappe.utils.get_query_params();

// 	const company_name = queryParams.company_name;
// 	const box_id = queryParams.box_id;

// 	if (!company_name) {
// 		frappe.msgprint('Missing company name in URL parameters');
// 		return;
// 	}

// 	if (!box_id) {
// 		frappe.msgprint('Missing box id in URL parameters');
// 		return;
// 	}

// 	// Show loading spinner and delay execution
// 	// report.toggle_loading(true);

// 	return new Promise((resolve, reject) => {
// 		frappe.call({
// 			method: "making_tax_digital.api.mtd.report_settings.get_saved_tax_settings",
// 			args: {
// 				company: company_name,
// 				box_id: "1"
// 			},
// 			callback: function (r) {
// 				if (r.message) {
// 					const filters = r.message;
// 					for (const key in filters) {
// 						report.set_filter_value(key, filters[key]);
// 					}
// 				}
// 				// report.toggle_loading(false);
// 				resolve();
// 			},
// 			error: function (err) {
// 				frappe.msgprint('Error fetching saved settings: {0}', [err.message]);
// 				// report.toggle_loading(false);
// 				reject();
// 			}
// 		});
// 	})
// }

frappe.query_reports["Tax Ledger"] = {
	"filters": [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "box_id",
			label: __("Box"),
			fieldtype: "Data"
		},
		{
			fieldname: "account_type",
			label: __("Account Type"),
			fieldtype: "Data"
		},
		{
			fieldname: "account",
			label: __("Account"),
			fieldtype: "MultiSelectList",
			options: "Account",
			get_data: function (txt) {
				return frappe.db.get_link_options("Account", txt, {
					company: frappe.query_report.get_filter_value("company"),
				});
			},
		},
		{
			fieldname: "voucher_type",
			label: __("Voucher Type"),
			fieldtype: "Data"
		},
		{
			fieldname: "taxes_and_charges",
			label: __("Taxes & Charges Template"),
			fieldtype: "Data"
		},
		{
			fieldname: "tax_category",
			label: __("Tax Category"),
			fieldtype: "Data"
		}
	],

	onload: function (report) {
		report.page.add_inner_button(__('Save'), function () {
			// Get all filter values as an object
			const filters = report.get_values();
			const company = filters.company;
			frappe.call({
				method: "making_tax_digital.api.mtd.report_settings.save_tax_settings",
				args: {
					company: company,
					box_id: "1",
					filters: filters
				},
				callback: function (r) {
					if (r.message === "ok") {
						frappe.msgprint(__('Settings saved successfully!'));
						frappe.set_route("Form", "Company", company);
					}
				}
			});
		});
		// return load_filter_and_refresh(report);
	},


};
