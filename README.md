# PitLog • personal smoker journal

## Testing the 0.2.0 source build

The existing release download may be older. Keep a private backup of the whole data folder with PitLog closed before upgrading. Use one collector per journal.

* After a collector gap of 30 minutes or more, review the interrupted cook before combining incoming readings. Resume it, finish at the last saved reading or separate the new cook. Regular polls showing disconnected probes can still end a cook automatically. Missing temperatures cannot be reconstructed from a current value. Use a timestamped archive for backfill.
* Windows sign-in startup is optional. When enabled, the packaged launcher can retry a crashed collector up to three times. Closing PitLog normally stops collection. Keep the PC awake.
* Open **Lines** to choose traces and an optional ETA probe. Right-click or long-press the chart to log an event at that time. Forecast history begins with new recordings. Placement labels describe the current cook. The two GMG ambient sockets remain numbered until identified.
* After finishing, keep the dashboard open or return when the review is due. Select multiple pictures in one batch. For local Python photo support install `python -m pip install pillow-heif==1.9.0`. The Windows build includes HEIC support. The public demo uses browser-supported images and simulated data.
* Outdoor temperature is off by default. A host-side lookup sends the submitted postal code to [Open-Meteo](https://open-meteo.com/). Selecting a location sends rounded coordinates during cooks for a modeled outdoor temperature about every 15 minutes. See [usage terms](https://open-meteo.com/en/pricing) for non-commercial access. Weather failures leave the smoker collector running.


A single-user Python 3.11+ application with SQLite and a mobile web interface. No required pip dependencies for demo or Signals. All device operations are read-only. Keep native alarms on and verify temperatures independently. No grill control, remote notifications or safety decisions.

[Download PitLog for Windows](https://github.com/StryxZilla/SmokerMonitor/releases/latest/download/PitLog.exe) · [Release notes and checksum](https://github.com/StryxZilla/SmokerMonitor/releases/latest) · [Try the interactive demo](https://stryxzilla.github.io/SmokerMonitor/)

[Feature roadmap and cook recovery plan](ROADMAP.md)

## Windows quick start

Save the unsigned executable in a folder of its own. No Python installation is needed. Enter your own ThermoWorks Cloud API key in the Windows app. The web demo uses simulated readings and stores edits in your browser.

Double-click **PitLog.exe** in a writable folder. The dashboard opens in your default browser after connection. Keep the collector window open. No inbound firewall rule, phone or Home Assistant setup is needed. The journal and Windows-encrypted key stay under data/ next to the executable. Never share this directory. Update by replacing just the executable with the app closed. Run PitLog.exe --manage-key to change the saved key.

From source use Start-Live.cmd. To build a portable executable on Windows with Python 3.12 and Tk, run the following in a clean virtual environment from this folder.

    python -m pip install pyinstaller==6.22.3 segno==1.6.6 gmg-local==0.3.1 pillow-heif==1.9.0
    python build_windows.py
    .\PitLog.exe --self-test

The packaged self-test checks TLS initialization offline. PitLog.exe --check-cloud uses the saved key for a rate-limited account and four-channel check. Run only with the collector closed. Exit code zero means both calls succeeded.

## Simulation

From this folder run `python app.py` or double-click Start.cmd on Windows. Open http://127.0.0.1:8787/ and keep the terminal open. Stop with Ctrl+C. Demo mode creates synthetic brisket sessions in data/demo.db. To reset the simulation, stop the app and move the demo.db file and any matching -wal and -shm files together to a separate private folder. The live database is independent.

* Open Settings → Signals to set a target and visual high or low alerts. These settings do not change native alarms. The foreground Live screen refreshes every ten seconds. Times use the browser’s zone. The Windows collector and phone alerts share a forecast. It blends median temperature slopes over 4, 8 and 15 minutes with the most weight on recent readings. Continuous measured GMG temperatures provide a heat-loss adjustment. If the pit and mean ambient readings differ by over 35°F, the pit gets more weight. Setpoints never substitute for measurements. The range reflects trend changes, early data and sensor disagreement. It is an estimate, not a calibrated confidence interval. Stalls, changing settings and carryover can invalidate it.
* Use **Journal → Plan next** to name the next manual or automatically detected cook. Pick a finished entry to copy its meat, method, equipment and channel settings. Check assignments before relying on them. **Pick cook** applies a template to a recording already underway. Events, photos, reviews and ratings stay with the original. Details lets you refine the new recipe or add photos.
* **Settings → After the cook** sets the delay for future finishes from zero to 10,080 minutes. Default 30 minutes. Automatic endings count from detection. The in-app banner persists across restarts until reviewed. Use it to take a photo, rate the meal and record comments. Save a blank review to dismiss. PitLog opens the review when due in a visible dashboard if no other cook or dialog is active. Later keeps the banner. Gallery uploads leave the reminder active. Saving a review, rating, tasting notes or lessons completes it.
* Journal searches text and displayed dates. Choose a finished cook to edit or download JSON with points, notes, events and photos. Compare aligns two sessions at elapsed zero. Check that the selected channel means the same thing in both. Gaps over two minutes break lines.

## Connecting one Signals

Stop demo first. Run `python app.py --check` to query /api/v1/me. Enter the key only in the hidden terminal prompt. The check prints recognized numeric quota fields only. Confirm the plan supports at least four requests per minute and 3,000 per day before proceeding. Check the Cloud account if the limits are absent. The account check stores the advertised polling limits. Wait at least 21 seconds, then run `python app.py --live`. For a service inject THERMOWORKS_KEY from a protected secret store. Never put the value in a command, browser, source file, screenshot or issue.

Compare labels, units, alarm states and timestamps against the native display before relying on this build. The adapter follows the supplied API field descriptions and still needs physical validation. It expects exactly one device identified by Signals in model or type and stable channel numbers 1–4. A replacement device needs a separate database. Unknown statuses fail closed. Only explicit normal readings with known units and lastTelemetrySaved within 90 seconds (10 seconds future tolerance) count. Raw timestamps and alarm metadata stay in SQLite. Never uses fan setpoint as pit telemetry.

Use **Live → Cook options → Targets & alerts** to edit four probe targets, high and low limits and the smoker goal during a cook. PitLog logs adjustments in the timeline. Changes affect this cook only. The ThermoWorks API is read-only. Use Signals or its native app for device alarms.

**Saved readings** shows counts and internal gaps longer than two minutes for Signals or one minute for GMG. Counts cannot establish completeness before the first or after the last reading. Manual starts include up to two minutes of unassigned samples since the previous cook. Delayed valid readings are archived at their original timestamp when they match the current cook or one finished within 30 minutes. They never become live values. No interpolated points are stored.

GET /api/v1/devices polls every minute when disconnected and idle. Planned or active cooks and connected probes use a minimum 16-second interval, increased as required by the account recommendation and per-minute limit. PitLog reserves enough calls for approximately minute-by-minute coverage through the remaining rolling day and slows when needed. It uses at most 97% of the reported daily allowance, capped at 2,900 on the free tier. Other clients can use the same quota. Every distinct fresh channel timestamp received is saved even if the temperature stays flat. The API only returns current readings, so missed transmissions cannot be reconstructed. Keep the PC awake. Cook notes show counts by channel. Use Merge CSV on a finished cook with an overlapping normalized file for that cook only. It preserves existing samples, notes and photos and expands the cook to include the file.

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

Run `python -m unittest -v`. devices.py adapters implement read() returning normalized per-channel records. journal.py owns storage, session detection and plans. app.py schedules polling, backups and same-origin HTTP routes. Home Assistant can later consume a dedicated authenticated read-only status endpoint. Home Assistant is not connected.

## Choosing a cook

Pick cook attaches a recipe to the current session. Journal → Plan next queues it for the next recording. Optional Meat and Cut selectors narrow prior cooks independently or together. When a category is missing, the picker looks for known terms in the title and meat details. Edit older entries to correct missing or ambiguous categories. Leave both filters open to see everything.

## Green Mountain Grills (optional)

Install the [local Wi-Fi client](https://github.com/y3klab/gmg-local) with `python -m pip install --target data/vendor gmg-local==0.3.1`. The adapter calls only discovery and status. Run `python app.py --gmg-only` without a Signals key or `python app.py --live` for both. Both use live.db. Stop any previous instance before switching modes. Demo generates separate synthetic grill readings.

The computer and powered grill need local Wi-Fi reachability. Discovery requires exactly one compatible grill. Set GMG_IP to its local address in the service environment for directed discovery. Automatic retries run every minute while unavailable, and status is requested every 10 seconds while cooking. Server-mode and controller compatibility need physical verification. No grill settings are sent.

Switch graphs on Live or in a journal entry. Compare shows session duration and arithmetic mean of the selected samples. JSON channel IDs 5–8 indicate pit, probe 1, probe 2 and setpoint respectively. The setpoint cannot trigger detection. GMG readings use receipt time. Missing data is excluded. Ambient values outside 1–525°F are suppressed as suspect because unplugged readings vary by controller. Confirm both sockets against the grill before trusting labels. Settings → Probe labels applies globally, including past cooks. Keep the sockets consistent and use event notes to document changes.


GMG availability is checked independently. Off, unreachable or stale readings dim the panel. Recorded traces remain available for inspection. On the public demo only, use Settings → GMG → Simulate GMG offline to try this. Run `node test_forecast.cjs` for the estimation checks.

## Windows source launcher and optional phone test

Use **Start-Live.cmd** on the host PC. Close any running demo on port 8787 first. The launcher needs Python 3.11+ with Tk and installs segno 1.6.6, gmg-local 0.3.1 and pillow-heif 1.9.0 into the ignored data/vendor folder on first use. The desktop window is the only place to enter the ThermoWorks key. Remember on this PC is enabled by default in the Windows launcher. Windows DPAPI encrypts the key for your current Windows account in data/thermoworks.dpapi. Start-Live.cmd reconnects with the saved key or opens an already running dashboard. Use Manage-Key.cmd to replace or forget it. Forgetting leaves the running collector connected until closed. Do not copy this file to the Dell. Configure the key separately there. Uncheck Remember on this PC before connecting for a session-only test. Avoid saving it in files or browser storage.

1. Power up Signals, connect a probe and check that it is transmitting. Confirm that your account allows the polling budget above. Select Connect Signals and wait for the account check plus the 22-second delay before the device request.
2. Open the PC dashboard. Confirm the channel numbers, current temperatures, freshness and unplugged states against Signals. The GMG need not be running. Use an unplugged probe test before relying on the journal.
3. Choose **Home network** in the running Windows collector to pair a phone. Stop sharing revokes access. PitLog makes no firewall changes. Use only on a trusted home Wi-Fi network. This test uses **unencrypted HTTP** and a per-run one-time link to pair one browser. A paired browser can read and edit the entire live journal. Keep the code private. No port forwarding, remote access, Tailscale or public hosting is required. The listener binds the chosen private IPv4 address on TCP 8788 and permits only the same /24 segment. Pair in Safari and leave the host awake. Generating a new code invalidates the previous browser. Closing the app stops both listeners. For permanent deployment use authenticated HTTPS.
4. If Safari cannot reach the PC, check that both devices are on the same non-guest network, have matching first three IPv4 components, and the PC address shown is its Wi-Fi adapter. A Windows firewall prompt may require allowing Python on the private home network. Never disable the firewall. An administrator can restrict inbound access to the specific Python executable, TCP 8788, the private Wi-Fi interface and the iPhone's private IP. An unpaired visit to the displayed address with http:// should return a pairing message. A timeout before that message points to routing or firewall restrictions.
5. To move to another host, stop the desktop collector, back up live.db and its matching sidecars together, and verify an offline restore. Keep only one collector running against the account.

Journal → Gallery browses photos by cook. Tap a photo for a larger view or its title to see notes. The standalone GitHub Pages simulation stores changes in that browser only. It never synchronizes to the private journal. Pick cook or Plan next offers independent probe targets and a planning-only smoker goal. Selected benchmarks supply defaults. Probe and smoker targets never write to the hardware, and custom alert limits stay separate.

## Optional free iPhone alerts

Install [ntfy for iOS](https://apps.apple.com/us/app/ntfy/id1625396347) and allow notifications. After Signals connects, open **iPhone alerts** in the Windows collector. Subscribe in ntfy with the + button using the displayed topic on ntfy.sh. The QR contains plain topic text. Use iOS Scan Text or copy the topic exactly. Tap **Send test alert** on Windows, verify delivery on your phone, then check **Enable iPhone alerts** and save. Uncheck and save to stop. Leave the collector running with internet access. Safari can stay closed.

The free public ntfy.sh service and push infrastructure process generic alerts. Anyone who knows the topic can read or spoof them. Keep the topic private. Windows encrypts the random topic locally in data/notifications.dpapi. No ThermoWorks key, measurements, recipe, cook title or photos are included. To change topics, disable alerts, close the app, remove only notifications.dpapi, restart and subscribe again.

Each configured probe target, limit, finish estimate and smoker deviation direction alerts once per cook per setting value. Defaults are 15 minutes lead and 25°F either side of the smoker goal, using the mean of available GMG ambient probes or the pit sensor. Estimates need a rising trend. Set the review delay in dashboard Settings before finishing. Reminders due before enabling are skipped. Failed sends retry after two minutes if still relevant. Alerts can be delayed or missed. Keep native alarms enabled.

Source tests require segno from the Windows launcher dependencies.
