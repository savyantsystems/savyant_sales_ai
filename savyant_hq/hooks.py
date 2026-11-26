app_name = "savyant_hq"
app_title = "Savyant HQ"
app_publisher = "Savyant Systems"
app_description = "A team of 11 Claude-powered AI agents for lead generation and outreach, built on Frappe"
app_email = "info@savyantsystems.com"
app_license = "mit"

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
		"*/10 * * * *": ["savyant_hq.engine.pipeline.scheduler_tick"],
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
