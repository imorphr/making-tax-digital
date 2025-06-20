// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.ui.form.on("Company MTD Setting", {
    refresh(frm) {
        add_test_custom_action(frm);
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
    let filter = {}
    try {
        filter = filterStr ? JSON.parse(filterStr) : {};
        filter.company = company;
        filter.box = box;
    } catch (e) {
        frappe.msgprint(__('Invalid filter format in row.'));
        console.error("Invalid JSON in filterStr:", filterStr);
    }
    return filter;
}

function add_test_custom_action(frm) {
    if (frm.is_new()) {
        return;
    }

    frm.add_custom_button("Test MTD Connection", () => {
        initiate_mtd_oauth_flow(frm);
    });
}

function initiate_mtd_oauth_flow(frm) {
    frappe.call({
        method: "making_tax_digital.api.mtd.auth.initiate_mtd_oauth_flow",
        args: {
            company_name: frm.doc.company,
            success_uri: '/mtd_test_api?company_name=' + frm.doc.company
        },
        callback: function (r) {
            const authorizationUrl = r.message.authorization_url;
            // Redirect the user to the authorization URL
            window.location.href = authorizationUrl;
        }
    });
}

