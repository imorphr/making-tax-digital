frappe.ui.form.on('Company', {
	custom_box_1_setup_button: function (frm) {

		// let filter = frm.doc.custom_box_1_filter
		// filter = JSON.parse(filter);
		// filter.company = frm.doc.name;
		// filter.box_id = '1';
		// let encodedConfig = encodeURIComponent(JSON.stringify(filter));
		// const url = `/app/query-report/Tax Ledger?${encodedConfig}`;
		// window.location.href = url;
		let filter = frm.doc.custom_box_1_filter;
		filter = JSON.parse(filter);
		filter.company = frm.doc.name;
		filter.box_id = '1';
		frappe.set_route("query-report", "Tax Ledger", filter);


	}
})