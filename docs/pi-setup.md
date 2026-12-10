# Raspberry Pi hub

## Touchscreen proof of concept

The Kivy display (`echo-sentry-display`) monitors **one shared machine with five
ESP32 microphones**. It is a native app — not a web server or browser kiosk —
rendered fullscreen at 800×480 landscape with larger touch targets. It reads the
same SQLite file as the hub directly (its own `Store` instance, read-only); runtime
internet is unnecessary. The interface is read-only and uses real telemetry, without
a demo mode.

Use the five real board IDs in `hub/deploy/hub.env.example`. The hub normalizes
each board against its own baseline, applies its existing median filter and EWMA,
then evaluates the machine every second. Shared changes are no longer subtracted:
keep `ECHO_SENTRY_DETECTOR__COMMON_MODE_REJECTION=false`.

The deployment now uses **`esp-0`, `esp-1`, `esp-2`, `esp-3`, and `esp-4`**.
The Pi hosts the **EchoSentry** 2.4 GHz Wi-Fi network at **10.42.0.1/24**;
the boards join it using their provisioned credentials. See the
[Pi deployment checklist](repository-comparison.md#pi-deployment-checklist-host-the-esp32-wi-fi-network)
for NetworkManager, MQTT, time synchronization, boot order, and verification.
The corresponding templates are in `hub/deploy/`. They must be installed on the
Pi; changing repository files does not configure a running Pi.

- At least three fresh, calibrated boards are required for an assessment.
- One board above normalized 3 produces WATCH; **three of five** above 6 for
  30 seconds produce ALARM. The quorum never shrinks when boards disappear.
- Readings must be no older than 20 seconds by both board and Pi receipt times.
  Config mismatches, machine-off exclusions, disconnected boards and uncalibrated
  readings cannot vote. Missing coverage is INSUFFICIENT DATA, not NORMAL.
- ALARM recovers to WATCH after fewer than three boards remain at or above 4 for
  30 seconds. WATCH recovers after every eligible board stays below 2.5 for
  30 seconds. Coverage gaps and process stalls reset persistence timers.
- Machine alerts use node `@machine`; individual board decisions do not page.
  Loss of coverage does not resolve an open machine alert.

Entry/recovery thresholds remain under `ECHO_SENTRY_DETECTOR__WATCH_ENTER`,
`ALARM_ENTER`, `WATCH_EXIT`, and `ALARM_EXIT`. Timing and quorum settings are under
`ECHO_SENTRY_MACHINE__*`. These are proof-of-concept settings, to be tuned with
real machine recordings. Initial calibration needs at least 100 nonconstant,
eligible normal-operation scores per board (roughly 17 minutes at the default
cadence, plus up to one minute for recalibration). During that time the display
shows Learning baseline. Start with a known normally operating machine.

Rebuild and deploy inference firmware through the existing deployment workflow
to enable local decision/threshold, boot identity and 60-second health reports.
New firmware distinguishes sequence numbers across reboots. Older firmware still
works for Pi scores, but its local decision/health display is unknown; old firmware
still reuses sequences after reboot. Clock skew is not shown as zero when unmeasured.
Real spectral-band diagnostics are not implemented and are not displayed.

Take a SQLite-consistent backup before upgrading an existing DB. The hub migrates
score deduplication to `(node, boot_id, seq)`, preserving historical rows and IDs.
Old machine history cannot be reconstructed automatically from old per-node states.
Score ranges and machine decisions persist across restarts; unavailable intervals
appear as gaps. The display reads SQLite without creating or changing the database
and shows HUB UNAVAILABLE if its heartbeat is older than five seconds.

After the hub dependencies are installed, start the screen with:

```bash
uv run --project hub --locked echo-sentry-display
```

Use the same environment/config file and DB path as the hub. Tap a board for local
decision history, raw reconstruction error/threshold, normalized evidence, audio
level, health, identity and machine alert history. Health older than two minutes or
from a different boot is labeled stale. Time windows use the Pi's local time;
the arrow buttons move by one selected window and LIVE returns to the present.

For unattended startup on Raspberry Pi OS Desktop:

1. Render `hub/deploy/echo-sentry-display.service` with the same absolute `__REPO__`
   substitution as the hub service. Install it as a **user** unit (it needs a
   graphical session, unlike the headless hub service):
   `~/.config/systemd/user/echo-sentry-display.service`, then
   `systemctl --user daemon-reload` and `systemctl --user enable echo-sentry-display`.
   It reads the same `/etc/echo-sentry/hub.env` as the hub service.
2. Copy `hub/deploy/echo-sentry-display.desktop` into
   `~/.config/autostart/echo-sentry-display.desktop`. It just runs
   `systemctl --user start echo-sentry-display.service` on graphical login — there is
   no browser/URL involved, so no kiosk script or waiting step is needed.
3. Enable desktop auto-login for the dedicated display user. Set the display to
   landscape in the Pi's screen settings and disable desktop screen blanking for an
   always-visible monitor. Raspberry Pi OS Bookworm and later default to Wayland
   (`labwc`); confirm which display server the target image actually runs before
   relying on X11-specific screen-blanking commands, since the exact command differs.

No web server, no port, and no browser are involved — `ECHO_SENTRY_DISPLAY__*`
settings (see `hub/deploy/hub.env.example`) control fullscreen mode and polling
cadence instead. Firmware flashing and installation onto the physical Pi remain
deployment steps.

The hub runs on 64-bit Raspberry Pi OS with Python 3.13, `uv`, and Mosquitto.
It receives MQTT scores and metadata, not audio. It does not expose the old
evidence HTTP listener or its HTTP health endpoint. Existing ESP32 firmware may
still attempt evidence uploads. Confirm a failed upload does not interrupt score
reporting before the pilot. This setup does not change board firmware.

## Install and configure

1. From the repository root, run `uv sync --project hub --locked` and
   `uv run --project hub --locked pytest hub/tests`.
2. Create `/etc/echo-sentry/hub.env` from `hub/deploy/hub.env.example`. Use an
   absolute DB path, real node IDs, and a DB directory writable by the service
   account. Keep credentials outside Git. Set `ECHO_SENTRY_EXPECTED_CONFIG_HASH`
   to the deployed board's MQTT `cfg` value once verified; a mismatch is stored
   but excluded from detection. Leave the machine-off floor unset until measured.
3. Install `hub/deploy/echo-sentry-hub.service` under `/etc/systemd/system/`,
   replacing `__USER__` and `__REPO__` with the service account and absolute repo
   path. Ensure the account can read the checkout and execute the venv interpreter.
   Run `sudo systemd-analyze verify /etc/systemd/system/echo-sentry-hub.service`,
   `sudo systemctl daemon-reload`, and `sudo systemctl enable --now echo-sentry-hub`.

For simulator-only tests, keep Mosquitto on loopback. For real nodes, keep a
loopback listener for the hub and add a listener on the Pi's node-facing IP.
For this deployment, explicitly configure the hotspot as `10.42.0.1/24`. Restrict
TCP 1883 and chrony UDP 123 to that network; never expose an anonymous node
listener on an uplink. Configure chrony to serve the node subnet and verify the
boards' MQTT `t` values agree with the Pi clock. Keep broker and clock settings
consistent with how the boards are already provisioned.

For a dedicated Pi with no conflicting listeners, this is a Mosquitto example
using `10.42.0.1` as the **node-facing** hotspot address. Merge it with existing
broker authentication and listener settings rather than
overwriting them:

```conf
listener 1883 127.0.0.1
listener 1883 10.42.0.1
allow_anonymous true
```

Use anonymous access only on a dedicated, isolated node network when required by
the existing firmware. In chrony's local configuration, use `allow 10.42.0.0/24`
for that example subnet; use `local stratum 10` only for an intentionally offline
Pi with a maintained clock. Restart the affected services and verify the actual
listener addresses before connecting nodes.

## Test without hardware

Use a **fresh test DB** with `ECHO_SENTRY_SIMULATION_MODE=handover` and no Teams or
Power BI URLs. Use `hub/.venv/bin/python tools/fake_node.py --handover` for numeric
scores; leave the config guard unset for this run because the fake publisher sends
`cfg=fake`. For fast tests set both the publisher `--interval` and the hub setting
`ECHO_SENTRY_DETECTOR__SCORE_INTERVAL_S` to the same value. Test mode reserves
negative score sequences and retires a node's simulated state, alerts, and queued
console notifications only after the hub stores its first eligible real score.
Do not use test mode against a historical or pilot DB.

For WAV testing, install `numpy`, `ai-edge-litert`, and `pyyaml` in the hub venv as
test-only dependencies. Install `clang++` and stage the destination firmware's
resolved `espressif__esp-tflite-micro` under `firmware/managed_components/` (for
example, copy that component from a destination `idf.py reconfigure` checkout).
Then run from the repo root:

```bash
PYTHON="$PWD/hub/.venv/bin/python" bash tools/setup_audio_ear.sh "$HOME/es-test-bundle"
hub/.venv/bin/python tools/make_test_wavs.py
hub/.venv/bin/python tools/audio_ear.py --bundle "$HOME/es-test-bundle" \
  --normal "$HOME/echo-sentry-testdata/synthetic/normal" --dry-run
```

Use the matching frontend YAML and `--model-dir` for a tuned deployment bundle.
Only use generated or public test WAVs; `tools/fetch_dcase.py` is optional.
LiteRT on the Pi is not a substitute for the ESP32 TFLite Micro compatibility check.
If the ARM64 Python 3.13 LiteRT wheel is unavailable, use numeric testing instead.
To run WAV tests as a service, render and verify `echo-sentry-ear.service` like
the hub unit. Create `/etc/echo-sentry/ear.env` with absolute `EAR_BUNDLE`,
`EAR_NORMAL`, and `EAR_MODEL_DIR` paths, then start the ear without enabling it at boot.

## Cut over and verify

1. Disable the test ear and stop the hub. Take a SQLite-consistent backup and
   archive any historical evidence according to site policy. Use a fresh pilot
   DB separate from the test databases and set simulation mode to `disabled`.
2. Start the hub. Check `journalctl -u echo-sentry-hub` and `ss -ltnp`; no Echo
   Sentry evidence listener should be bound on port 8765. Confirm real scores
   have current timestamps and the expected `cfg`, and are stored in SQLite.
3. Verify a reporting node stops and returns in the logs after missed score
   intervals. These are log events, not Teams or Power BI alerts. Never-seen
   nodes do not emit offline events. New firmware distinguishes boots using
   `(node, boot_id, seq)`. Old firmware without a boot ID can still reuse sequence
   IDs after reboot.

Keep prior data for rollback, but do not simply restart the old hub on the node
network: it would reopen evidence intake. Keep that listener isolated if a
rollback is required until the no-audio policy is verified again.
