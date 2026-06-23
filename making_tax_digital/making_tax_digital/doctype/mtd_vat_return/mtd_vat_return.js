// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

const VATReturnStatus = Object.freeze({
    OPEN: "Open",
    RETURN_PREPARED: "Return Prepared",
    SENT_TO_HMRC: "Sent To HMRC",
    FULFILLED: "Fulfilled"
});

frappe.ui.form.on("MTD VAT Return", {
    refresh(frm) {
        set_form_actions(frm);
        set_headline_message(frm);
        toggle_sections(frm);
    },
});

function set_form_actions(frm) {
    hide_standard_actions_if_submitted(frm);
    set_prepare_return_action_if_open(frm);
    set_custom_submit_action_if_return_prepared(frm);
    set_view_return_action_if_applicable(frm);
    set_regenerate_return_action_if_prepared(frm);
}

function hide_standard_actions_if_submitted(frm) {
    if (frm.doc.docstatus === 1) {
        frm.page.clear_secondary_action(); // hides Cancel
    }
}

function set_prepare_return_action_if_open(frm) {
    if (frm.doc.status === VATReturnStatus.OPEN) {
        frm.page.clear_primary_action();
        frm.page.set_primary_action(__("Prepare Return"), () => {
            prepare_return(frm);
        });
    }
}

function set_custom_submit_action_if_return_prepared(frm) {
    if (frm.doc.status === VATReturnStatus.RETURN_PREPARED) {
        frm.page.clear_primary_action();
        frm.page.set_primary_action(__("Submit to HMRC"), () => {
            submit_return_to_hmrc(frm);
        });
    }
}

function set_regenerate_return_action_if_prepared(frm) {
    if (frm.doc.status === VATReturnStatus.RETURN_PREPARED) {
        frm.add_custom_button(__("Regenerate Return"), () => {
            prepare_return(frm);
        });
    }
}

function set_view_return_action_if_applicable(frm) {
    if (frm.doc.status === VATReturnStatus.RETURN_PREPARED) {
        frm.add_custom_button(__("View Return"), () => {
            navigate_to_return(frm);
        });
    }
    // If the return is sent to HMRC or fulfilled, replace the primary action with "View Return"
    if (frm.doc.status === VATReturnStatus.SENT_TO_HMRC || frm.doc.status === VATReturnStatus.FULFILLED) {
        frm.page.clear_primary_action();
        frm.page.set_primary_action(__("View Return"), () => {
            navigate_to_return(frm);
        });
    }
}

function toggle_sections(frm) {
    toggle_box_data_section(frm);
    toggle_box_settings_section(frm);
    toggle_submission_receipt_section(frm);
}

function toggle_box_data_section(frm) {
    is_hidden = frm.doc.status === VATReturnStatus.OPEN;
    frm.set_df_property("return_data_section", "hidden", is_hidden);
}

function toggle_box_settings_section(frm) {
    is_hidden = frm.doc.status === VATReturnStatus.OPEN;
    frm.set_df_property("box_setup_when_return_prepared_section", "hidden", is_hidden);
    if (!is_hidden) {
        show_box_settings(frm);
    }
}

function toggle_submission_receipt_section(frm) {
    is_hidden = frm.doc.status !== VATReturnStatus.SENT_TO_HMRC && frm.doc.status !== VATReturnStatus.FULFILLED;
    frm.set_df_property("submission_receipt_section", "hidden", is_hidden);
}

function show_box_settings(frm) {
    frm.fields_dict.box_settings_html.$wrapper.html(frm.doc.box_settings_html);
}

function set_headline_message(frm) {
    frm.dashboard.set_headline(null); // first of all clear
    if (frm.doc.status === VATReturnStatus.OPEN) {
        frm.dashboard.set_headline(
            __("This VAT Return is open. Click 'Prepare Return' to generate your return details.")
        );
    } else if (frm.doc.status === VATReturnStatus.RETURN_PREPARED) {
        frm.dashboard.set_headline(
            __("Review the generated return, then submit it to HMRC if everything looks correct.")
        );
    } else if (frm.doc.status === VATReturnStatus.SENT_TO_HMRC) {
        frm.dashboard.set_headline(
            __("This VAT Return has already been submitted to HMRC.")
        );
    }
}

function prepare_return(frm) {
    frappe.call({
        method: "making_tax_digital.making_tax_digital.doctype.mtd_vat_return.api.prepare_return",
        args: {
            return_name: frm.doc.name,
        },
        callback: function (r) {
            frappe.msgprint(__("VAT Return prepared. Please review it and after that submit it to HMRC."));
            frm.reload_doc();
        }
    });
}

async function submit_return_to_hmrc(frm) {
    const is_confirmed_declaration = await confirm_declaration(frm);
    if (!is_confirmed_declaration) {
        return;
    }

    const headers = await making_tax_digital.MTDUtils.getMTDHeaders();
    frappe.call({
        method: "making_tax_digital.making_tax_digital.doctype.mtd_vat_return.api.send_vat_return_to_hmrc",
        headers: headers,
        args: {
            return_name: frm.doc.name,
        },
        freeze: true,
        freeze_message: __("Submitting VAT Return to HMRC..."),
        btn: frm.page.btn_primary,
        callback: function (r) {
            frappe.msgprint(__("VAT Return submitted to HMRC."));
            frm.reload_doc();
        }
    });
}

function navigate_to_return(frm) {
    filter = {
        "mtd_vat_return": frm.doc.name
    }
    // By default, Frappe moves long-running reports to "Prepared Reports" (executed in background).
    // This flag forces Frappe to always run the report in real-time, even if the Prepared Report option is enabled.
    filter.ignore_prepared_report = true;
    frappe.set_route("query-report", "MTD VAT Return Report", filter);
}

async function confirm_declaration(frm) {
    let is_confirmed = false;
    const declaration = await frappe.call({
        method: "making_tax_digital.api.mtd.vat.get_declaration_text",
        args: {
            company: frm.doc.company
        }
    });

    const declaration_text = `<b>${declaration.message.business.header}</b>
    <br>
    ${declaration.message.business.body}
    <br>
    <br>
    <b>${declaration.message.agent.header}</b>
    <br>
    ${declaration.message.agent.body}`

    await new Promise((resolve, reject) => {
        var d = new frappe.ui.Dialog({
            title: "Confirm",
            primary_action_label: "No",
            primary_action: () => {
                is_confirmed = false;
                d.hide();
                resolve();
            },
            secondary_action_label: "Yes",
            secondary_action: () => {
                is_confirmed = true;
                d.hide();
                resolve();
            },
        });
        d.$body.append(`<p class="frappe-confirm-message">${declaration_text}</p>`);
        d.show();
    });
    return is_confirmed;
}