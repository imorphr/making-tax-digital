// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.ui.form.on("Company MTD Setting", {
    refresh(frm) {
        add_test_custom_action(frm);
        show_box_settings_if_form_is_not_new(frm);
    }
});

//======================================================= Helper Functions =====================================================

function show_box_settings_if_form_is_not_new(frm) {
    const show = !frm.is_new();
    frm.toggle_display('box_settings_html', show);
    
    if (show) {
        frm.fields_dict.box_settings_html.$wrapper.html(frm.doc.box_settings_html);
        register_edit_filter_handler(frm);
    }
}

function register_edit_filter_handler(frm) {
    const wrapper = frm.fields_dict.box_settings_html?.$wrapper;

    if (!wrapper) return

    // Remove old handlers before adding a new one to prevent duplicate handlers
    wrapper.off("click", ".edit-box-setting");

    wrapper.on("click", ".edit-box-setting", function (e) {
        e.preventDefault();

        const box_key = $(this).data("box-key");
        handle_filter_edit(box_key, frm);
    });
}

function handle_filter_edit(key, frm) {
    filter = prepare_filter_route_argument_for_report(key, frm);
    frappe.set_route("query-report", "MTD Box Setting Report", filter);
}

function prepare_filter_route_argument_for_report(key, frm) {
    const box_settings = JSON.parse(frm.doc.box_settings_json);
    const filter = box_settings[key].filter;
    filter.company = frm.doc.company;
    filter.box_key = key;
    // By default, Frappe moves long-running reports to "Prepared Reports" (executed in background).
    // This flag forces Frappe to always run the report in real-time, even if the Prepared Report option is enabled.
    filter.ignore_prepared_report = true;
    return filter;
}

function add_test_custom_action(frm) {
    // if (frm.is_new() || !frappe.boot.developer_mode) {
    //     return;
    // }

    if (frm.is_new()) {
        return;
    }

    frm.add_custom_button(__("Open MTD Test Console"), () => {
        const company = encodeURIComponent(frm.doc.company);
        window.location.href = `/mtd_test_api?company=${company}`;
    });
}

