// Savyant HQ: 3D office. The scene lives in public/js/hq_office.bundle.js (three.js).

frappe.pages["hq-office"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Office (3D)"),
		single_column: true,
	});
	frappe.require("hq_office.bundle.js", () => {
		wrapper.hq_office = new savyant_hq.HQOffice(page, wrapper);
	});
};

frappe.pages["hq-office"].on_page_show = function (wrapper) {
	if (wrapper.hq_office) wrapper.hq_office.on_show();
};
