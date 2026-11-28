# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Every task fails with "Anthropic API key is not set" | Add the key in HQ Settings › Claude AI. |
| Run status **Budget Stopped** | The daily AI budget was reached. Raise it, lower the volume, or wait until tomorrow. The brief is still produced, without AI. |
| Run stays **Queued** | No worker is processing the `long` queue. Start `bench worker --queue short,default,long` (or `bench start`). |
| No daily run | Tick Enable Daily Run, make sure the scheduler is enabled (`bench --site <site> enable-scheduler`), and check the run time in the site time zone. |
| Live pages say realtime is not available | socket.io is not reachable. Run `bench socketio`. With `bench serve`, start it as `DEV_SERVER=1 bench serve`. Behind nginx, check the `/socket.io` proxy. |
| Many NEEDS MORE INFORMATION | Agent 2 could not find two independent domains, the employee size, or buying-signal evidence. Open the prospect's Qualification Note, add sources, or ask for a re-check by setting Qualification Status to Pending. |
| A contact email disappeared | The email was not printed on its source page, so it was discarded (never guessed). See the Qualification Note. |
| Draft stuck in Draft / Pending Review | Agent 4 has not reviewed it yet; it is picked up on the next run. Check HQ Agent Task for errors. |
| "Send email now" is missing | Dry Run is ON, the draft is not approved, or the channel is LinkedIn. Use Mark as Sent after sending by hand. |
| Tool errors for Companies House / OpenCorporates | Add or renew the API key. The agents continue with other sources. |
| An agent submits invalid results | Check its Output Schema and prompt. HQ Agent Task › Output Data shows what was submitted, and HQ Agent Log shows the validation errors Claude received. |
| 3D office is blank | The browser has WebGL / hardware acceleration turned off; the page then falls back to List view. |
