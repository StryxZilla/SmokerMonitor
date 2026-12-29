# PitLog roadmap

This list tracks planned work. Check off an item only after its recovery or usage test passes on Windows.

**0.2.0 test build** Windows browser tests cover chart selection, event entry, ETA display, placement, photo batches, retries, photo timing and comparison. The Windows host includes optional LAN sharing and sign-in startup. Hardware, iPhone pairing and reboot tests remain open. Outdoor logging passed a sample location lookup and simulated collection. Unchecked items include partially implemented features awaiting their full acceptance tests.

## First priority — recover an interrupted cook

**Today** The 0.2.0 source build distinguishes a collector gap from continued polling with disconnected probes. Tests cover a forced process exit during a write, two reopens, buffered samples and the three recovery choices.

**Goal** A crash, Windows restart, sleep or connection failure should leave one trustworthy record of the cook.

- [ ] **Resume the same cook.** On launch, show the last saved reading and time even if the cloud is offline. Preserve the cook ID, start time, probe assignments, targets, benchmark, events, notes, photos and reminder settings.
- [x] **Handle uncertain endings.** Resume a short interruption automatically. After a long outage or ambiguous restart, offer Resume, Finish at last reading, or Start a separate cook. Buffer incoming readings while the user decides. Never silently merge two cooks or reopen a manually finished one.
- [ ] **Explain gaps.** Mark the interruption and recovery times by channel. Distinguish a disconnected probe from a stopped collector. Backfill only genuine timestamped readings from local storage, late telemetry or an imported archive. Leave unknown intervals visibly empty.
- [ ] **Recover safely.** Retry each device independently, respect API limits across restarts, keep one collector per journal and avoid duplicate samples, alerts and review reminders. Never change grill settings on recovery.
- [ ] **Offer automatic restart.** Make Windows sign-in startup and restart after a crash opt-in. Honor intentional exits and show when collection is paused.
- [ ] **Protect the journal.** Verify backups by restoring to a separate location. If the database cannot open, preserve it and offer recovery before creating a new journal.

### Recovery tests

| Interruption | Expected result |
| --- | --- |
| Force-close during a simulated write, then relaunch twice | All committed records survive. One cook resumes and no timestamp is duplicated per channel. |
| Reboot or sleep for 45 minutes with both devices unreachable | The cook remains recoverable. The app shows the gap and asks how to handle it. |
| Disconnect one device while the other keeps reporting | The working device keeps recording. Only affected channels show gaps. |
| Import the same overlapping CSV twice | Only missing readings are inserted. Existing values and notes survive. |
| Restart after finishing, before a photo reminder is due | The cook stays closed and the reminder appears once at the intended time. |

## Journal usability

- [x] Enter a local event date and time, then correct the event, channel or notes in a live or finished cook. Keep automatic records read-only.
- [x] Label per-channel sample counts as readings saved.
- [ ] Make adding iPhone photos easier without requiring a live connection to the PC. Support HEIC files.
- [x] Inspect recorded temperatures with a floating chart readout on hover or touch.
- [x] Adapt finish estimates to recent heating trends and disagreement among the GMG sensors.
- [ ] Evaluate final target times across completed cooks and compare prediction errors by meat and cut.

## Add events from the chart

- [x] Right-click a live or finished cook chart, or press and hold on a touchscreen, to open a small menu with **Add event here** and the selected time. Mark the position with a vertical guide. Keep ordinary hover and drag available for reading temperatures.
- [x] Open the existing event editor with the selected local date and time filled in. Calculate it from the visible time range, including zoomed views and cooks spanning midnight. Keep the time fixed during live refreshes and allow corrections before saving.
- [ ] Save once to the cook timeline and show a marker on the chart. Cancel without creating an event. Keep the regular Add event button available.

**Acceptance test** In the last-hour view, right-click 15 minutes before the latest reading. Let the chart refresh, then log a wrap. Verify the marker and timeline show the originally selected time. Repeat on a phone with a long press.

## Chart line visibility

- [ ] Put a labeled, color-matched checkbox beside each line in the legend on live, historical and comparison charts. Allow any combination of probes, pit temperatures, setpoints and comparison cooks. Keep the existing source buttons as shortcuts.
- [ ] Make the whole label tappable and keyboard accessible. On small screens, use a compact Lines menu with the same checkboxes.
- [ ] Update the chart scale and hover or touch readout to reflect visible lines. If all lines are hidden, show a prompt to select a line and keep the controls accessible.
- [x] Keep selections through live refreshes. Hiding a line must never affect data collection, stored history, alerts, forecasts or exports.

