# Installation

## Requirements

- Frappe Framework v16 (ERPNext v16 optional: used for CRM Lead sync)
- MariaDB, Redis, a background worker for the `long` queue, the scheduler
- Python package `anthropic` (2.x; installed through the app's `pyproject.toml`)
- Node / yarn for the asset build (three.js for the 3D office)

## Steps

```bash
cd frappe-bench
bench get-app https://github.com/savyantsystems/savyant_sales_ai.git   # the app is named savyant_hq
cd apps/savyant_hq && yarn install && cd ../..   # three.js for the 3D office
bench --site <site> install-app savyant_hq
bench --site <site> migrate
bench build --app savyant_hq
bench --site <site> enable-scheduler      # only if you want the daily run
bench restart                             # production; in development use bench start
```

The installer creates the four roles, default HQ Settings (Dry Run ON), the five agents and three auxiliary agents, the starter knowledge base, the model price table and, when ERPNext is installed, the Savyant HQ custom fields on Lead and the "Savyant HQ" UTM Source.

## Upgrading from v1 (11 agents)

`bench migrate` runs two patches:

- They map old prospect statuses to the new workflow.
- They fill the new settings fields.
- They retire the v1 agents. The v1 agents are disabled and kept for history, not deleted.

Follow-up Manager, Reply Classifier and Meeting Scheduler keep their prompts. To reset every agent to the shipped prompts, run `bench --site <site> execute savyant_hq.install.reset_agents`.

## Development server

When you use `bench serve` instead of `bench start`, set `DEV_SERVER=1`. Without it, the browser cannot reach the socket.io server and live updates do not arrive.

```bash
DEV_SERVER=1 bench serve --port 8000
bench socketio
bench worker --queue short,default,long
```
