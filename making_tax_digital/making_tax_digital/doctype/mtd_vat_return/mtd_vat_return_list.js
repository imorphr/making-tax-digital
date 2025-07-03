// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.listview_settings['MTD VAT Return'] = {
    onload: function (listview) {
        frappe.require('/assets/making_tax_digital/js/mtd_utils.js', () => { console.log("MTDUtils loaded. This util is needed to prepare HMRC fraud prevention headers.") });
    },

    refresh: function (listview) {
        // Remove the default "Add" (New) button
        listview.page.clear_primary_action();

        listview.page.set_primary_action('Sync Now', async function () {
            sync_hmrc_obligations(listview, true);
        });
    },


};

function sync_hmrc_obligations(listview, forcefully) {
    const btn = listview.page.btn_primary;
    // Show "Syncing..." text
    const original_label = btn.text();
    btn.text('Syncing...');

    frappe.call({
        method: "making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligation_action_handler",
        type: "POST",
        args: {
            "forcefully": forcefully
        },
        callback: function (r) {
            frappe.msgprint("Data synced!!!!")
            listview.refresh();
        },
        error: function (r) {
            listview.refresh();
        },
        always: function (r) {
            // Reset text
            btn.text(original_label);
        },
        headers: window.making_tax_digital.MTDUtils.getMTDHeaders()
    });
}