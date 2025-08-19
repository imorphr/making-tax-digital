frappe.provide("making_tax_digital.vat_report_client_helper");

making_tax_digital.vat_report_client_helper = {
    itemFields: new Set([
        "item_code", "item_name", "qty", "rate", "item_amount",
        "item_tax_template", "tax_rate", "tax_amount"
    ]),

    recordTypePrefixMap: {
        "BOX": "BOX::",
        "ACCOUNT": "ACCOUNT::",
        "GL_ENTRY": "GL_ENTRY::",
        "ITEM": "ITEM::"
    },

    formatter: function (value, row, column, data, default_formatter) {
        const record_type = data["record_type"] || "";
        const prefixMap = making_tax_digital.vat_report_client_helper.recordTypePrefixMap;
        const itemFields = making_tax_digital.vat_report_client_helper.itemFields;
        const extractFromPrefix = making_tax_digital.vat_report_client_helper.extractFromPrefix;

        let val = null;
        if (column.fieldname === "entity_name") {
            const prefix = prefixMap[record_type];
            val = prefix ? extractFromPrefix(value, prefix) : value;
        } else if (record_type === "ITEM" && !itemFields.has(column.fieldname)) {
            val = ""
        } else if (record_type !== "ITEM" && itemFields.has(column.fieldname)) {
            val = "";
        } else {
            val = default_formatter(value, row, column, data);
        }

        if (record_type === "BOX") {
            val = val.bold();
        }
        return val;
    },

    extractFromPrefix: function (fullString, prefix) {
        const index = fullString.indexOf(prefix);
        if (index === -1) return fullString;
        return fullString.substring(index + prefix.length);
    }
}