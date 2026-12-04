# RMC Studio developer examples

RMC Studio contains three reference programs for one RMC Module:

- Radar point cloud: range FFT and nominal antenna phase separation from the device IQ.
- Physiological signals: inference-service waveforms, rates and confidence received through EmoraOS Dev Kit Manager.
- Stereo direction: browser-side direction of arrival from the RMC Module USB stereo input.

EmoraOS Dev Kit Manager discovers the hardware and connects to the inference service. RMC Studio reads the capture selected there. The browser UI and standalone callers use the same Python and JavaScript implementations.

See the official [installation and setup guide](https://developers.finnox.cn/docs/emoraos/install) for the Manager and SDK, and the [RMC Studio user guide](https://developers.finnox.cn/docs/emoraos/rmc-studio) for the three examples.

The inference connection panel distinguishes Manager WebSocket status from the Studio MQTT subscription. Last IQ/result age and result intervals are measured locally at receipt. Sequence gaps apply to the current inference stream. Error diagnostics include their meaning and a recovery step.

## Requirements

- Python 3.10 through 3.13. Node.js runs the JavaScript example and tests.
- A current browser with modules and Web Audio. Stereo direction also needs AudioWorklet and stereo capture.
- For radar examples: a compatible capture in EmoraOS Dev Kit Manager, an MQTT access file and the EmoraOS Dev Kit Manager Python SDK `emoraos-manager>=0.4,<0.5`. EmoraOS Dev Kit Manager puts its bundled SDK on the path when it launches RMC Studio.
- For physiological signals: an EmoraOS Dev Kit Manager build with the WS v3 inference flow and an available inference service.

The code is validated on Ubuntu. The Python and browser layers have no Linux-only API, but Windows has not been accepted with real hardware.

## Install from zero

```sh
git clone git@github.com:emoraos/devkit-example-rmc-studio.git
cd devkit-example-rmc-studio
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

This is a private repository. Use a GitHub account with read access and a registered SSH key.

Run these three commands from the installed checkout. They use generated input and need no hardware or service.

```sh
python -m examples.point_cloud
python -m examples.vitals
node examples/stereo_direction/main.mjs
```

Open the source for [point cloud](examples/point_cloud/), [phase and inference results](examples/vitals/) or [stereo direction](examples/stereo_direction/).

Expected output. The second command calculates the local phase and parses one example inference message.

```text
points=1 range=1.11 m
local phase=0.25 rad at 0.031 s
example rates=72 bpm, 15 breaths/min
direction=R delay=62.5 µs
```

Check the loopback server without opening a browser or using a microphone:

```sh
python -m rmc_studio --mode mic --print-url
```

Expected output has one line:

```text
RMC Studio: http://127.0.0.1:<port>
```

The command exits after printing the URL.

## Launch

In EmoraOS Dev Kit Manager, open **Examples → RMC Studio**. Choose **Radar point cloud** or **Physiological signals**, select the RMC Module, then start or open a compatible capture. For physiological signals, use the inference address from your deployment with path `/emoraos/v3/radar`. Stop radar acquisition in Manager when finished.

To run the source checkout against a compatible capture that is already running, install the radar extra as shown below. Use a viewer access file exported by the same gateway and copy the current device, connection instance and capture IDs. Keep the access file local because it contains credentials.

```sh
export FINNOX_ACCESS="$PWD/viewer-access.json"
export FINNOX_DEVICE_ID="rmc_0123456789ABCDEF01234567"
export FINNOX_INSTANCE_ID="replace-with-current-instance"
export FINNOX_CAPTURE_ID="replace-with-current-capture"

python launch.py --mode cloud --language en \
  --access "$FINNOX_ACCESS" --device "$FINNOX_DEVICE_ID" \
  --instance "$FINNOX_INSTANCE_ID" --capture "$FINNOX_CAPTURE_ID" --open-browser

python launch.py --mode vitals --language zh \
  --access "$FINNOX_ACCESS" --device "$FINNOX_DEVICE_ID" \
  --instance "$FINNOX_INSTANCE_ID" --capture "$FINNOX_CAPTURE_ID" --open-browser
```

For **Dual-microphone direction**, click **Find microphones**, allow microphone access in the browser and OS, then select the RMC Module's USB stereo input and click **Start**. Confirm two channels and click **Stop** to release the input. Audio stays in the browser. The standalone entry is:

```sh
python launch.py --mode mic --language en --open-browser
```

With no `--mode`, `python launch.py` and `python -m rmc_studio` start the integrated RMC Studio. For EmoraOS Dev Kit Manager integration, stage the complete versioned source tree under `examples/rmc_studio`, including the root `launch.py`, `VERSION_MANIFEST.json` and browser assets. The launcher uses `launch.py` and adds the sibling `emoraos_manager.whl` and `paho_mqtt.whl` resources to `PYTHONPATH`.

The point-cloud view uses the fixed RMC Module body frame (+X forward, +Y left, +Z up) and a 1 m grid. The browser displays confirmed echoes with a 240 ms smoothing time constant, a brief hold through dropouts and expiry at 420 ms for the typical 40 Hz capture. Drag to orbit, Shift-drag to pan, and scroll to zoom. Use **Reset view** to return to the default view.

In **Dual-microphone direction**, select the RMC Module USB audio input and press **Start**. Check **Received channels** for an actual stereo pair. The semicircle plots 0° at L (+Y), 90° forward (+X) and 180° at R (−Y). A 420 ms window smooths delay before computing angle. The radial axis shows absolute acoustic path difference (0–31 mm). Point hue follows the normalized correlation peak from blue to green, and older points fade in place over the selected 1–12 seconds. The page distinguishes missing frames, mono, duplicate channels, silence, clipping and unreliable delay.

### Subscribe to an existing capture

Install the radar extra before running a radar example. Set `EMORAOS_SDK_WHEELS` to a local wheel directory containing the versioned `emoraos_manager-0.4.0-py3-none-any.whl` from the EmoraOS Dev Kit Manager developer delivery, plus NumPy, Paho MQTT and setuptools wheels. Use either the editable source checkout or the prebuilt RMC Studio wheel. For the second command, put the RMC Studio wheel in that same directory. Import the SDK as `from emoraos_manager import Client`.

```sh
export EMORAOS_SDK_WHEELS='/path/to/wheelhouse'
python -m pip install --no-index --find-links "$EMORAOS_SDK_WHEELS" -e '.[radar]'
# Alternative in a fresh environment
python -m pip install --no-index --find-links "$EMORAOS_SDK_WHEELS" 'rmc-studio[radar]==0.4.8'
```

Start a raw-IQ capture in EmoraOS Dev Kit Manager, then run the subscription example from the source checkout. Set the variables to a viewer access file and the hardware UID. For vitals, also enable remote inference on that capture.

```sh
export FINNOX_ACCESS="$PWD/viewer-access.json"
export FINNOX_HARDWARE_UID="0123456789ABCDEF01234567"
python -m examples.subscribe_radar "$FINNOX_ACCESS" "$FINNOX_HARDWARE_UID" --mode cloud
```

The script prints the device ID, capture ID and stream state. A new stream may report `wait_iq` before the first frame. One SDK connection serves the catalog read and the streams, and closes on exit. Manage the capture in EmoraOS Dev Kit Manager. The example source shows both context managers. [subscribe_radar.py](examples/subscribe_radar.py)

## Public imports

Use these imports from a checkout or after `pip install -e .`:

```python
from rmc_studio import CaptureSelection
from rmc_studio.discovery import discover_rmc, select_capture
from rmc_studio.mqtt import open_client, radar_subscription
from rmc_studio.radar import (
    PhaseTrace,
    RadarStreams,
    decode_point_cloud,
    parse_metrics,
    spectrum,
)
```

The original compatibility imports are available from the source checkout:

```python
from radar import PhaseTrace, decode_point_cloud, spectrum
from streams import RadarStreams
```

The browser algorithms can be imported without the UI:

```js
import {axis, cloudAxes} from './rmc_studio/web/point-cloud.mjs';
import {direction, SPACING_M} from './rmc_studio/stereo/direction.mjs';
import {confidencePercent} from './rmc_studio/web/vitals-view.mjs';
```

Live point-cloud display needs a Manager version that supplies projected points for the current capture. The physiological page shows waveforms and rates supplied by the inference service.

See [API.md](docs/API.md) for fields, units, errors and cleanup.

## Data boundaries

| Program | Input | Output |
|---|---|---|
| Point cloud | Projected point results from the current capture. | Range, body X/Y/Z in metres, and relative peak level in dB. +X is forward, +Y follows TX1→TX0, and +Z follows RX0→RX1. Installed phase signs and angle accuracy require target calibration. |
| Physiological signals | Inference service results published by EmoraOS Dev Kit Manager. | Server waveform samples, heart rate, respiratory rate and each rate's confidence when supplied. |
| Stereo direction | Live two-channel audio from the operating system. | Body-aligned bearing, inter-channel delay in microseconds, absolute path difference in millimetres, normalized correlation score and sample rate. The two microphones are 31 mm apart and the estimate uses 343 m/s. Absolute source range and front/back are unresolved. |

The physiological page displays a 20-second window of server samples with a 1.55-second drawing buffer and original device timing. An unavailable channel shows a status and its axes. Recent samples from the same inference stream remain visible through gaps. A matching capture stop clears the session.

The physiological page also shows a separate OpenRadar FMCW + VMD comparison. Manager supplies verified ACTIVE calibration over its local private control channel. The comparison uses a 24-second device-time window of matching continuous IQ and shows local displacement in millimetres. Service charts retain their normalized amplitude. Both sources share the device time axis. The local comparison appends measured-time updates and checks the spectral rate against autocorrelation. Raw phase diagnostics open by default. The local comparison selects a moving echo in the calibrated range gate and combines receivers in one payload chirp only when their motion agrees.

## Project layout

```text
launch.py                         EmoraOS Dev Kit Manager packaging entry
radar.py, streams.py              compatibility imports
app.mjs, index.html, style.css    compatibility browser entries
rmc_studio/
  access.py                       one-capture validation and radar streams
  discovery.py                    SDK catalog and active capture
  mqtt.py                         stream lifecycle on the SDK
  server.py                       loopback asset and JSON server
  radar/
    point_cloud.py                IQ FFT, peaks and projected points
    signal.py                     unwrapped phase
    vitals.py                     remote rate parsing and freshness
    streams.py                    IQ/result state machine
  stereo/direction.mjs            standalone stereo direction algorithm
  web/
    index.html, ui.mjs, style.css browser UI
    point-cloud.mjs               standalone plot domains
    stereo-worklet.mjs            AudioWorklet capture adapter
    vitals-view.mjs               standalone result formatting
examples/                         offline algorithms and MQTT quick starts
tests/                             synthetic Python and Node tests
tools/version_manifest.py          per-file version coverage check
```

## Test

```sh
python -m unittest discover -s tests -v
node --test tests/*.test.mjs
python tools/check_readmes.py
python tools/version_manifest.py --check
git diff --check
```

The tests use generated IQ and stereo input. Run the Python suite with the radar extra installed. The transport test starts an isolated local Mosquitto broker when available.

## Version files

The current release is `0.4.8`. Each source marker identifies the release that last changed that file. `VERSION_MANIFEST.json` gives a version for every Git-tracked file, including JSON, license, text and the manifest itself.

For a release, update `VERSION`, the Python package version and the markers of the source files you changed. Pass changed documents or other unmarked files to `--changed`. Unchanged files keep their prior version.

```sh
python tools/version_manifest.py --write --changed README.md README.zh-CN.md docs/API.md
python tools/version_manifest.py --check
```

The check compares the manifest with `git ls-files` plus non-ignored new files when the source root is a Git checkout. An extracted source archive falls back to a filesystem scan. It fails when a file is missing, an entry no longer exists, a source marker is missing, or a version is invalid.

## Hardware and offline limits

The automated suite covers the IQ layout, capture validation, point signs, phase gaps, MQTT identity and freshness, result ordering and synthetic stereo delays. It does not qualify RF accuracy, installed-board coordinates, microphone sensitivity or Windows capture.

Real-hardware acceptance needs:

- a known reflector at several distances and left/right/up/down positions;
- one verified capture, one restarted capture and one rejected mismatch;
- an inference service that returns linked result sequences;
- left and right stereo sources and release of the USB input after Stop.

The point-cloud example does not require the inference service. The physiological example does. The stereo example does not require MQTT or the radar.

## Troubleshooting

- `Cannot start RMC Studio: Radar modes need ... emoraos-manager ...`: launch from EmoraOS Dev Kit Manager, or install the EmoraOS Dev Kit Manager Python SDK 0.4 wheel with `-e '.[radar]'` as above.
- A broker or network interruption shows `Reconnecting to EmoraOS Dev Kit Manager…`. The SDK reconnects by itself, first after 1 s and then up to every 30 s, subscribes again and the page continues with new data; data from before the interruption is cleared.
- `Cannot start RMC Studio: MQTT subscription was not ready (state: connecting)`: no SUBACK within 8 s. Check the Broker host, credentials, TLS flag and app access file. `state: access` means the Broker refused a subscription. An unreachable broker or service now stops at `Cannot start RMC Studio: ... [CONNECT_TIMEOUT]` or `[CONNECT_FAILED]`.
- `Waiting for verified radar data.` stays after unplugging the RMC Module, restarting EmoraOS Dev Kit Manager or starting a new capture: the page is bound to the device instance and capture given at launch. Reopen the example from EmoraOS Dev Kit Manager, or relaunch with the new `--instance` and `--capture`.
- If radar data is unavailable, stop and restart capture in EmoraOS Dev Kit Manager. For physiological signals, face the radar, sit still and breathe normally while waiting for an estimate.
- No inference results: check the WS v3 service in EmoraOS Dev Kit Manager, then start a new capture so the result stream matches the IQ capture.
- Microphone denied: allow microphone access in both the browser and operating system.
- Front and back move together: this is expected for two microphones. RMC Studio does not invent a front/back result.

## License and privacy

The original code in this repository is MIT licensed. NumPy, the EmoraOS Dev Kit Manager Python SDK (MIT) and Paho MQTT are external dependencies under their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). No vendor SDK, model weights, service deployment, real IQ, recorded audio or personal data is included.
