# RMC Studio developer examples

RMC Studio contains three reference programs for one RMC module:

- Radar point cloud: range FFT and nominal antenna phase separation from the device IQ.
- Physiological signals: local IQ phase plus heart-rate and respiratory-rate results received through the existing Finnox MQTT topics.
- Stereo direction: browser-side direction of arrival from the RMC USB stereo input.

Finnox owns hardware discovery and the inference service. This repository reads one capture selected in Finnox; it does not define another scanner, USB protocol or MQTT schema. The browser UI and standalone callers use the same Python and JavaScript implementations.

## Requirements

- Python 3.10 through 3.13.
- A current browser with modules and Web Audio. Stereo direction also needs AudioWorklet and stereo capture.
- For radar examples: a compatible Finnox capture and MQTT access file.
- For physiological signals: a Finnox build with the WS v3 inference flow and an available inference service.

The code is validated on Ubuntu. The Python and browser layers have no Linux-only API, but Windows has not been accepted with real hardware.

## Install from zero

```sh
git clone git@github.com:emoraos/devkit-example-rmc-studio.git
cd devkit-example-rmc-studio
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

The GitHub repository is access-controlled. Configure an account with read access and an SSH key before cloning.

The shortest check does not open a device:

```sh
python - <<'PY'
from rmc_studio import __version__
print(__version__)
PY
```

Expected output:

```text
0.2.0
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

From Finnox, open **Examples → RMC Studio** and select a connected RMC. Finnox starts the required capture and opens one window with point-cloud, physiological-signal and stereo tabs. The same window also accepts the standalone `--mode` options below.

To run a clean clone against a compatible capture that is already running, use the values from that system:

```sh
python launch.py --mode cloud --language en \
  --access <access.json> --device <device-id> \
  --instance <instance-id> --capture <capture-id> --open-browser

python launch.py --mode vitals --language zh \
  --access <access.json> --device <device-id> \
  --instance <instance-id> --capture <capture-id> --open-browser
```

The stereo example needs only the system USB audio input:

```sh
python launch.py --mode mic --language en --open-browser
```

With no `--mode`, `python launch.py` and `python -m rmc_studio` start the integrated Studio. The root `launch.py` remains the Finnox packaging entry and matches the launcher's argument set.

## Public imports

Use these imports from a checkout or after `pip install -e .`:

```python
from rmc_studio import AccessFile, CaptureSelection, load_access
from rmc_studio.radar import (
    PhaseTrace,
    RadarProfile,
    RadarStreams,
    estimate_points,
    parse_metrics,
    spectrum,
)
```

The 0.1 imports remain available and resolve to the same implementations:

```python
from radar import Profile, PhaseTrace, estimate, spectrum
from streams import RadarStreams
```

The browser algorithms can be imported without the UI:

```js
import {axis, cloudAxes} from './rmc_studio/web/point-cloud.mjs';
import {direction, SPACING_M} from './rmc_studio/web/stereo-direction.mjs';
import {confidencePercent} from './rmc_studio/web/vitals-view.mjs';
```

See [API.md](docs/API.md) for fields, units, errors and cleanup.

## Data boundaries

| Program | Input | Output |
|---|---|---|
| Point cloud | One 4,096-byte IQ frame with shape `[2,2,256,2]`, `int16_le`; RF values must match the capture's ACTIVE digest. | Range in metres, nominal X/Y/Z in metres, and relative peak level in dB. X uses TX0−TX1, Y uses RX1−RX0, and Z points away from the array. Geometric-centre spacing is 2.3400 mm. Mounted-board coordinates and angle accuracy require calibration. |
| Physiological signals | The same IQ plus Finnox MQTT rate results. | Local RX0/TX0 unwrapped phase in radians against elapsed seconds, remote heart rate in bpm, respiratory rate in breaths/min, and confidence from 0 to 1 when supplied. A stale or changed result stream clears the plot. |
| Stereo direction | Live two-channel audio from the operating system. | Direction in degrees, inter-channel delay in microseconds, normalized correlation score and sample rate. 0° is broadside, positive angles point toward R, and front/back are ambiguous. The nominal L/R distance is 31 mm and sound speed is 343 m/s. Distance is not reported. |

The service does not currently return a waveform. The plotted waveform is the local radar phase; it is not a model-internal signal. The examples do not record IQ, audio or MQTT messages.

## Project layout

```text
launch.py                         compatibility packaging entry
radar.py, streams.py              compatibility imports
app.mjs, index.html, style.css    compatibility browser entries
rmc_studio/
  access.py                       access-file and one-capture validation
  mqtt.py                         Paho transport only
  server.py                       loopback asset and JSON server
  radar/
    profile.py                    ACTIVE RF profile validation
    point_cloud.py                FFT, peaks and nominal point estimates
    signal.py                     unwrapped phase
    vitals.py                     remote rate parsing and freshness
    streams.py                    IQ/result state machine
  web/
    index.html, ui.mjs, style.css browser UI
    point-cloud.mjs               standalone plot domains
    stereo-direction.mjs          standalone direction algorithm
    stereo-worklet.mjs            AudioWorklet capture adapter
    vitals-view.mjs               standalone result formatting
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

The tests generate IQ and stereo inputs mathematically. They do not require a device, service, model or human recording.

## Version files

The release version is `0.2.0`. Commentable source files carry `File version: 0.2.0`. `VERSION_MANIFEST.json` gives a version for every Git-tracked file, including JSON, license, text and the manifest itself.

After changing files or adding a release, update `VERSION` and the source markers, then run:

```sh
python tools/version_manifest.py --write
python tools/version_manifest.py --check
```

The check compares the manifest with `git ls-files` plus non-ignored new files when the source root is a Git checkout. An extracted source archive falls back to a filesystem scan. It fails when a file is missing, an entry no longer exists, a source marker is missing, or a version is invalid.

## Hardware and offline limits

The automated suite covers the IQ layout, ACTIVE digest checks, point signs, phase gaps, MQTT identity and freshness, result ordering and synthetic stereo delays. It does not qualify RF accuracy, installed-board coordinates, microphone sensitivity or Windows capture.

Real-hardware acceptance needs:

- a known reflector at several distances and left/right/up/down positions;
- one matched ACTIVE, one RAM-applied configuration and one rejected mismatch;
- an inference service that returns linked result sequences;
- left and right stereo sources and release of the USB input after Stop.

The point-cloud example does not require the inference service. The physiological example does. The stereo example does not require MQTT or the radar.

## Troubleshooting

- `Cannot start RMC Studio: ... paho-mqtt ...`: run `python -m pip install -e .`.
- `MQTT subscription was not ready after 8 s`: check the Broker host, credentials, TLS flag and app access file.
- `RF settings unavailable`: read ACTIVE again in Finnox and start a new compatible capture.
- No inference results: check the WS v3 service in Finnox, then start a new capture so the result stream matches the IQ capture.
- Microphone denied: allow microphone access in both the browser and operating system.
- Front and back move together: this is expected for two microphones. RMC Studio does not invent a front/back result.

## License and privacy

The original code in this repository is MIT licensed. NumPy and Paho MQTT are external dependencies under their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). No vendor SDK, model weights, service deployment, real IQ, recorded audio or personal data is included.
