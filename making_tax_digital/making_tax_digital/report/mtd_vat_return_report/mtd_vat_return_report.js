// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.query_reports["MTD VAT Return Report"] = {
    filters: get_filters()
};

function get_filters() {
    return [
        {
            fieldname: "mtd_vat_return",
            label: __("Return"),
            fieldtype: "Link",
            options: "MTD VAT Return",
            read_only: 1,
        },
        {
            fieldname: "box_number",
            label: __("Box No"),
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
}
