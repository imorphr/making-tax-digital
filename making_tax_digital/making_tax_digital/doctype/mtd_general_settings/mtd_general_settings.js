// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

const MTD_CONNECTOR_SUBSCRIPTION_METHOD =
    "making_tax_digital.api.subscription.connector_subscription";

frappe.ui.form.on("MTD General Settings", {
    refresh(frm) {
        frm.mtd_connector_status = null;
        frm.mtd_connector_added_buttons = {};
        frm.mtd_connector_plan_detail = null;
        render_subscription_status(frm);
        render_support_note(frm);
        render_billing_help(frm);
        setup_connector_actions(frm);
        setup_connector_url_menu(frm);
        load_plan_detail(frm);
    }
});

function setup_connector_url_menu(frm) {
    frm.page.add_menu_item(__("Set MTD Connector URL"), () => show_set_connector_url_dialog(frm));
}

async function show_set_connector_url_dialog(frm) {
    const dialog = new frappe.ui.Dialog({
        title: __("Set MTD Connector URL"),
        fields: [
            {
                fieldname: "mtd_connector_url",
                fieldtype: "Data",
                label: __("MTD Connector URL"),
                options: "URL",
                reqd: 1,
                default: frm.doc.mtd_connector_url || ""
            }
        ],
        primary_action_label: __("Save"),
        primary_action(values) {
            dialog.hide();
            save_connector_url(frm, values.mtd_connector_url);
        }
    });
    dialog.show();
}

async function save_connector_url(frm, url) {
    const connector_url = (url || "").trim();
    if (!connector_url) {
        frappe.msgprint(__("MTD Connector URL is required."));
        return;
    }

    frm.set_value("mtd_connector_url", connector_url);
    await frm.save();
    await frm.reload_doc();
}

function setup_connector_actions(frm) {
    if (!frm.doc.mtd_connector_url) {
        render_connector_setup_message(
            frm,
            __("Set the MTD Connector URL from the menu (⋯) to subscribe."),
            "red"
        );
        return;
    }

    if (!frm.doc.mtd_connector_tenant_id) {
        add_subscribe_button(frm, null);
        return;
    }

    refresh_connector_status(frm);
}

function should_show_subscribe_action(frm, status_response) {
    if (!frm.doc.mtd_connector_tenant_id) {
        return true;
    }

    const status = status_response?.status;
    return (
        status === "PAYMENT_PENDING" ||
        status === "PAYMENT_IN_PROGRESS" ||
        status === "CANCELLED" ||
        status === "EXPIRED"
    );
}

function should_show_billing_portal_link(status) {
    return status !== "UNSUBSCRIBED" && status !== "UNKNOWN";
}

function add_subscribe_button(frm, status) {
    let label = __("Subscribe");
    if (status === "EXPIRED" || status === "CANCELLED") {
        label = __("Resubscribe");
    } else if (status === "PAYMENT_PENDING" || status === "PAYMENT_IN_PROGRESS") {
        label = __("Complete Payment");
    }

    // In-flight Checkout: resume existing session (idempotent subscribe) without plan dialog.
    if (status === "PAYMENT_IN_PROGRESS") {
        add_connector_button(frm, label, () => resume_in_progress_checkout(frm));
        return;
    }

    add_connector_button(frm, label, () => show_subscribe_dialog(frm, status));
}

async function resume_in_progress_checkout(frm) {
    const plan_id = frm.doc.mtd_connector_plan_id;
    const quantity = frm.doc.mtd_connector_vrn_quantity || 1;

    if (!plan_id) {
        frappe.msgprint(
            __(
                "Cannot resume payment: plan is missing. Refresh subscription status or contact support."
            )
        );
        return;
    }

    if (frm.is_dirty()) {
        await frm.save();
    }

    await subscribe_to_connector(frm, plan_id, quantity);
}

function update_rotate_keys_menu(frm, status) {
    const is_active = status === "ACTIVE";

    if (is_active && !frm.mtd_connector_rotate_menu_item) {
        frm.mtd_connector_rotate_menu_item = frm.page.add_menu_item(
            __("Rotate Connector Keys"),
            () => rotate_connector_keys(frm)
        );
    }

    frm.mtd_connector_rotate_menu_item?.toggle(is_active);
}

function add_connector_button(frm, label, handler) {
    frm.mtd_connector_added_buttons = frm.mtd_connector_added_buttons || {};
    if (frm.mtd_connector_added_buttons[label]) {
        return;
    }
    frm.add_custom_button(label, handler);
    frm.mtd_connector_added_buttons[label] = true;
}