**Acceptance test** Show one food probe and one ambient probe from different devices. Wait for a refresh and verify both stay visible. Hide all lines, then restore one. Confirm readings continued for every channel throughout.

## Estimated completion history

- [ ] Save each forecast when new readings or target changes trigger it, even with the dashboard closed. Store the forecast time, probe, target, predicted completion time, estimated range and algorithm version. Record when an estimate becomes unavailable and why. Preserve past predictions as originally made.
- [ ] Add a **Show ETA** preference for live and historical charts. Keep the chart overlay off by default and preserve the existing live cards. Hiding estimates should not stop recording or change notification preferences.
- [ ] Show how the predicted clock time changed over the cook in a separate strip aligned with the temperature chart. Hover or tap to inspect the prediction at that moment. Mark target changes and leave gaps when a forecast was unavailable.
- [ ] Let the cook choose which food probe defines the overall ETA. Keep individual probe estimates available. Exclude ambient sensors and setpoints.
- [ ] Compare predictions with the first recorded reading at or above the corresponding target. Keep that time distinct from when recording ended. Separate target revisions and flag gaps or unreached targets instead of inventing a finish time.

**Acceptance test** Change a target mid-cook with ETA hidden, close the dashboard, then reopen the finished cook and enable Show ETA. Verify both target periods, the estimates made while the browser was closed and the difference in minutes between a prediction and the observed target crossing.

## Probe placement and prediction accuracy

- [x] Let users optionally classify each channel by role (food, ambient, built-in pit, setpoint or unknown). Keep physical socket identity separate. Never infer a confirmed position from a socket number.
- [ ] For food probes, record the piece, insertion location and depth if known. For ambient probes, record rack, zone (for example back-left or front-right) and which piece they sit near. Allow several pieces and probes in one cook.
- [ ] Suggest the last setup for that smoker, save a snapshot per cook and timestamp any moves. Replacing a probe or moving it between pieces should start a new trend segment without rewriting earlier readings.
- [ ] Test whether pairing food probes with nearby ambient readings improves forecasts over the current pooled estimate. Keep a fallback for unknown placement or missing sensors. Keep setpoints out of measured temperatures.
- [ ] Replay completed cooks using only information available at each forecast time. Compare timing error, range coverage and how often an ETA was available on separate held-out cooks before changing the default model.

## Next — live monitoring and access

- [ ] **iPhone access during a cook.** Enable or disable a paired view from the running Windows app without restarting collection. Keep PC-only access as the default. Show who is connected and allow revocation. Review network and privacy options before implementation.
- [ ] **Probe diagnostics.** Explain why a GMG reading was excluded and show the last valid reading. Keep socket labels until physical positions are confirmed.
- [ ] **Capture quality.** Show observed reporting intervals, last successful poll and likely missing intervals. Preview archive matches before merging them into the journal.

## Platform independence and home network access

**Product goal** Install PitLog once on a computer at home. Start a cook on a PC, check the same live chart from a phone and add photos from a tablet. Everyone uses the same journal. Closing a browser should never stop collection.

### First milestone — simple local use

- [ ] Keep a single collector and journal on the host. Separate the collector and web interface from platform-specific launchers, startup behavior, file locations and credential storage. Keep the standalone Windows experience working. Validate portable packaging for Linux and macOS before claiming support.
- [ ] Provide one responsive browser interface for iOS, Android, Windows, macOS and Linux. Support touch and mouse. Offer home-screen installation where supported, with ordinary browser access as the baseline.
- [ ] Add an optional **Home network** setting. Pair from a QR code or a short local address with host approval. Make the connection status, paired devices and revoke button easy to find. Explain any network permissions before changing them. Keep existing PC-only installations private until enabled.
- [ ] Support joining during a cook without restarting the collector. Share live readings, events, photos and edits across screens. Detect conflicting edits and prevent duplicate actions on reconnect. Keep device credentials on the host.
- [ ] Keep local features usable during an internet outage without requiring a PitLog account. Show stale data for cloud-dependent devices. Continue collecting from reachable local devices. Distinguish lost internet from a lost connection to the host.

