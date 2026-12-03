# RMC Studio public API

## Capture selection

RMC Studio has no access-file parser or MQTT client of its own. `rmc_studio.mqtt.open_client(path, timeout=8)` opens an `emoraos_manager.Client` (EmoraOS Dev Kit Manager Python SDK, distribution `emoraos-manager` `>=0.4,<0.5`) with a viewer or operator app access file; the SDK validates the file. A missing or older SDK raises `RuntimeError`, and SDK connection errors are re-raised as `RuntimeError` with the SDK code in brackets. `AccessFile` and `load_access` were removed in 0.3.0.

`CaptureSelection(gateway_id, device_id, instance_id, capture_id)` represents one device and capture already selected by EmoraOS Dev Kit Manager. `streams(mode)` returns the SDK stream subscriptions as `(capability, stream_id)`: `("radar.iq", capture_id)`, plus `("radar.vitals", None)` (every result stream) for `vitals` and `studio`. Its `subscriptions(mode)` method returns the same streams as MQTT topic filters:

- `cloud`: the capture IQ topic.
- `vitals`: the capture IQ topic and `radar.vitals/stream/+/json`.
- `studio`: both radar topics for the integrated UI.
- `mic`: no MQTT topics.

`discover_rmc(client)` reads the SDK catalog and returns the available RMC Module devices.
`select_capture(client, uid, gateway_id)` refreshes the selected full hardware UID
and returns the capture identity for a real, enabled RMC Module that is receiving raw IQ.
Use the SDK viewer access file. Both operations read state only. EmoraOS Dev Kit Manager reports
the current capture ID, so repeat selection when the device reconnects or a
capture restarts.

`radar_subscription(client, selection, mode="vitals", timeout=8)` is the same
stream lifecycle used by the browser launcher. `client` is an open SDK client
for the selection's gateway. The timeout is in seconds. The context subscribes
with `client.subscribe_stream()`, waits until every stream is acknowledged and
yields `RadarStreams`; one thread moves stream events into it. It closes the
subscriptions on exit, including after timeout or a caller exception; the caller
closes the client. When the connection drops, the SDK reconnects (1–30 s
backoff) and subscribes again: `snapshot()["state"]` is `reconnecting` in
between, data of the old connection is cleared, and decoding continues on the
new connection. A refused subscription shows `access`. Use `mode="cloud"` to
subscribe only to raw IQ. Use a capture with remote inference enabled to
receive the rate results in `mode="vitals"`. See
[the runnable example](../examples/subscribe_radar.py).

## Verified capture

The application verifies the capture identity and IQ layout. For the point cloud, use a Manager version that supplies projected results on the current capture.
The browser data endpoint returns display status, points in body coordinates,
waveforms and estimates.

## Point cloud

`spectrum(raw)` accepts exactly 4,096 bytes of little-endian int16 IQ with shape `[2,2,256,2]`. It returns complex range bins with shape `[2,2,128]` and a 128-element mean power array.

`peaks(power)` returns up to eight local peak indices. `decode_point_cloud(payload)` accepts the Manager's `point_cloud` object and returns a list of points with:

```json
{"range_m": 1.23, "xyz_m": [1.22, 0.10, -0.02], "level_db": 42.1}
```

As of 0.4, `xyz_m` uses the RMC body axes (+X forward, +Y left, +Z up). The front-view array axes transform as `(X, Y, Z) = (z, x, y)`. The origin is the nominal radar measurement origin. The antenna pair orientations and phase axes are documented in `radar/point_cloud.py`.

`xyz_m` is `null` when phase coherence is insufficient or the direction falls outside the unit disk. A missing or unavailable projection returns `None`. A valid empty projection returns an empty list. Use a calibrated target to verify installed-board accuracy.

## Remote waveforms, rates and echo diagnostics

`PhaseTrace.update(bins, power, timestamp_us)` returns `[seconds, radians]` for one continuous echo segment or `None` when no usable peak exists. A sequence gap or stale echo resets the segment. The phase samples belong to local echo diagnostics.