async function refresh_connector_status(frm, { notify = false, reconcile_checkout = false } = {}) {
    const args = {};
    if (reconcile_checkout) {
        args.reconcile_checkout = true;
    }

    const response = await frappe.call({
        method: `${MTD_CONNECTOR_SUBSCRIPTION_METHOD}.get_subscription_status`,
        args
    });
    frm.mtd_connector_status = response.message;
    render_subscription_status(frm, response.message);
    update_status_driven_actions(frm, response.message);
    if (notify) {
        frappe.show_alert({
            message: __("Subscription status refreshed."),
            indicator: "green"
        });
    }
}

function update_status_driven_actions(frm, status_response) {
    if (should_show_subscribe_action(frm, status_response)) {
        add_subscribe_button(frm, status_response?.status);
    }

    update_rotate_keys_menu(frm, status_response?.status);
}

function render_subscription_status(frm, status_response = null) {
    const field = frm.get_field("mtd_connector_subscription_status_html");
    if (!field) return;

    const has_tenant = Boolean(frm.doc.mtd_connector_tenant_id);
    const status = has_tenant ? status_response?.status || "UNKNOWN" : "UNSUBSCRIBED";
    const label = format_status_label(status);

    const status_pill = render_status_pill_with_refresh(status, label, has_tenant);
    const billing_portal_link = should_show_billing_portal_link(status)
        ? `<a href="#" class="mtd-billing-portal" ` +
          `style="color: #2490ef !important; text-decoration: underline; margin-left: 18px;">` +
          `${__("Billing Portal")}</a>`
        : "";

    const rows = [
        status_row_html(__("Subscription Status"), status_pill + billing_portal_link)
    ];

    if (status !== "UNSUBSCRIBED") {
        const plan_value = format_plan_value(frm.mtd_connector_plan_detail);
        const plan_pill = plan_value
            ? `<span class="indicator-pill gray">${frappe.utils.escape_html(plan_value)}</span>`
            : "";
        rows.push(status_row_html(__("Plan"), plan_pill));
    }

    let status_note_html = "";

    if (status === "ACTIVE") {
        const expires = format_local_datetime(status_response?.subscription_expires_at);
        if (expires) {
            rows.push(status_row(__("Subscription Expires"), expires, "blue"));
        }

        if (status_response?.vrn_used != null && status_response?.quantity != null) {
            const vrn_used = Number(status_response.vrn_used);
            const quantity = Number(status_response.quantity);
            const at_capacity = vrn_used >= quantity;
            rows.push(
                status_row(
                    __("VAT Registration Numbers Used"),
                    __("{0} of {1}", [status_response.vrn_used, status_response.quantity]),
                    at_capacity ? "red" : "green"
                )
            );

            const registrations = status_response?.vrn_registrations || [];
            const entitled_vrns = registrations.filter((registration) => registration.entitled);
            const over_limit_vrns = registrations.filter((registration) => !registration.entitled);

            if (registrations.length) {
                rows.push(vrn_pills_row(__("Entitled VRNs"), entitled_vrns, "green"));
                if (over_limit_vrns.length) {
                    rows.push(vrn_pills_row(__("Over-limit VRNs"), over_limit_vrns, "red"));
                }
            }

            if (vrn_used > quantity) {
                status_note_html = render_over_limit_vrn_note(quantity);
            }
        }
    } else if (status === "PAST_DUE" || status === "CANCELLED" || status === "EXPIRED") {
        status_note_html = render_subscription_status_note(status);
    }

    field.$wrapper.html(
        `<div class="mtd-connector-status" ` +
            `style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 15px 24px; margin-bottom: 15px;">` +
            `${rows.join("")}${status_note_html}</div>`
    );

    field.$wrapper.find(".mtd-refresh-status").on("click", () =>
        refresh_connector_status(frm, { notify: true, reconcile_checkout: true })
    );
    field.$wrapper.find(".mtd-billing-portal").on("click", (event) => {
        event.preventDefault();
        open_billing_portal(frm);
    });
}

