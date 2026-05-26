// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.query_reports["MTD Box Setting Report"] = {

    filters: get_filters(),

    formatter: making_tax_digital.vat_report_client_helper.formatter,

    onload: function (report) {
        report.page.set_primary_action(__('Save Box Filter Setting'), function () {
            save_box_filter_setting(report);
        });
    },

    tree: true,
    name_field: "entity_name",
    parent_field: "parent_entity_name",
    initial_depth: 4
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
            read_only: 1,
        },
        {
            fieldname: "box_key",
            label: __("Box Key"),
            fieldtype: "Data",
            read_only: 1,
            hidden: 1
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
        },
        {
            fieldname: "show_line_items",
            label: __("Show Line Items"),
            fieldtype: "Check"
        }
    ];
}

function save_box_filter_setting(report) {
    const filters = report.get_values();
    const company = filters.company;

    validate_before_save(filters)

    frappe.call({
        method: "making_tax_digital.making_tax_digital.doctype.company_mtd_setting.api.save_box_filters",
        args: {
            company: company,
            box_key: filters.box_key,
            new_filter: filters
        },
        callback: function (r) {
            if (r.message && r.message.updated) {
                frappe.show_alert({
                    message: __('Box setting saved successfully!'),
                    indicator: "green"
                });
                frappe.db.get_value("Company MTD Setting", { company: company }, "name").then(res => {
                    if (res && res.message && res.message.name) {
                        frappe.set_route("Form", "Company MTD Setting", res.message.name);
                        // frappe.set_route("Form", "Company MTD Setting", res.message.name).then(() => {
                        //     // Ensure the form reloads with the latest data
                        //     if (cur_frm && cur_frm.reload_doc) {
                        //         cur_frm.reload_doc();
                        //     }
                        // });
                    } else {
                        frappe.throw({
                            message: __('Could not find Company MTD Setting for company.')
                        });
                    }
                });
            }
        }
    });
}

function validate_before_save(filters) {
    if (!filters.company) {
        frappe.throw({
            title: __('Validation Error'),
            message: __('Company is not selected.')
        });
    }
    if (!filters.box_key) {
        frappe.throw({
            title: __('Validation Error'),
            message: __('VAT box information is not present')
        });
    }
}