**Acceptance test** Start a cook on Windows, pair a phone on home Wi-Fi, add a photo, close both browsers and reopen from another computer. Verify one continuous cook, one copy of the photo and no extra polling. Repeat with the internet disconnected, then restore it and verify recovery. Test on real iPhone and Android devices.

### Later milestone — optional access away from home

- [ ] Offer authenticated, encrypted remote access as a separate opt-in. Favor an outbound connection from the home host without public inbound ports. Keep the journal local by default. Explain what any intermediary can see and how to disable access.
- [ ] Start with remote viewing. Evaluate remote editing separately. Remote access never grants permission to operate cooking equipment.
- [ ] Verify that disabling remote access or losing the remote service leaves home-network access and collection working. Review privacy, costs and setup effort before choosing a provider.

## Design principles for different equipment

Apply these guidelines as features change. Preserve existing Windows setups, saved preferences, channel labels, journal history and launch behavior. Adding equipment should be optional and should never require a new server.

- **Keep brands in adapters.** Each integration handles its own authentication, discovery, polling budget, units and failure modes. The journal, charts, alerts and estimates consume common observations. Keep credentials local. A failing adapter must not block another collector.
- **Identify the source separately from its job.** Use a stable device identifier and channel identifier for each stream. Record the measurement time, receipt time, units and quality. Let the user assign roles such as food, chamber, ambient or setpoint. A socket can hold an ambient probe today and a food probe tomorrow. Never treat a setpoint as measured heat.
- **Remember the setup per cook.** Snapshot roles, labels and equipment when recording. Compare matching roles and allow manual mapping when mirroring a cook across devices. Preserve the original source and never silently apply a food target to an ambient probe.
- **Show only what is available.** Build cards and controls from the configured devices and their capabilities. A probe-only setup should work without a grill panel. A configured grill that goes offline should dim with an explanation. Keep setup choices in Settings.
- **Scale without losing data.** Collect once per device regardless of dashboard count. Deduplicate by source and measurement identity. Keep full-resolution samples for export and analysis. Limit chart queries to the visible time range and preserve peaks and gaps when reducing points for display.
- **Keep monitoring read-only by default.** Any future physical controls require separate authorization and verified support for the model. Local targets remain independent of device commands.

### Before adding another brand

- [ ] Test the existing Signals and GMG layout unchanged, including old journals, backups, alerts and recovery. Map existing numeric channel IDs explicitly and verify sample counts before any migration.
- [ ] Test a thermometer alone, two devices with a channel 1, and a simulated grill reporting only pit temperature. Confirm missing sensors and different polling intervals do not break estimates or comparisons.
- [ ] Evaluate Traeger as a candidate only after checking supported access, model compatibility and available measurements. Use a simulated adapter first. This is not a claim of current Traeger support.

## Later — ideas to evaluate

- [ ] **Multiple photo uploads (low priority).** Select several photos at once on desktop or mobile and add them to one cook in a single action. Support the gallery, cook details and post-cook review. Show progress and let users retry failed photos without duplicating successful uploads.

- [ ] **Outdoor temperature by ZIP code (low priority).** Offer an optional ZIP or postal code in Settings. Confirm the matched location and cache its approximate coordinates locally. Explain what gets sent to the weather provider. Evaluate [Open-Meteo geocoding](https://open-meteo.com/en/docs/geocoding-api) and [weather data](https://open-meteo.com/en/docs) under its [free noncommercial terms](https://open-meteo.com/en/pricing). During cooks, save timestamped outdoor air temperature estimates with source and units, roughly every 15 minutes. Keep outdoor weather distinct from smoker ambient probes. Offer a chart toggle and cook summary for comparisons. Skip unavailable weather without interrupting collection or filling gaps with invented readings.

- [ ] **Photo timestamps (low priority).** Optionally link a photo to a moment in a live or finished cook. Suggest the time taken when available, allow manual selection or correction, and let photos stay untagged. Show a small camera marker on the chart that opens the photo alongside the readings at that time.

- [ ] Optional always-on hosting alongside Home Assistant, while keeping standalone Windows support.
- [ ] Evaluate manual GMG temperature changes only after hardware verification and explicit approval. Keep device integrations read-only in the meantime.