function render_status_pill_with_refresh(status, label, has_tenant) {
    const refresh_button = has_tenant
        ? `<button type="button" class="btn btn-xs mtd-refresh-status" ` +
          `style="background: none; border: none; box-shadow: none; padding: 0; ` +
          `margin: 0; line-height: 1; color: inherit; stroke-width: 1.5px;" ` +
          `title="${__("Refresh Subscription Status")}">${frappe.utils.icon("refresh", "sm")}</button>`
        : "";

    return (
        `<span class="indicator-pill ${status_color(status)}" ` +
        `style="display: inline-flex; align-items: center; gap: 6px;">` +
        `${frappe.utils.escape_html(label)}${refresh_button}</span>`
    );
}

function render_support_note(frm) {
    const field = frm.get_field("mtd_support_note_html");
    if (!field) {
        return;
    }

    field.$wrapper.html(
        `<div class="help-box small text-muted">` +
            `${__(
                "For any questions, subscription help, or issues with MTD setup, please contact us at"
            )} ` +
            `<a href="mailto:support@imorphr.com"><strong>support@imorphr.com</strong></a>. ` +
            `${__("We are happy to help.")}` +
        `</div>`
    );
}

function render_billing_help(frm) {
    const field = frm.get_field("mtd_billing_help_html");
    if (!field) {
        return;
    }

    const billing_portal = __("Billing Portal");
    field.$wrapper.html(
        `<div class="help-box small text-muted" ` +
        `style="border: 1px solid var(--border-color); border-radius: var(--border-radius); padding: 12px 14px;">` +
            `<p style="margin: 0 0 8px; font-weight: 600; color: var(--text-color);">` +
            `${__("Billing help")}</p>` +
            `<p style="margin: 0 0 4px; font-weight: 500; color: var(--text-color);">` +
            `${__("How is my card charged?")}</p>` +
            `<p style="margin: 0 0 12px;">` +
            `${__(
                "We use Stripe to handle all payments. Your card details never reach our servers — they're stored securely with Stripe."
            )}</p>` +
            `<p style="margin: 0 0 4px; font-weight: 500; color: var(--text-color);">` +
            `${__("How do I cancel?")}</p>` +
            `<p style="margin: 0 0 12px;">` +
            `${__(
                "Click {0} to open the Stripe portal where you can cancel at any time. You'll keep access until the end of your current billing period.",
                [`<strong>${billing_portal}</strong>`]
            )}</p>` +
            `<p style="margin: 0 0 4px; font-weight: 500; color: var(--text-color);">` +
            `${__("Need an invoice?")}</p>` +
            `<p style="margin: 0;">` +
            `${__(
                "All invoices are available in the Stripe portal under {0}.",
                [`<strong>${billing_portal}</strong>`]
            )}</p>` +
        `</div>`
    );
}

function status_row(label, value, color) {
    const pill = `<span class="indicator-pill ${color}">${frappe.utils.escape_html(String(value))}</span>`;
    return status_row_html(label, pill);
}

function status_row_html(label, value_html) {
    return (
        `<div><div class="control-label">${label}</div>` +
        `<div style="display: flex; align-items: center; gap: 8px;">${value_html}</div></div>`
    );
}

function vrn_pill(vrn, color) {
    return (
        `<span class="indicator-pill ${color}" style="margin-right: 6px; margin-bottom: 6px;">` +
        `${frappe.utils.escape_html(vrn)}</span>`
    );
}

function vrn_pills_row(label, registrations, color) {
    if (!registrations.length) {
        return "";
    }

    const pills = registrations
        .map((registration) => vrn_pill(registration.vrn, color))
        .join("");

    return (
        `<div style="grid-column: 1 / -1;">` +
        status_row_html(
            label,
            `<div style="display: flex; flex-wrap: wrap; gap: 4px;">${pills}</div>`
        ) +
        `</div>`
    );
}

function render_over_limit_vrn_note(quantity) {
    return (
        `<div class="help-box small text-muted" style="grid-column: 1 / -1; margin-top: 8px;">` +
        `${__(
            "You have registered more VAT Registration Numbers (VRNs) than your subscription supports ({0}). Only the entitled VRNs above can be used for HMRC connection and filing. Increase your subscription quantity or contact support@imorphr.com to disconnect unused VRNs.",
            [quantity]
        )}` +
        `</div>`
    );
}

function render_subscription_status_note(status) {
    const message = subscription_status_note_message(status);
    if (!message) {
        return "";
    }

    return (
        `<div class="help-box small" ` +
        `style="grid-column: 1 / -1; margin-top: 8px; background-color: var(--orange-50, #fff7ed); ` +
        `border-color: var(--orange-200, #fed7aa); color: var(--orange-900, #7c2d12);">` +
        `${frappe.utils.escape_html(message)}` +
        `</div>`
    );
}

