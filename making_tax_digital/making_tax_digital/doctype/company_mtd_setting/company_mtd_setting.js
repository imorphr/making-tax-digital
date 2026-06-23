// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

const MTD_VAT_METHOD = "making_tax_digital.api.mtd.vat";

frappe.ui.form.on("Company MTD Setting", {
    refresh(frm) {
        show_box_settings_if_form_is_not_new(frm);
        refresh_hmrc_connection_status(frm);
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

async function refresh_hmrc_connection_status(frm) {
    const field = frm.get_field("hmrc_connection_status");
    if (!field) {
        return;
    }

    if (frm.is_new() || !frm.doc.company) {
        render_hmrc_connection_status(field, null);
        return;
    }

    render_hmrc_connection_status(field, null, { loading: true });

    try {
        const response = await frappe.call({
            method: `${MTD_VAT_METHOD}.get_hmrc_connection_status`,
            args: { company: frm.doc.company }
        });
        render_hmrc_connection_status(field, response.message);
        update_hmrc_connection_actions(frm, response.message);
    } catch (e) {
        render_hmrc_connection_status(field, { connected: false });
        update_hmrc_connection_actions(frm, { connected: false });
    }
}

function render_hmrc_connection_status(field, status_response, { loading = false } = {}) {
    const status_label = loading
        ? __("Checking...")
        : status_response?.connected
          ? __("Connected")
          : __("Not Connected");
    const color = loading ? "blue" : status_response?.connected ? "green" : "red";
    const status_pill =
        `<span class="indicator-pill ${color}">${frappe.utils.escape_html(status_label)}</span>`;
    const connected_help = status_response?.connected
        ? `<div class="help-box small text-muted" style="margin-top: 8px;">` +
              `${__(
                  "If you no longer need this company connected to HMRC, email"
              )} ` +
              `<a href="mailto:support@imorphr.com"><strong>support@imorphr.com</strong></a> ` +
              `${__(
                  "to request disconnection. After the company is unregistered, the VRNs Used count on MTD General Settings will decrease by 1, freeing one VAT Registration Number slot on your subscription."
              )}` +
          `</div>`
        : "";

    field.$wrapper.html(
        `<div>` +
            `<div class="control-label">${__("HMRC Connection Status")}</div>` +
            `<div style="display: flex; align-items: center; gap: 8px;">${status_pill}</div>` +
            connected_help +
        `</div>`
    );
}

function update_hmrc_connection_actions(frm, status_response) {
    if (frm.is_new() || !frm.doc.company) {
        return;
    }

    if (status_response?.connected) {
        frm.add_custom_button(__("Reconnect HMRC"), () => connect_hmrc(frm));

        if (status_response?.hmrc_environment === "sandbox") {
            frm.add_custom_button(__("Open MTD Test Console"), () => {
                const company = encodeURIComponent(frm.doc.company);
                window.location.href = `/mtd_test_api?company=${company}`;
            });
        }
        return;
    }

    frm.add_custom_button(__("Connect HMRC"), () => connect_hmrc(frm));
}

async function connect_hmrc(frm) {
    try {
        const response = await frappe.call({
            method: `${MTD_VAT_METHOD}.start_hmrc_oauth`,
            args: { company: frm.doc.company }
        });
        const authorization_url = response.message?.authorization_url;
        if (!authorization_url) {
            frappe.msgprint(__("MTD Connector did not return an HMRC authorization URL."));
            return;
        }
        window.location.href = authorization_url;
    } catch (e) {
        // frappe.call surfaces connector errors to the user
    }
}

