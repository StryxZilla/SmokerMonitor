# Ember • personal smoker journal

A single-user Python 3.11+ application with SQLite and a mobile web interface. No pip dependencies. All device operations are read-only. Keep native alarms on and verify temperatures independently. No grill control, remote notifications or safety decisions.

## First run

From this folder run `python app.py` or double-click Start.cmd on Windows. Open http://127.0.0.1:8787/ and keep the terminal open. Stop with Ctrl+C. Demo mode creates synthetic brisket sessions in data/demo.db. To reset the simulation, stop the app and move the demo.db file and any matching -wal and -shm files together to a separate private folder. The live database is independent.

* Tap a channel to set a target and visual high or low alerts. These settings do not change native alarms. The foreground Live screen refreshes every ten seconds. Times use the browser’s zone. Rate uses the endpoints of up to ten recent minutes with at least three minutes of history. ETA extrapolates this rate with a ±25% time illustration. Stalls, changing settings and carryover can invalidate it.
* Use **Plan next** to name the next manual or automatically detected cook. Pick a finished entry to copy its meat, method, equipment and channel settings. Check assignments before relying on them. **Pick cook** applies a template to a recording already underway. Events, photos, reviews and ratings stay with the original. Details lets you refine the new recipe or add photos.
* **Reminder** on Live sets the delay for future finishes from zero to 10,080 minutes. Default 30 minutes. Automatic endings count from detection. The in-app banner persists across restarts until reviewed. Use it to take a photo, rate the meal and record comments. Save a blank review to dismiss. Saving a rating, photo or notes on a finished cook also clears its reminder.
* Journal searches text and displayed dates. Choose a finished cook to edit or download JSON with points, notes, events and photos. Compare aligns two sessions at elapsed zero. Check that the selected channel means the same thing in both. Gaps over two minutes break lines.

## Connecting one Signals

Stop demo first. Run `python app.py --check` to query /api/v1/me. Enter the key only in the hidden terminal prompt. The check prints recognized numeric quota fields only. Confirm the plan supports at least four requests per minute and 3,000 per day before proceeding. Check the Cloud account if the limits are absent. Quota tuning is manual. Wait at least 21 seconds, then run `python app.py --live`. For a service inject THERMOWORKS_KEY from a protected secret store. Never put the value in a command, browser, source file, screenshot or issue.

Compare labels, units, alarm states and timestamps against the native display before relying on this build. The adapter follows the supplied API field descriptions and still needs physical validation. It expects exactly one device identified by Signals in model or type and stable channel numbers 1–4. A replacement device needs a separate database. Unknown statuses fail closed. Only explicit normal readings with known units and lastTelemetrySaved within 90 seconds (10 seconds future tolerance) count. Raw timestamps and alarm metadata stay in SQLite. Never uses fan setpoint as pit telemetry.

GET /api/v1/devices polls every 300 seconds disconnected, 60 seconds connected idle and about 21 seconds recording. After 1,900 calls it slows to at least 40 seconds. Rolling 24-hour ceiling of 2,900 reservations, including the account check, persists in live.db. No coordination with other clients. HTTP failures back off with Retry-After support. Poll snapshots can miss intermediate transmissions. Collection continues with the browser closed while Python runs.

A cook starts after three distinct readings spanning at least a minute within 15 minutes with a 3°F rise or three readings at or above 140°F. Warm-up samples are linked retroactively. After 30 minutes without valid readings the session closes at the last sample. A connected pit may keep a session open. Use Finish manually if needed. Manual finish suppresses automatic starts for 30 minutes. Outages can split a cook. Merge/split editing is pending.

## Archives and recovery

[ThermoWorks Cloud](https://help.thermoworks.com/knowledge-base/thermoworks-cloud/) documents CSV export from saved sessions. No verified supported archive API here. Journal → Import CSV accepts one normalized UTF-8 comma-separated file per session. Convert dates to ISO with an explicit UTC offset, temperatures to Fahrenheit, and remove extra columns. The native column layout still needs a real sample. Duplicate normalized data is rejected. Example:

    Timestamp,Flat,Point,Pit,Spare
    2026-02-03T12:00:00-06:00,89,84,227,
    2026-02-03T12:01:00-06:00,90,85,229,

Each mode has a daily SQLite snapshot under data, retaining 14 per mode. Copy snapshots to separate private storage for disk failure protection. Stop the app before restoring. Move the current database and its -wal and -shm sidecars aside together, copy a snapshot to data/live.db or data/demo.db and restart. Verify photos, events and counts. Never commit data or exports.

## Deployment after local testing

Use one always-on process with automatic restart and persistent local disk. Run as an unprivileged service account with access only to required files. Disable sleep. This build binds to loopback with no application login. Do not expose the port publicly. For iPhone use a private authenticated HTTPS proxy on the same host, for example Tailscale Serve restricted to your devices. Forward to 127.0.0.1:8787. Set PUBLIC_HOST to the exact proxy hostname if it preserves Host. In iPhone Safari open the private URL, use Share → Add to Home Screen. The app needs connectivity for live data. Host choice and iPhone installation remain deployment steps.

## Development

Run `python -m unittest -v`. devices.py adapters implement read() returning normalized per-channel records. journal.py owns storage, session detection and plans. app.py schedules polling, backups and same-origin HTTP routes. Future GMG ingestion should use its own source identity and distinguish actual pit from setpoint. Home Assistant can later consume a dedicated authenticated read-only status endpoint. Neither integration is active.
