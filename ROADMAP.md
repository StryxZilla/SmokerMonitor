# PitLog roadmap

This list tracks planned work. Check off an item only after its recovery or usage test passes on Windows.

## First priority — recover an interrupted cook

**Today** PitLog commits readings to SQLite during the cook. An unfinished cook stays in the database and can continue on relaunch. The collector needs to be running to record. After 30 minutes without fresh telemetry, the current logic can close a cook at its last reading. Silence alone cannot tell us whether dinner is done or the PC lost power.

**Goal** A crash, Windows restart, sleep or connection failure should leave one trustworthy record of the cook.

- [ ] **Resume the same cook.** On launch, show the last saved reading and time even if the cloud is offline. Preserve the cook ID, start time, probe assignments, targets, benchmark, events, notes, photos and reminder settings.
- [ ] **Handle uncertain endings.** Resume a short interruption automatically. After a long outage or ambiguous restart, offer Resume, Finish at last reading, or Start a separate cook. Buffer incoming readings while the user decides. Never silently merge two cooks or reopen a manually finished one.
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
- [ ] Make adding iPhone photos easier without requiring a live connection to the PC. Support selecting several pictures and handling HEIC files.
- [x] Inspect recorded temperatures with a floating chart readout on hover or touch.
- [x] Adapt finish estimates to recent heating trends and disagreement among the GMG sensors.
- [ ] Evaluate final target times across completed cooks and compare prediction errors by meat and cut.

## Next — live monitoring and access

- [ ] **iPhone access during a cook.** Enable or disable a paired view from the running Windows app without restarting collection. Keep PC-only access as the default. Show who is connected and allow revocation. Review network and privacy options before implementation.
- [ ] **Probe diagnostics.** Explain why a GMG reading was excluded and show the last valid reading. Keep socket labels until physical positions are confirmed.
- [ ] **Capture quality.** Show observed reporting intervals, last successful poll and likely missing intervals. Preview archive matches before merging them into the journal.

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

- [ ] Optional always-on hosting alongside Home Assistant, while keeping standalone Windows support.
- [ ] Evaluate manual GMG temperature changes only after hardware verification and explicit approval. Keep device integrations read-only in the meantime.
