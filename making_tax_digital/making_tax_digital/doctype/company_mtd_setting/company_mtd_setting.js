// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.ui.form.on("Company MTD Setting", {
    refresh(frm) {
        toggle_box_setting_visibility(frm);
        get_required_boxes_and_prefill_box_setting_items(frm);
    }
});

//====================================================== Child doctype/table MTD Box Setting ====================================

frappe.ui.form.on("MTD Box Setting", {
    setup(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const filter = convert_to_filter_object(row.filter, frm.doc.company, row.box);
        console.log("From box setting, Navigating to Tax Ledger Report with filter:", filter);
        frappe.set_route("query-report", "Tax Ledger", filter);
    }
});

//======================================================= Helper Functions =====================================================

function toggle_box_setting_visibility(frm) {
    frm.toggle_display('box_settings', !frm.is_new());
}

function get_required_boxes_and_prefill_box_setting_items(frm) {
    frappe.call({
        method: "making_tax_digital.making_tax_digital.doctype.company_mtd_setting.api.get_required_boxes",
        callback: function (r) {
            prefill_box_setting_items(frm, r.message);
        }
    });
}

function prefill_box_setting_items(frm, required_boxes) {
    const existing_boxes = frm.doc.box_settings.map(row => row.box);
    let added = false;

    required_boxes.forEach(box => {
        if (!existing_boxes.includes(box)) {
            frm.add_child("box_settings", {
                box: box
            });
            added = true;
        }
    });

    if (added) {
        frm.refresh_field("box_settings");
    }
}

function convert_to_filter_object(filterStr, company, box) {
    const filter = filterStr ? JSON.parse(filterStr) : {};
    filter.company = company;
    filter.box = box;
    return filter;
}