function subscription_status_note_message(status) {
    if (status === "PAST_DUE") {
        return __(
            "Payment issue on your card. We couldn't charge your card on the last renewal. Update your payment method via Billing Portal to restore HMRC access."
        );
    }
    if (status === "CANCELLED") {
        return __("Your subscription is cancelled. Resubscribe to restore HMRC access.");
    }
    if (status === "EXPIRED") {
        return __("Your subscription is expired. Resubscribe to restore HMRC access.");
    }
    return "";
}

async function load_plan_detail(frm) {
    frm.mtd_connector_plan_detail = null;
    const plan_id = frm.doc.mtd_connector_plan_id;
    if (!plan_id) {
        return;
    }

    try {
        const response = await frappe.call({
            method: `${MTD_CONNECTOR_SUBSCRIPTION_METHOD}.get_connector_plan`,
            args: { plan_id }
        });
        frm.mtd_connector_plan_detail = response.message;
    } catch (e) {
        frm.mtd_connector_plan_detail = null;
    }

    render_subscription_status(frm, frm.mtd_connector_status);
}

function format_plan_value(plan) {
    if (!plan) {
        return "";
    }

    const description = plan.product_description || "";
    const price = format_plan_price(plan.price, plan.currency);
    const duration = format_status_label(plan.renewal_duration);
    const billing = [price, duration].filter(Boolean).join(" / ");

    return [description, billing].filter(Boolean).join(" — ");
}

function format_plan_price(price, currency) {
    if (price === undefined || price === null || price === "") {
        return "";
    }

    const symbols = { gbp: "£", usd: "$", eur: "€" };
    const code = (currency || "").toLowerCase();
    const symbol = symbols[code];

    return symbol ? `${symbol}${price}` : [price, (currency || "").toUpperCase()].filter(Boolean).join(" ");
}

function format_total_plan_cost(plan, quantity) {
    if (!plan || plan.price === undefined || plan.price === null || plan.price === "") {
        return "";
    }

    const qty = Number(quantity);
    if (!qty || qty < 1) {
        return "";
    }

    return format_plan_price(Number(plan.price) * qty, plan.currency);
}

function update_subscribe_dialog_total_cost(dialog, plans) {
    const field = dialog.fields_dict.total_cost;
    if (!field) {
        return;
    }

    const plan = plans.find((item) => item.plan_id === dialog.get_value("plan_id"));
    const total = format_total_plan_cost(plan, dialog.get_value("quantity"));
    dialog.set_value("total_cost", total || __("—"));
}

function format_status_label(status) {
    return String(status || "")
        .toLowerCase()
        .split("_")
        .filter(Boolean)
        .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
        .join(" ");
}

function format_local_datetime(utc_string) {
    if (!utc_string) return "";

    const utc_moment = moment.utc(utc_string);
    if (!utc_moment.isValid()) return utc_string;

    const system_timezone = frappe.boot.time_zone?.system || moment.tz.guess();
    const system_datetime = utc_moment
        .tz(system_timezone)
        .format(frappe.defaultDatetimeFormat);

    return frappe.datetime.str_to_user(system_datetime);
}

function render_connector_setup_message(frm, message, color = "blue") {
    if (!frm.dashboard) return;
    frm.dashboard.clear_headline();
    frm.dashboard.set_headline(message, color);
}

function status_color(status) {
    const colors = {
        ACTIVE: "green",
        PAST_DUE: "orange",
        PAYMENT_PENDING: "orange",
        PAYMENT_IN_PROGRESS: "blue",
        CANCELLED: "orange",
        EXPIRED: "red",
        UNSUBSCRIBED: "red"
    };
    return colors[status] || "gray";
}