`parse_metrics(frame)` returns `heart_rate` and `respiratory_rate` entries with `value` and `confidence`. Values are included only when `valid` is `true`, finite and positive. Confidence is included only within `[0,1]`.

`VitalsTracker(result_root, capture_id, clock=monotonic)` parses the existing result topic and checks capture identity, stream generation and the unsigned 64-bit result sequence. EmoraOS Dev Kit Manager publishes that sequence as a decimal string. `snapshot(now)` returns metrics and `[relative_seconds, heart_rate, respiration_rate]` rows. A gap is represented by `[relative_seconds, null, null]`. Both collections are empty after five seconds without a result. The physiological status distinguishes waiting for radar data, waiting for the first estimate, explicit warm-up, measuring, explicit low confidence, unavailable, valid, and expired results.

`RadarStreams` combines the stream boundary (`set_network(state)`, `receive(topic, frame)` and the compatibility `on_message(client, userdata, message)` for Paho-style messages), IQ decoding and these trackers. `snapshot()` returns `state`, `states`, `points`, `phase`, `phase_bin`, `inference_waves`, `metrics` and `rates`. IQ expires after two seconds and remote results after five. With an SDK that supports capture events, an explicit stop for the selected capture clears the page immediately. Located points in `points` are confirmed and smoothed across frames, with `track_id` and `opacity`. A missing echo expires after 420 ms, or after 1.8 frame periods on slower captures. A missing projection or a network change resets the filter. Direct `decode_point_cloud()` calls return one unfiltered frame.

The inference page uses the optional version-1 `waveforms` projection on the current
`finnox.cap.radar.vitals.sample/1` stream. Each channel carries normalized samples
with offsets from its device capture timestamp. The display uses device nanoseconds
for spacing and gaps. Duplicate timestamps are ignored and a new inference generation
clears history. The displayed rate confidence and waveform confidence are separate.
When a channel is missing or invalid, the inference page keeps its axes and the recent
valid points already received on that stream.

With no `--mode`, the CLI starts the integrated `studio` mode used by the EmoraOS Dev Kit Manager launcher. It exposes point-cloud, vitals and stereo tabs in one loopback page. Explicit `--mode cloud`, `--mode vitals` and `--mode mic` run one reference program.

## Browser algorithms

`point-cloud.mjs` exports `axis()` and `cloudAxes()`. These provide decimal ticks for plots. The browser point-cloud view instead uses `pointCloudView(canvas)` with a fixed metre grid. Updating measurements via `update(points)` preserves the user-controlled view.

`rmc_studio/stereo/direction.mjs` exports `direction(left, right, sampleHz)`. Inputs are equally sized Float32-like arrays of at least 1,024 samples with `sampleHz` from 32,000 to 192,000. Valid output has `state="live"`, `degrees`, `delayUs` and `score`. Other states are `stereo`, `quiet`, `duplicate`, `micClipped`, or `quality`. Signed `degrees` is positive toward body −Y, with zero along +X in the forward half-plane. `DirectionWindow.update(estimate, monotonicMs)` smooths the TDOA before computing a displayed angle. The polar view adds 90° and uses absolute acoustic path difference for radius. The difference in path length alone cannot determine source range.

`vitals-view.mjs` exports display helpers only: `metricNumber`, `confidencePercent` and `hasRateSamples`.

## Errors and cleanup

An invalid IQ size raises `ValueError`. A missing or incompatible EmoraOS Dev Kit Manager Python SDK, or a failed SDK connection, raises `RuntimeError`. A radar example raises `TimeoutError` when subscriptions are not ready after eight seconds.

The page closes the AudioContext, disconnects the worklet and stops the microphone tracks on Stop or when switching away from the microphone tab. Page exit stops the tracks. Use the controls in EmoraOS Dev Kit Manager to stop the radar capture.
