// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.query_reports["Tax Ledger"] = {
    filters: get_filters(),

    onload: function (report) {
        report.page.set_primary_action(__('Save Box Filter Setting'), function () {
            save_box_filter_setting(report);
        });
    },
};

function get_filters() {
    return [
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            default: frappe.datetime.add_months(frappe.datetime.get_today(), -12),
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today(),
        },
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            default: frappe.defaults.get_user_default("Company"),
            reqd: 1,
        },
        {
            fieldname: "box",
            label: __("Box"),
            fieldtype: "Data",
            read_only: 1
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
    ];
}

function save_box_filter_setting(report) {
    const filters = report.get_values();
    const company = filters.company;
    if (!company) {
        frappe.msgprint(__('Please select a company first.'));
        return;
    }
    frappe.call({
        method: "making_tax_digital.making_tax_digital.doctype.company_mtd_setting.api.save_box_filters",
        args: {
            company: company,
            box: filters.box,
            serialized_filter_json: JSON.stringify(filters)
        },
        callback: function (r) {
            if (r.message && r.message.status === "success") {
                frappe.msgprint(__('Settings saved successfully!'));
                frappe.db.get_value("Company MTD Setting", { company: company }, "name").then(res => {
                    if (res && res.message && res.message.name) {
                        frappe.set_route("Form", "Company MTD Setting", res.message.name).then(() => {
                            // Ensure the form reloads with the latest data
                            if (cur_frm && cur_frm.reload_doc) {
                                cur_frm.reload_doc();
                            }
                        });
                    } else {
                        frappe.msgprint(__('Could not find Company MTD Setting for company.'));
                    }
                });
            }
        }
    });
}

