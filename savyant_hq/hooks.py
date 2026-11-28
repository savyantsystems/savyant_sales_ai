app_name = "savyant_hq"
app_title = "Savyant HQ"
app_publisher = "Savyant Systems"
app_description = "AI-powered sales department: five Claude agents that discover, qualify, score and prepare outreach for ERP opportunities"
app_email = "info@savyantsystems.com"
app_license = "mit"

# Tile on the /apps screen (and the desk app switcher)
add_to_apps_screen = [
	{
		"name": "savyant_hq",
		"logo": "/assets/savyant_hq/images/savyant-hq.svg",
		"title": "Savyant HQ",
		"route": "/desk/savyant-hq",
		"has_permission": "savyant_hq.permissions.has_app_permission",
		"sequence_id": 21,
	}
]

app_include_css = "savyant_hq.bundle.css"
app_include_js = "savyant_hq.bundle.js"

required_apps = ["frappe"]  # ERPNext is optional: the CRM Sync agent uses it when installed

# Installation
# ------------
before_install = "savyant_hq.install.before_install"
after_install = "savyant_hq.install.after_install"
after_migrate = "savyant_hq.install.after_migrate"

# Scheduler
# ---------
# The tick checks HQ Settings (enabled, run time, weekends) and starts the
# daily pipeline once per day. Change the run time in HQ Settings, not here.
scheduler_events = {
	"cron": {
		"*/10 * * * *": ["savyant_hq.orchestration.orchestrator.scheduler_tick"],
	},
}

# Document Events
# ---------------
# Incoming email replies from prospects become HQ Reply records.
doc_events = {
	"Communication": {
		"after_insert": "savyant_hq.events.on_communication",
	},
}
