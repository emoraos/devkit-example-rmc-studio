# RMC Studio public API

## Capture selection

`rmc_studio.AccessFile` validates `finnox.app.access/1`. `load_access(path)` reads at most 16,384 bytes and raises `ValueError` for malformed JSON, schema errors, invalid tokens, a bad port or wrong field types.

`CaptureSelection(gateway_id, device_id, instance_id, capture_id)` represents one device and capture already selected by Finnox. Its `subscriptions(mode)` method returns:

- `cloud`: the capture IQ topic.
- `vitals`: the capture IQ topic and `radar.vitals/stream/+/json`.
- `studio`: both radar topics for the integrated UI.
- `mic`: no MQTT topics.

`discover_rmc(client)` reads the Finnox SDK catalog and returns the RMC modules.
`select_capture(client, uid, gateway_id)` refreshes the selected full hardware UID
and returns the capture identity for a real, enabled RMC that is receiving raw IQ.
Use the SDK viewer access file. Both operations read state only. Finnox reports
the current capture ID, so repeat selection when the device reconnects or a
capture restarts.

`radar_subscription(access, selection, mode="vitals", timeout=8)` is the same
MQTT lifecycle used by the browser launcher. The timeout is in seconds. The
context waits for the subscription acknowledgment and yields `RadarStreams`.
It disconnects and stops the Paho loop on exit, including after timeout or a
caller exception. Use `mode="cloud"` to subscribe only to raw IQ. Use a capture
with remote inference enabled to receive the rate results in `mode="vitals"`.
See [the runnable example](../examples/subscribe_radar.py).

## Radar profile

`RadarProfile.from_frame(frame)` requires:

- `rf_profile.source == "active_readback"`;
- `radar_config_version == "acf1-sha256:" + rf_profile.sha256`;
- a 64-character lowercase SHA-256 digest;
- `rx_mask=3`, `tx_mask=3`, `mimo=1`, `first_tx=0`;
- finite RF values within the documented ranges.

RF frequency fields are hertz, `range_bin_m` is metres and `centre_hz` is hertz. Invalid input raises `ValueError`.

## Point cloud

`spectrum(raw)` accepts exactly 4,096 bytes of little-endian int16 IQ with shape `[2,2,256,2]`. It returns complex range bins with shape `[2,2,128]` and a 128-element mean power array.

`peaks(power)` returns up to eight local peak indices. `estimate_points(bins, power, profile)` returns a list with:

```json
{"range_m": 1.23, "xyz_m": [0.10, -0.02, 1.22], "level_db": 42.1}
```

`xyz_m` is `null` when phase coherence is insufficient or the direction falls outside the unit disk. The estimate uses nominal copper-centre spacing of 2.3400 mm. It does not report calibrated installed-board angle accuracy.

## Phase and remote rates

`PhaseTrace.update(bins, power, timestamp_us, frame_hz)` returns `[seconds, radians]` for one continuous echo segment or `None` when no usable peak exists. A sequence gap or stale echo resets the segment.

`parse_metrics(frame)` returns `heart_rate` and `respiratory_rate` entries with `value` and `confidence`. Values are included only when `valid` is `true`, finite and positive. Confidence is included only within `[0,1]`.

`VitalsTracker(result_root, capture_id, clock=monotonic)` parses the existing result topic and checks capture identity, stream generation and the unsigned 64-bit result sequence. Finnox MQTT encodes that sequence as a decimal string. `snapshot(now)` returns metrics and `[relative_seconds, heart_rate, respiration_rate]` rows. A gap is represented by `[relative_seconds, null, null]`. Both collections are empty after five seconds without a result.

`RadarStreams` combines the existing MQTT callback boundary, IQ decoding and these trackers. `snapshot()` returns `state`, `profile`, `geometry`, `points`, `phase`, `phase_range`, `metrics` and `rates`. IQ and cloud values expire after two seconds; remote results expire after five seconds.

With no `--mode`, the CLI starts the integrated `studio` mode used by the Finnox desktop launcher. It exposes point-cloud, vitals and stereo tabs in one loopback page. Explicit `--mode cloud`, `--mode vitals` and `--mode mic` run one reference program.

## Browser algorithms

`point-cloud.mjs` exports `axis()` and `cloudAxes()`. Both return stable decimal ticks for sparse point sets.

`rmc_studio/stereo/direction.mjs` exports `direction(left, right, sampleHz)`. Inputs are equally sized Float32-like arrays of at least 1,024 samples with `sampleHz` from 32,000 to 192,000. Valid output has `state="live"`, `degrees`, `delayUs` and `score`. Other states are `stereo`, `quiet`, `duplicate` or `quality`.

`vitals-view.mjs` exports display helpers only: `metricNumber`, `confidencePercent` and `hasRateSamples`.

## Errors and cleanup

Invalid access files, RF profiles and IQ sizes raise `ValueError`. Missing Paho raises `RuntimeError`. A radar example raises `TimeoutError` when subscriptions are not ready after eight seconds.

The page closes the AudioContext, disconnects the worklet and stops the microphone tracks on Stop or when switching away from the microphone tab. Page exit stops the tracks. Finnox owns radar capture and stops it through its own controls.
