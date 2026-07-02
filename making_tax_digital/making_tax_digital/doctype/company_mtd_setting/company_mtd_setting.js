// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

const MTD_VAT_METHOD = "making_tax_digital.api.mtd.vat";

const HMRC_CONNECTION_STATUS = {
    connected: {
        label: __("Connected"),
        color: "green"
    },
    not_connected: {
        label: __("Not Connected"),
        color: "red"
    },
    blocked: {
        label: __("Blocked"),
        color: "red"
    },
    unknown: {
        label: __("Unable to check"),
        color: "gray"
    }
};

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

function parse_frappe_server_messages(response) {
    if (!response?._server_messages) {
        return null;
    }

    let messages;
    try {
        messages = JSON.parse(response._server_messages);
    } catch (e) {
        return null;
    }

    const lines = [];
    for (const msg of messages) {
        let parsed = msg;
        if (typeof msg === "string") {
            try {
                parsed = JSON.parse(msg);
            } catch (e) {
                lines.push(msg);
                continue;
            }
        }

        if (Array.isArray(parsed.message)) {
            if (parsed.as_list) {
                lines.push(
                    `<ul style="padding-left: 20px; margin-bottom: 0;">` +
                    parsed.message.map((m) => `<li>${m}</li>`).join("") +
                    `</ul>`
                );
            } else {
                lines.push(parsed.message.join("<br>"));
            }
        } else if (parsed.message) {
            lines.push(parsed.message);
        }
    }

    return lines.length ? lines.join("<br>") : null;
}

function build_hmrc_connection_unknown_response(warning_message = null) {
    return {
        status: "unknown",
        warning_message:
            warning_message ||
            __("Unable to verify HMRC connection status. Try again later."),
    };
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
            args: { company: frm.doc.company },
            silent: true,
        });
        render_hmrc_connection_status(field, response.message);
        update_hmrc_connection_actions(frm, response.message);
    } catch (xhr) {
        const data = xhr?.responseJSON || xhr;
        const status_response = build_hmrc_connection_unknown_response(
            parse_frappe_server_messages(data)
        );
        render_hmrc_connection_status(field, status_response);
        update_hmrc_connection_actions(frm, status_response);
    }
}

function get_hmrc_connection_status_display(status_response, { loading = false } = {}) {
    if (loading) {
        return { label: __("Checking..."), color: "blue" };
    }

    const status = status_response?.status || "not_connected";
    return HMRC_CONNECTION_STATUS[status] || HMRC_CONNECTION_STATUS.not_connected;
}

function render_hmrc_connection_status(field, status_response, { loading = false } = {}) {
    const { label, color } = get_hmrc_connection_status_display(status_response, { loading });
    const status_pill =
        `<span class="indicator-pill ${color}">${frappe.utils.escape_html(label)}</span>`;

    let help_html = "";
    if (status_response?.warning_message) {
        help_html =
            `<div class="help-box small text-danger" style="margin-top: 8px;">` +
            `${status_response.warning_message}` +
            `</div>`;
    } else if (status_response?.status === "connected") {
        help_html =
            `<div class="help-box small text-muted" style="margin-top: 8px;">` +
            `${__(
                "If you no longer need this company connected to HMRC, email"
            )} ` +
            `<a href="mailto:support@imorphr.com"><strong>support@imorphr.com</strong></a> ` +
            `${__(
                "to request disconnection. After the company is unregistered, the VAT Registration Numbers Used count on MTD General Settings will decrease by 1, freeing one VAT Registration Number slot on your subscription."
            )}` +
            `</div>`;
    } else if (status_response?.status === "blocked") {
        help_html =
            `<div class="help-box small text-muted" style="margin-top: 8px;">` +
            `${__(
                "This VRN exceeds your subscription quantity. Increase your plan on MTD General Settings or contact support@imorphr.com."
            )}` +
            `</div>`;
    }

    field.$wrapper.html(
        `<div>` +
            `<div class="control-label">${__("HMRC Connection Status")}</div>` +
            `<div style="display: flex; align-items: center; gap: 8px;">${status_pill}</div>` +
            help_html +
        `</div>`
    );
}

function update_hmrc_connection_actions(frm, status_response) {
    if (frm.is_new() || !frm.doc.company) {
        return;
    }

    const status = status_response?.status;

    if (status === "connected") {
        frm.add_custom_button(__("Reconnect HMRC"), () => connect_hmrc(frm));

        if (status_response?.hmrc_environment === "sandbox") {
            frm.add_custom_button(__("Open MTD Test Console"), () => {
                const company = encodeURIComponent(frm.doc.company);
                window.location.href = `/mtd_test_api?company=${company}`;
            });
        }
        return;
    }

    if (status === "not_connected" && !status_response?.warning_message) {
        frm.add_custom_button(__("Connect HMRC"), () => connect_hmrc(frm));
    }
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
