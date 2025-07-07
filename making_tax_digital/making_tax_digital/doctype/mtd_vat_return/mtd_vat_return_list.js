// Copyright (c) 2025, Vimal Patel and contributors
// For license information, please see license.txt

frappe.listview_settings['MTD VAT Return'] = {
    onload: function (listview) {
        frappe.require('/assets/making_tax_digital/js/mtd_utils.js', () => {console.log("###########MTDUtils loaded...")});

        listview.page.add_action_item('Sync Now', async function () {
            frappe.call({
                method: "making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligation_action_handler",
                type: "POST",
                args: {
                    "forcefully": true
                },
                callback: function (r) {
                    frappe.msgprint("Data synced!!!!")
                },
                headers: window.making_tax_digital.MTDUtils.getMTDHeaders()
            });
        });
    }
};