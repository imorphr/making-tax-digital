// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.listview_settings['MTD VAT Return'] = {
    has_indicator_for_draft: true,
    refresh: function (listview) {
        // Replace default "New" with Sync button
        listview.page.clear_primary_action();
        listview.page.set_primary_action(get_primary_action_label(), () => sync_hmrc_obligations(listview));
        show_sync_obligations_warning(listview);
    },

    get_indicator: function (doc) {
        const statusMap = {
            "Open": ["Open", "red"],
            "Return Prepared": ["Return Prepared", "yellow"],
            "Sent To HMRC": ["Sent To HMRC", "blue"],
            "Fulfilled": ["Fulfilled", "green"]
        };

        if (doc.status in statusMap) {
            const [label, color] = statusMap[doc.status];
            return [__(label), color, `status,=,${label}`];
        }
    }
};

function show_sync_obligations_warning(listview) {
    frappe.call({
        method: "making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.should_sync_obligations",
        callback: function (r) {
            const should_sync = r.message.should_sync;
            if (should_sync) {
                const buttonManager = new ButtonManager(listview.page.btn_primary);
                buttonManager.setWarningState();
            }
        }
    });
}

async function sync_hmrc_obligations(listview) {
    const buttonManager = new ButtonManager(listview.page.btn_primary);

    if (buttonManager.isDisabled()) return; // Prevent double-clicks

    buttonManager.disable();
    buttonManager.addSpinner();
    const headers = await making_tax_digital.MTDUtils.getMTDHeaders();
    frappe.call({
        method: "making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligations",
        headers: headers,
        callback: function (r) {
            show_sync_summary_dialog(r.message)
            buttonManager.resetToNormal();
            listview.refresh();
        },
        error: function (r) {
            listview.refresh();
        },
        always: function (r) {
            buttonManager.removeSpinner();
            buttonManager.enable();
        }
    });
}

function show_sync_summary_dialog(summary) {
    const { updated, unupdated, company_without_mtd_setting } = summary;
    let messages = [];

    if (updated.length) {
        const message_prefix = `HMRC obligation data was successfully synced and updated for the ${updated.length > 1 ? "companies" : "company"}`;
        messages.push(`${__(message_prefix)}: <strong>${frappe.utils.escape_html(updated.join(", "))}</strong>.`);
    }

    if (unupdated.length) {
        const message_prefix = `HMRC obligation data was synced, but no changes were found for the ${unupdated.length > 1 ? "companies" : "company"}`;
        messages.push(`${__(message_prefix)}: <strong>${frappe.utils.escape_html(unupdated.join(", "))}</strong>.`);
    }

    if (company_without_mtd_setting.length) {
        const message_prefix = `<b>Note</b>: MTD settings were not found for the ${company_without_mtd_setting.length > 1 ? "companies" : "company"}`;
        messages.push(`${__(message_prefix)}: <strong>${frappe.utils.escape_html(company_without_mtd_setting.join(", "))}</strong>.`);
    }

    frappe.msgprint({
        title: __("HMRC Obligation Sync Summary"),
        message: messages.join("<br><br>"),
        indicator: 'green'
    });
}

function get_primary_action_label() {
    return __("Sync Now");
}

class ButtonManager {
    constructor(button) {
        this.button = button;
        this.isButtonAbsent = !this.button || this.button.length === 0;
        this.warningIconClass = 'fa-exclamation-triangle';
        this.spinnerClass = 'mtd-btn-spinner';
    }

    disable() {
        if (this.isButtonAbsent) return;
        this.button.prop('disabled', true);
    }

    enable() {
        if (this.isButtonAbsent) return;
        this.button.prop('disabled', false);
    }

    addSpinner() {
        if (this.isButtonAbsent) return;

        this._removeWarningIcon();      // Remove warning icon temporarily if present

        if (this.button.find('.mtd-btn-spinner').length === 0) {
            this.button.prepend('<i class="fa fa-spinner fa-spin mtd-btn-spinner mr-1"></i>');
        }
    }

    removeSpinner() {
        if (this.isButtonAbsent) return;

        this.button.find(`.${this.spinnerClass}`).remove();

        // If in warning state, restore warning icon
        if (this.button.hasClass('btn-warning') && !this._hasWarningIcon()) {
            this._addWarningIcon();
        }
    }

    setWarningState() {
        if (this.isButtonAbsent) return;

        this.button.removeClass('btn-primary').addClass('btn-warning');
        this._addWarningIcon();
        this.button.attr('title', "MTD VAT Returns may be stale. Click to sync.");
        this.button.addClass('mtd-pulse');
    }

    resetToNormal() {
        if (this.isButtonAbsent) return;

        if (this.button.hasClass('btn-warning')) {
            this.button.removeClass('btn-warning mtd-pulse').addClass('btn-primary');
            this._removeWarningIcon();
            this.button.html(`<span>${get_primary_action_label()}</span>`);
            this.button.removeAttr('title');
        }
    }

    isDisabled() {
        return this.isButtonAbsent || this.button.prop('disabled');
    }

    _addWarningIcon() {
        if (!this.button.find(`i.${this.warningIconClass}`).length) {
            this.button.prepend(`<i class="fa ${this.warningIconClass} mr-1"></i>`);
        }
    }

    _removeWarningIcon() {
        this.button.find(`i.${this.warningIconClass}`).remove();
    }

    _hasWarningIcon() {
        return this.button.find(`i.${this.warningIconClass}`).length > 0;
    }
}