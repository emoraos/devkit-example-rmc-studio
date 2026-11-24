# RMC Studio examples | RMC Studio 示例

Three independent browser interfaces for an RMC module. The Python launcher exposes a loopback page. Radar examples subscribe to the public Finnox MQTT API for a single capture. The microphone example uses operating system USB audio through the browser.

三个独立的 RMC 模块示例。Python 启动器在本机提供网页。两项雷达示例通过 Finnox 公共 MQTT 接口订阅单次采集。双麦示例通过浏览器使用系统 USB 音频。

## Run | 运行

Python 3.10–3.13 and a modern browser. Install the two radar dependencies before launching either radar example. The microphone example needs only Python and a browser that supports AudioWorklet and stereo inputs.

使用 Python 3.10–3.13 及新版浏览器。两个雷达示例需要安装依赖。双麦示例只需要 Python 和支持 AudioWorklet 及双声道的浏览器。

    python3 -m venv .venv
    . .venv/bin/activate
    python -m pip install -r requirements.txt
    python launch.py --mode mic --language en --open-browser

In Finnox, open **Examples → RMC Studio**. Choose the example and device. Finnox starts the appropriate capture and passes its identity and the MQTT access file. To launch from a clean clone against an existing compatible Finnox capture, use these values from your own system.

在 Finnox 中打开「示例程序 → RMC Studio」，选择示例和设备。Finnox 会按功能启动采集，并传入本次采集标识和 MQTT 连接文件。干净克隆可按以下方式连接已启动的兼容采集，参数请填自己的设备和会话。

    python launch.py --mode cloud --language zh --access <access-file> --device <device-id> --instance <instance-id> --capture <session-id> --open-browser
    python launch.py --mode vitals --language en --access <access-file> --device <device-id> --instance <instance-id> --capture <session-id> --open-browser

| Mode | Input and output |
| --- | --- |
| cloud · 雷达点云 | Raw IQ only, plus RF values verified against this capture’s ACTIVE digest. Range FFT and TX/X, RX/Y phase differences use nominal antenna geometric centre spacings of 2.3400 mm. The display uses nominal array coordinates with Z forward and the sweep midpoint for wavelength. Target calibration is required for module mounting coordinates and metric angle accuracy. |
| vitals · 生理信号 | Raw IQ and remote WS v3 estimates published by Finnox. Enter the service address in Finnox. The waveform is unwrapped phase of RX0/TX0 in a single range bin, in radians. A separate trend chart shows remote heart and breathing rates; only heart rate has a confidence field. Missing echo, late results and new stream generations break the displays. |
| mic · 双麦声源定位 | Select the RMC stereo input and start. A normalized cross-correlation estimates inter-channel delay from live stereo blocks. L/R distance is 31 mm and the assumed sound speed is 343 m/s. Positive angles point towards R, with 0° broadside. Front/back share the same solution; distance is unavailable. |

The waveform is a local radar observable. The current inference results supply rate estimates and quality, with no service waveform field. Audio and IQ are processed in memory. Close the microphone tab to release its input. Stop radar capture in Finnox when finished.

波形来自本机雷达相位。当前推理接口提供速率和质量，没有服务波形字段。音频和 IQ 在内存中处理。关闭双麦页面可释放输入，雷达采集在 Finnox 中停止。

## Check | 测试

    python -m unittest discover -s tests
    node --test tests/audio.test.mjs

Tests generate IQ and stereo samples mathematically. The source tree uses original example code under MIT. It does not package the legacy RMC demo, vendor libraries, a model, or a service deployment.