async function show_subscribe_dialog(frm, status) {
    if (frm.is_dirty()) {
        await frm.save();
    }

    const response = await frappe.call({
        method: `${MTD_CONNECTOR_SUBSCRIPTION_METHOD}.get_connector_plans`
    });
    const plans = response.message?.plans || [];
    if (!plans.length) {
        frappe.msgprint(__("No active MTD Connector plans are available."));
        return;
    }

    const plan_options = plans.map((plan) => ({
        value: plan.plan_id,
        label: format_plan_value(plan) || plan.plan_id
    }));

    let dialog;
    dialog = new frappe.ui.Dialog({
        title:
            status === "EXPIRED" || status === "CANCELLED"
                ? __("Resubscribe to MTD Connector")
                : status === "PAYMENT_PENDING"
                  ? __("Complete Payment for MTD Connector")
                  : __("Subscribe to MTD Connector"),
        fields: [
            {
                fieldname: "plan_id",
                fieldtype: "Select",
                label: __("Plan"),
                options: plan_options,
                default: frm.doc.mtd_connector_plan_id || plans[0].plan_id,
                reqd: 1,
                onchange() {
                    update_subscribe_dialog_total_cost(dialog, plans);
                }
            },
            {
                fieldname: "quantity",
                fieldtype: "Int",
                label: __("Supported VAT Registration Number Quantity"),
                description: __(
                    "Set how many VAT Registration Numbers (VRNs) this subscription should support. Each company you connect to HMRC uses one VRN from this limit."
                ),
                default: frm.doc.mtd_connector_vrn_quantity || 1,
                reqd: 1,
                onchange() {
                    update_subscribe_dialog_total_cost(dialog, plans);
                }
            },
            {
                fieldname: "total_cost",
                fieldtype: "Data",
                label: __("Total Cost"),
                read_only: 1
            }
        ],
        primary_action_label: __("Continue to Stripe Checkout"),
        primary_action(values) {
            dialog.hide();
            subscribe_to_connector(frm, values.plan_id, values.quantity);
        }
    });
    dialog.show();
    update_subscribe_dialog_total_cost(dialog, plans);
}

async function subscribe_to_connector(frm, plan_id, quantity) {
    const response = await frappe.call({
        method: `${MTD_CONNECTOR_SUBSCRIPTION_METHOD}.subscribe`,
        args: { plan_id, quantity }
    });
    const checkout_url = response.message?.checkout_url;
    if (!checkout_url) {
        frappe.msgprint(__("MTD Connector did not return a Stripe Checkout URL."));
        return;
    }
    window.location.href = checkout_url;
}

function get_frappe_call_error_text(error) {
    const response = error?.responseJSON || error;
    if (response?._server_messages) {
        try {
            const messages = JSON.parse(response._server_messages);
            const lines = [];
            for (const msg of messages) {
                const parsed = typeof msg === "string" ? JSON.parse(msg) : msg;
                if (Array.isArray(parsed?.message)) {
                    lines.push(...parsed.message);
                } else if (parsed?.message) {
                    lines.push(parsed.message);
                }
            }
            if (lines.length) {
                return lines.join("\n");
            }
        } catch (e) {
            // Fall through to exception message.
        }
    }

    return error?.message || "";
}

function handle_billing_portal_error(error) {
    const error_text = get_frappe_call_error_text(error);

    if (error_text.includes("billing.no_stripe_customer")) {
        frappe.msgprint(
            __(
                "Billing is not available yet. Complete your subscription payment first, or refresh subscription status if you have already paid."
            )
        );
        return true;
    }

    if (error_text.includes("subscription.suspended")) {
        frappe.msgprint(
            __(
                "Your MTD Connector account is suspended. Please contact support@imorphr.com for help."
            )
        );
        return true;
    }

    return false;
}

async function open_billing_portal(frm) {
    const portal_window = window.open("about:blank", "_blank");
    try {
        const response = await frappe.call({
            method: `${MTD_CONNECTOR_SUBSCRIPTION_METHOD}.get_billing_portal_url`,
            freeze: false,
            silent: true
        });
        const portal_url = response.message?.portal_url;
        if (!portal_url) {
            portal_window?.close();
            frappe.msgprint(__("MTD Connector did not return a billing portal URL."));
            return;
        }
        if (portal_window) {
            portal_window.location.href = portal_url;
        } else {
            window.open(portal_url, "_blank", "noopener,noreferrer");
        }
    } catch (error) {
        portal_window?.close();
        if (!handle_billing_portal_error(error)) {
            frappe.msgprint({
                title: __("Error"),
                message:
                    get_frappe_call_error_text(error) ||
                    __("Unable to open billing portal."),
                indicator: "red"
            });
        }
    }
}

async function rotate_connector_keys(frm) {
    frappe.confirm(
        __("Rotate connector keys now? The new key will be used for future connector API calls."),
        async () => {
            await frappe.call({
                method: `${MTD_CONNECTOR_SUBSCRIPTION_METHOD}.rotate_connector_keys`
            });
            frappe.show_alert({
                message: __("MTD Connector keys rotated successfully."),
                indicator: "green"
            });
            await frm.reload_doc();
        }
    );
}
