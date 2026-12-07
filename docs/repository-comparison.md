# Repository comparison

Compared on December 7, 2026. This document describes the current local working
copy, including uncommitted source changes, against
[aabuyazid/echo-sentry](https://github.com/aabuyazid/echo-sentry).

## Exact versions and scope

| Item | Version |
| --- | --- |
| Reference repository | `https://github.com/aabuyazid/echo-sentry` |
| Reference branch | `main` |
| Reference commit | `7842da81aeec6981043c1468466bd999a579ea54` |
| Local origin | `git@github.com:ai2860_ATT/echo-sentry.git` |
| Local branch | `main` |
| Local HEAD | `3ee07e7d52a813f15e8f162f617c43648f6a633d` |

The comparison uses file contents at those commits plus the local working-copy
changes. Git found no common ancestor between the two branches, so this is a
snapshot comparison; it does not establish which history descended from which.

The committed local snapshot differs from the reference in **68 files**, with
6,415 inserted lines and 191 deleted lines. Including the current uncommitted
project changes gives **91 changed or added files**, with 9,570 inserted lines
and 915 deleted lines. These counts include lockfiles and tests.

The working copy has 26 modified tracked files and 13 new project files beyond
local HEAD. The separate `pi_files_email/` directory contains 41 flattened copies
of hub files for emailing. It is a packaging convenience, excluded from the
91-file source comparison. Virtual environments, caches, generated builds,
`.setup/` verification resources, and this comparison document are also excluded.

## Main functional differences

| Area | Reference snapshot | Current local working copy |
| --- | --- | --- |
| Operator workflow | Toolchain-oriented setup and firmware bring-up instructions | Guided Windows menu for setup, board naming, labeled recording, tuning, deployment, and hub demonstration |
| Training | Existing training implementation and placeholder-model bring-up | Additional session-aware training pipeline, pooled or single-node tuning, and validated deployment bundles |
| Pi interface | Headless hub; no touchscreen dashboard | Local NiceGUI touchscreen dashboard and Chromium kiosk startup |
| Alarm decision | Per-node detector results feed alerting | Pi combines eligible sensor results into one machine decision; machine events feed alerting |
| Common-mode processing | Subtracts the cross-node median when enough nodes report | Disabled by default because all microphones monitor the same machine; remains configurable |
| Health/status | Validates messages without storing them for a dashboard | Persists health/status and shows freshness, coverage, and board diagnostics |
| Score deduplication | Node and sequence number | Node, boot identity, and sequence number |
| Audio evidence intake | Starts the hub's evidence HTTP listener | Active hub runtime processes scores/metadata without starting that listener |

## Pi deployment checklist: host the ESP32 Wi-Fi network

The selected topology is now **Pi-hosted Wi-Fi**, with five boards named
**`esp-0`, `esp-1`, `esp-2`, `esp-3`, and `esp-4`**. These names are the node
identities in MQTT payloads/topics and the hub allowlist, not fixed IP addresses.

```text
esp-0 .. esp-4 -- 2.4 GHz Wi-Fi --> Pi wlan0: 10.42.0.1
                                       | MQTT broker: TCP 1883
                                       | NTP/chrony: UDP 123
                                       + Python hub -> SQLite -> local display
```

### Changes made in this repository

- Hub defaults and `hub/deploy/hub.env.example` now expect `esp-0` through
  `esp-4`. The GUI obtains board names from that same configuration.
- The naming prompt defaults to `esp-0`; recording/deployment examples and hub
  test fixtures use the new names. Numeric/WAV test publishers generate the same
  zero-based names, while pilot simulation remains disabled.
- `hub/deploy/echo-sentry-ap.nmconnection` defines a NetworkManager access point:
  SSID `EchoSentry`, WPA2 personal, 2.4 GHz, Pi IP `10.42.0.1/24`, and DHCP.
  Its `__WIFI_PASSWORD__` value is a placeholder to replace on the Pi.
- `echo-sentry-node-network.service` explicitly activates that connection at
  boot so Mosquitto can wait until the node-facing address exists.
- `mosquitto-node-network.conf` supplies loopback and hotspot MQTT listeners.
  `chrony-node-network.conf` supplies the offline pilot's time-server settings.
- Firmware already defaults to hub address `10.42.0.1` and MQTT port `1883`;
  those values remain appropriate. Stored NVS settings can override them.

The templates are not installed automatically. The following steps must be
performed **on the physical Pi**, from its local terminal/touchscreen or another
available administrative connection. SSH and GitHub access are not required if
the files have already been transferred.

### 1. Prepare Raspberry Pi OS and its wireless interface

Use 64-bit Raspberry Pi OS Desktop with NetworkManager and an AP-capable Wi-Fi
adapter. Check the actual interface name with `nmcli device status`; the supplied
profile assumes `wlan0`. Set the correct Wi-Fi country in `sudo raspi-config`.
Choose a different subnet throughout these instructions if `10.42.0.0/24`
conflicts with another attached network, including updating board provisioning.

Install the required OS packages through the Pi's available package source:

```bash
sudo apt update
sudo apt install network-manager dnsmasq-base mosquitto mosquitto-clients chrony
```

If the company network blocks package downloads, these packages and their
dependencies need an approved mirror or an offline bundle for the Pi's OS and
architecture. Copying this repository alone does not install them. Do not run a
separate hostapd/dnsmasq setup on the same interface alongside this profile;
NetworkManager manages the access point and its DHCP service here.

The onboard Wi-Fi interface will be used for the ESP32 hotspot. Activating it
replaces a client Wi-Fi connection on that interface, so perform this step from
the local Pi screen if that connection is your current access path.

### 2. Install and activate the hotspot

Run these commands from the transferred repository root on the Pi:

```bash
sudo install -m 600 hub/deploy/echo-sentry-ap.nmconnection \
  /etc/NetworkManager/system-connections/echo-sentry-ap.nmconnection
sudoedit /etc/NetworkManager/system-connections/echo-sentry-ap.nmconnection
```

Replace `__WIFI_PASSWORD__` with a chosen WPA2 passphrase of 8 to 63 characters;
use the identical SSID/passphrase when provisioning all five boards. Adjust
`interface-name` if the adapter is not `wlan0`. Keep real credentials out of Git
and emailed source copies. Then activate the profile:

```bash
sudo nmcli connection reload
sudo nmcli connection up echo-sentry-ap
ip -4 address show dev wlan0
```

Confirm `10.42.0.1/24` appears. NetworkManager's `shared` IPv4 method supplies
DHCP; boards receive their own addresses automatically. It also enables
forwarding/NAT if the Pi has an upstream connection. This pilot needs no upstream
internet; if Ethernet or another uplink stays connected, configure forwarding
restrictions with the network administrator rather than assuming the hotspot
is isolated. See [NetworkManager's IPv4 settings](https://networkmanager.dev/docs/api/latest/settings-ipv4.html).

### 3. Make hotspot startup precede the MQTT listener

```bash
sudo install -m 644 hub/deploy/echo-sentry-node-network.service \
  /etc/systemd/system/echo-sentry-node-network.service
sudo install -d /etc/systemd/system/mosquitto.service.d
sudoedit /etc/systemd/system/mosquitto.service.d/echo-sentry-network.conf
```

Put the following in the Mosquitto drop-in:

```ini
[Unit]
Requires=echo-sentry-node-network.service
After=echo-sentry-node-network.service
```

This ordering avoids a boot race where Mosquitto tries to bind `10.42.0.1`
before the hotspot has created that address. The NetworkManager profile also
has autoconnect enabled.

### 4. Configure the Pi's MQTT broker

For a dedicated Pi with no conflicting broker listeners:

```bash
sudo install -m 644 hub/deploy/mosquitto-node-network.conf \
  /etc/mosquitto/conf.d/echo-sentry.conf
```

The supplied file contains:

```conf
listener 1883 127.0.0.1
listener 1883 10.42.0.1
allow_anonymous true
```

Merge these settings if Mosquitto already has custom listeners; do not duplicate
listeners or overwrite an existing authentication setup. This matches the current
ESP32 client, which uses plain MQTT without broker credentials or TLS. Restrict
node access to the dedicated hotspot. If a firewall is enabled, allow DHCP
(UDP 67 from hotspot clients), MQTT (TCP 1883), and NTP (UDP 123) on that
interface/subnet. Keep the anonymous MQTT listener off uplink interfaces.

### 5. Let the ESP32s synchronize their clocks with the Pi

Merge `hub/deploy/chrony-node-network.conf` into `/etc/chrony/chrony.conf`, or an
included configuration file, exactly once:

```conf
allow 10.42.0.0/24
local stratum 10
```

`local stratum 10` is for this intentionally offline pilot: it permits chrony
to serve the Pi's clock without an external time source. Set the Pi's clock
correctly before starting the pilot and maintain it across offline power cycles,
for example with a battery-backed RTC. This setting does not establish accurate
UTC on its own. The boards already request SNTP from their configured `hub_host`.
Incorrect source timestamps can make readings ineligible for machine consensus.

Start the services and load the broker/time settings:

```bash
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/echo-sentry-node-network.service
sudo systemctl enable --now echo-sentry-node-network.service
sudo systemctl enable --now mosquitto chrony
sudo systemctl restart mosquitto chrony
```

### 6. Install the hub and display with the new node identities

Follow [pi-setup.md](pi-setup.md) to install Python 3.13 and the locked hub
dependencies, create a writable database directory, render the hub/display
service templates with the actual user/repository paths, and install kiosk
autostart. Both services must read the same `/etc/echo-sentry/hub.env`, including:

```dotenv
ECHO_SENTRY_NODE_IDS='["esp-0","esp-1","esp-2","esp-3","esp-4"]'
ECHO_SENTRY_MQTT__HOST=127.0.0.1
ECHO_SENTRY_MACHINE__QUORUM=3
ECHO_SENTRY_DETECTOR__COMMON_MODE_REJECTION=false
ECHO_SENTRY_SIMULATION_MODE=disabled
ECHO_SENTRY_DISPLAY__HOST=127.0.0.1
ECHO_SENTRY_DISPLAY__PORT=8080
```

The hub uses loopback because it runs on the same Pi as Mosquitto. The boards
use `10.42.0.1`. Restart the installed hub and display after editing their
configuration:

```bash
sudo systemctl restart echo-sentry-hub echo-sentry-display
```

The new default does not override an existing `ECHO_SENTRY_NODE_IDS` setting;
replace the old names in the Pi's actual environment/configuration. Existing
database history retains its original node identities. Take a backup and use
a fresh pilot database for the renamed deployment if old and new identities
must remain separate; the new names require baseline learning.

### 7. Confirm board provisioning matches the hotspot

The boards have already been renamed. Verify these stored settings on each
board rather than renaming them again:

| Stored setting | Required value |
| --- | --- |
| `node_id` | One distinct ID: `esp-0`, `esp-1`, `esp-2`, `esp-3`, or `esp-4` |
| `wifi_ssid` | `EchoSentry`, or the SSID chosen in the Pi profile |
| `wifi_pass` | The matching hotspot passphrase |
| `hub_host` | `10.42.0.1` |
| `mqtt_port` | `1883` |

Changing the hub allowlist does not provision board Wi-Fi settings. Use the
existing board provisioning process if the stored SSID, password, or hub address
differs. Inference firmware must have a deployment bundle bound to the board's
current name: rebuild/deploy for `esp-N` if an older bundle is bound to `es-0N`.
Renaming a model file or editing its identity metadata is not a substitute for
the validated deployment workflow.

### 8. Verify the complete connection, including after reboot

```bash
nmcli connection show --active
ip -4 address show dev wlan0
systemctl status echo-sentry-node-network mosquitto chrony \
  echo-sentry-hub echo-sentry-display
ss -ltn | grep ':1883'
ss -lun | grep ':123'
date -u
chronyc tracking
mosquitto_sub -h 127.0.0.1 -t 'echo-sentry/v1/+/score' -v -C 5 -W 90
journalctl -u echo-sentry-hub -n 50 --no-pager
```

Verify all five unique topic IDs over repeated messages; five received messages
alone do not prove five distinct boards. Each board should publish a score about
every ten seconds. Confirm topics and payload `node` fields match `esp-0` through
`esp-4`, timestamps track the Pi clock, and the dashboard displays the renamed
boards. Health arrives approximately once per minute. Allow baseline calibration
before expecting eligible votes or a normal machine assessment.

Reboot the Pi and repeat the network, listener, telemetry, and local-screen checks
to verify unattended startup. These hardware checks have not been performed from
this Windows workspace. The firmware's legacy HTTP evidence-upload attempts also
remain a separate unfinished path; the current Pi hub does not accept them.

## Windows recording, training, and deployment

These capabilities are already in local HEAD, independently of the uncommitted
touchscreen work:

- `start.ps1`, `start.cmd`, and `tools/guided.py` provide the guided workflow;
  `docs/windows-setup.md` documents setup and operation.
- Board naming writes an explicit node identity to NVS. Serial capture verifies
  the board identity and retains recording labels and session integrity metadata.
- New training modules cover sessions, candidate architectures, tuning,
  deployment export, and progress output. Training supports one node or pooled
  recordings from multiple nodes, with whole-session splits and normal-only
  model fitting.
- Optuna searches frontend/model configurations. Candidates undergo int8
  conversion and native TFLite Micro compatibility checks; deployment packages
  model weights, normalization, frontend configuration, identity, and threshold.
- Firmware validates the selected bundle and rejects incompatible node identity,
  frontend fingerprint, model operators, tensor layout, or normalization.
- Native toolchain helpers and frontend golden checks support agreement between
  training features and firmware features. Additional tests exercise capture,
  naming, sessions, pooling, tuning, and Windows launchers.

The existing firmware's local anomaly comparison also changes from `>= threshold`
to `> threshold`, matching the trained threshold evaluation used here.

## Pi hub and touchscreen

The committed local Pi work adds systemd deployment templates, Pi setup
instructions, score-only operation, configurable simulation/handover safeguards,
offline logging, and numeric/WAV test tools. Test handover can retire simulated
node state once accepted real scores arrive. The retained `evidence.py` module
does not mean that the current hub starts an evidence HTTP server.

The current uncommitted proof of concept adds:

- `hub/src/echo_sentry_hub/dashboard.py` and `dashboard.css`: a read-only NiceGUI
  interface designed for an 800 by 480 landscape Pi touchscreen. NiceGUI replaces
  the initially proposed Streamlit interface.
- `display_data.py`: read-only SQLite queries and history preparation, preserving
  missing-data gaps and numeric extrema during downsampling.
- `machine.py`: shared-machine consensus evaluated once per second, including
  freshness checks, fixed quorum, timed hysteresis, and persisted machine history.
- Deployment files for the display service and fullscreen Chromium startup.
  The display defaults to `127.0.0.1:8080` and serves its assets locally.

The main graph shows the Pi's filtered `NORMAL`, `WATCH`, or `ALARM` decision.
Selecting a board exposes its local decision history, raw reconstruction error
and threshold, normalized evidence, audio level, and health. History controls
offer 15 minutes, one hour, 24 hours, and seven days, with window navigation and
a return to live data.

### Shared-machine decision rules

The example deployment configures five microphones monitoring one machine:

- At least three fresh, calibrated, eligible sensors are required. Readings must
  be no more than 20 seconds old by both source and receipt timestamps.
- One eligible normalized signal at or above 3 can enter `WATCH`.
- Three eligible signals at or above 6 for 30 seconds enter `ALARM`.
- `ALARM` recovers to `WATCH` when fewer than three signals remain at or above 4
  for 30 seconds. `WATCH` recovers to `NORMAL` when all eligible signals remain
  below 2.5 for 30 seconds.
- Missing quorum produces `INSUFFICIENT DATA` and preserves the last known
  decision and timestamp. Disconnects never reduce the configured quorum.
- Coverage gaps and process stalls reset persistence timers. Machine alerts use
  the identity `@machine`; individual board results remain available for diagnosis.

The Pi applies these rules to normalized, smoothed evidence. Its machine decision
is separate from each ESP32's local raw-score threshold decision.

## Firmware telemetry and database changes

The uncommitted firmware updates publish a boot identifier, local anomaly flag,
and configured threshold with scores. Health messages include current/minimum
free heap, Wi-Fi RSSI, uptime, and audio capture drops, approximately once per
minute at the default score cadence. Unmeasured clock skew is omitted. Placeholder
spectral bands are not presented as real diagnostics.

The hub adds matching payload fields, rejects nonfinite score values, and checks
configured node identity against MQTT topics and payloads. SQLite stores receipt
timestamps, eligibility, health/status messages, machine decisions, and a hub
heartbeat. A schema migration changes score uniqueness from `(node, seq)` to
`(node, boot_id, seq)` while preserving stored score IDs and rows.

Older firmware payloads remain readable, but local-decision and new health fields
can be unknown. Without a boot ID, old firmware can still reuse sequence numbers
after restarting. Historical per-node states do not automatically become historical
machine-consensus decisions. Back up an existing database before migration.

## Shared components and deployment limits

Both snapshots retain the ESP32-S3/INMP441 frontend, on-device TFLite Micro
inference, MQTT transport, SQLite hub storage, and Teams/Power BI forwarding
components. The reference's onboard debug LED implementation, its configuration,
and the OpenSpec/Claude workflow files are present unchanged in this copy.

The reference README reports hardware verification for its indicator work. That
does not establish physical validation of the new local dashboard or consensus.
After updating the node names, all 58 hub tests and nine board-naming tests passed;
Ruff passed for the hub source/tests. The hotspot profile and node configuration
were checked locally. Earlier proof-of-concept browser checks at 800 by 480 and
other viewport sizes, and a successful ESP32 firmware build, were not repeated
for this network configuration change. Physical Pi installation, hotspot/service
startup, live five-board operation, and machine-specific calibration remain
deployment work.

To deploy the current local behavior, transfer the source with its directory
structure, install the updated hub dependencies, configure the actual node IDs,
and install the hub/display services described in [pi-setup.md](pi-setup.md).
Flash compatible firmware to expose the new board telemetry. The Windows virtual
environment cannot be copied to the Pi as its Linux runtime environment, and the
flattened email directory must have its hierarchy restored before installation.

## Complete source-file inventory

The inventory below compares the reference commit with current local source.
`Added` means absent from the reference snapshot; `Modified` means content differs.
There are no deleted reference files in this comparison. Files marked added may
already be committed locally; the 13 files listed separately afterward are
currently untracked project additions.

56 added files and 35 modified files.

| Change | File |
| --- | --- |
| Modified | `.gitignore` |
| Modified | `README.md` |
| Added | `docs/pi-setup.md` |
| Added | `docs/windows-setup.md` |
| Modified | `firmware/flash.sh` |
| Modified | `firmware/main/CMakeLists.txt` |
| Modified | `firmware/main/app_main.c` |
| Modified | `firmware/main/capture_stream.c` |
| Modified | `firmware/main/detector.c` |
| Modified | `firmware/main/frontend_core.cc` |
| Modified | `firmware/main/frontend_core.h` |
| Added | `firmware/main/frontend_golden.cc` |
| Added | `firmware/main/frontend_golden.h` |
| Modified | `firmware/main/inference.cc` |
| Added | `firmware/main/model_contract.h` |
| Modified | `firmware/main/models/README.md` |
| Modified | `firmware/main/provisioning.c` |
| Modified | `firmware/main/provisioning.h` |
| Modified | `firmware/main/telemetry.c` |
| Modified | `firmware/main/telemetry.h` |
| Added | `hub/deploy/chrony-node-network.conf` |
| Added | `hub/deploy/echo-sentry-ap.nmconnection` |
| Added | `hub/deploy/echo-sentry-display.service` |
| Added | `hub/deploy/echo-sentry-ear.service` |
| Added | `hub/deploy/echo-sentry-hub.service` |
| Added | `hub/deploy/echo-sentry-kiosk.desktop` |
| Added | `hub/deploy/echo-sentry-node-network.service` |
| Added | `hub/deploy/hub.env.example` |
| Added | `hub/deploy/mosquitto-node-network.conf` |
| Added | `hub/deploy/start-kiosk.sh` |
| Modified | `hub/pyproject.toml` |
| Modified | `hub/src/echo_sentry_hub/__main__.py` |
| Modified | `hub/src/echo_sentry_hub/config.py` |
| Added | `hub/src/echo_sentry_hub/dashboard.css` |
| Added | `hub/src/echo_sentry_hub/dashboard.py` |
| Modified | `hub/src/echo_sentry_hub/detector.py` |
| Added | `hub/src/echo_sentry_hub/display_data.py` |
| Modified | `hub/src/echo_sentry_hub/ingest.py` |
| Added | `hub/src/echo_sentry_hub/machine.py` |
| Modified | `hub/src/echo_sentry_hub/models.py` |
| Modified | `hub/src/echo_sentry_hub/store.py` |
| Modified | `hub/tests/test_alerting.py` |
| Modified | `hub/tests/test_detector.py` |
| Added | `hub/tests/test_display_data.py` |
| Added | `hub/tests/test_machine.py` |
| Added | `hub/tests/test_main.py` |
| Modified | `hub/tests/test_models.py` |
| Modified | `hub/tests/test_sinks.py` |
| Modified | `hub/tests/test_store.py` |
| Modified | `hub/uv.lock` |
| Added | `start.cmd` |
| Added | `start.ps1` |
| Added | `tools/activate_windows.ps1` |
| Added | `tools/audio_ear.py` |
| Added | `tools/build_native_frontend.py` |
| Modified | `tools/build_native_frontend.sh` |
| Modified | `tools/capture_serial.py` |
| Modified | `tools/fake_node.py` |
| Added | `tools/fetch_dcase.py` |
| Modified | `tools/gen_config.py` |
| Added | `tools/golden_frontend.py` |
| Added | `tools/guided.py` |
| Added | `tools/make_test_wavs.py` |
| Added | `tools/native_golden_check.cc` |
| Added | `tools/native_tflm/CMakeLists.txt` |
| Added | `tools/native_toolchain.py` |
| Added | `tools/requirements-capture.txt` |
| Added | `tools/setup_audio_ear.sh` |
| Added | `tools/sim_ear.py` |
| Added | `tools/smoke_guided.py` |
| Added | `tools/tflm_check.cc` |
| Added | `tools/verify_deployment.py` |
| Added | `tools/windows_environment.ps1` |
| Modified | `training/pyproject.toml` |
| Added | `training/src/echo_sentry_train/candidate.py` |
| Added | `training/src/echo_sentry_train/deployment.py` |
| Modified | `training/src/echo_sentry_train/features.py` |
| Added | `training/src/echo_sentry_train/sessions.py` |
| Added | `training/src/echo_sentry_train/training_ui.py` |
| Added | `training/src/echo_sentry_train/tune.py` |
| Added | `training/tests/test_capture_serial.py` |
| Added | `training/tests/test_guided_contract.py` |
| Added | `training/tests/test_guided_naming.py` |
| Added | `training/tests/test_guided_pooling.py` |
| Added | `training/tests/test_guided_recording.py` |
| Added | `training/tests/test_guided_sessions.py` |
| Added | `training/tests/test_guided_tuning.py` |
| Added | `training/tests/test_native_toolchain.py` |
| Added | `training/tests/test_training_ui.py` |
| Added | `training/tests/test_windows_launcher.py` |
| Modified | `training/uv.lock` |

### New, currently untracked project files

- `hub/deploy/chrony-node-network.conf`
- `hub/deploy/echo-sentry-ap.nmconnection`
- `hub/deploy/echo-sentry-display.service`
- `hub/deploy/echo-sentry-kiosk.desktop`
- `hub/deploy/echo-sentry-node-network.service`
- `hub/deploy/mosquitto-node-network.conf`
- `hub/deploy/start-kiosk.sh`
- `hub/src/echo_sentry_hub/dashboard.css`
- `hub/src/echo_sentry_hub/dashboard.py`
- `hub/src/echo_sentry_hub/display_data.py`
- `hub/src/echo_sentry_hub/machine.py`
- `hub/tests/test_display_data.py`
- `hub/tests/test_machine.py`

### Reference links

- [Reference snapshot](https://github.com/aabuyazid/echo-sentry/tree/7842da81aeec6981043c1468466bd999a579ea54)
- [Reference README](https://github.com/aabuyazid/echo-sentry/blob/7842da81aeec6981043c1468466bd999a579ea54/README.md)
- [Reference hub entry point](https://github.com/aabuyazid/echo-sentry/blob/7842da81aeec6981043c1468466bd999a579ea54/hub/src/echo_sentry_hub/__main__.py)
- [Reference detector](https://github.com/aabuyazid/echo-sentry/blob/7842da81aeec6981043c1468466bd999a579ea54/hub/src/echo_sentry_hub/detector.py)
