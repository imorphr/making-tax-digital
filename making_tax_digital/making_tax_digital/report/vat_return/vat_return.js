// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.query_reports["VAT Return"] = {
    tree: true,
    name_field: "box",
    parent_field: "parent_box",
    initial_depth: 1,
    add_total_row: false, // optional: add your own subtotals if needed

    filters: [
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            reqd: 1,
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            reqd: 1,
        },
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            reqd: 1,
        },
        {
            fieldname: "box",
            label: __("Box"),
            fieldtype: "Select",
            options: [
                "All",
                "Box 1",
                "Box 2",
                "Box 4",
                "Box 6",
                "Box 7",
                "Box 8",
                "Box 9"
            ].join("\n"),
            default: "All",
        }
    ]
};