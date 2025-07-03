app_name = "making_tax_digital"
app_title = "Making Tax Digital"
app_publisher = "Vimal Patel"
app_description = "This app works with UK Govt. MTD initiative. It uses MTD API to submit VAT and Tax return."
app_email = "vimal@imorphr.com"
app_license = "bsl-1.0"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "making_tax_digital",
# 		"logo": "/assets/making_tax_digital/logo.png",
# 		"title": "Making Tax Digital",
# 		"route": "/making_tax_digital",
# 		"has_permission": "making_tax_digital.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/making_tax_digital/css/making_tax_digital.css"
# app_include_js = "/assets/making_tax_digital/js/making_tax_digital.js"

# include js, css files in header of web template
# web_include_css = "/assets/making_tax_digital/css/making_tax_digital.css"
# web_include_js = "/assets/making_tax_digital/js/making_tax_digital.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "making_tax_digital/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "making_tax_digital/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "making_tax_digital.utils.jinja_methods",
# 	"filters": "making_tax_digital.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "making_tax_digital.install.before_install"
after_install = "making_tax_digital.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "making_tax_digital.uninstall.before_uninstall"
# after_uninstall = "making_tax_digital.uninstall.after_uninstall"

# Login
# ------
on_login = "making_tax_digital.login_handler.on_login"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "making_tax_digital.utils.before_app_install"
# after_app_install = "making_tax_digital.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "making_tax_digital.utils.before_app_uninstall"
# after_app_uninstall = "making_tax_digital.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "making_tax_digital.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

scheduler_events = {
	# "all": [
	# 	"making_tax_digital.tasks.all"
	# ],
	"daily": [
        "making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligations_for_all_companies"
	],
	# "hourly": [
	# 	"making_tax_digital.tasks.hourly"
	# ],
	# "weekly": [
	# 	"making_tax_digital.tasks.weekly"
	# ],
	# "monthly": [
	# 	"making_tax_digital.tasks.monthly"
	# ],
}

# Testing
# -------

# before_tests = "making_tax_digital.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "making_tax_digital.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "making_tax_digital.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["making_tax_digital.utils.before_request"]
# after_request = ["making_tax_digital.utils.after_request"]

# Job Events
# ----------
# before_job = ["making_tax_digital.utils.before_job"]
# after_job = ["making_tax_digital.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"making_tax_digital.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

