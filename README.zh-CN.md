# RMC Studio 开发者示例

RMC Studio 提供三个用于 RMC Module 的参考程序：

- 雷达点云：显示 EmoraOS Dev Kit Manager 提供的机体坐标点云。
- 生理信号：显示 EmoraOS Dev Kit Manager 转发的推理服务波形、速率和置信度。
- 双麦方位：在浏览器内使用 RMC Module 的 USB 双声道输入估计声源方位。

EmoraOS Dev Kit Manager 负责发现设备并接入推理服务。RMC Studio 读取在其中选中的一次采集。浏览器界面与独立调用者使用同一套 Python 和 JavaScript 实现。

Manager 和 SDK 的安装步骤见官网[安装与环境准备](https://developers.finnox.cn/docs/emoraos/install)，三个示例的操作步骤见官网 [RMC Studio 使用指南](https://developers.finnox.cn/docs/emoraos/rmc-studio)。

推理连接面板分开显示 Manager 上报的推理状态与 Studio 的 MQTT 订阅状态。最近雷达帧、最近结果和回报间隔按本地收件时间计算。缺号仅统计当前推理流，错误码同时给出含义和处理办法。

## 环境要求

- Python 3.10 至 3.13。运行 JavaScript 示例和测试需要 Node.js。
- 支持模块和 Web Audio 的现代浏览器；双麦方位还需要 AudioWorklet 和双声道采集。
- 雷达示例需要 EmoraOS Dev Kit Manager 中的兼容采集、MQTT 连接文件和 EmoraOS Dev Kit Manager Python SDK `emoraos-manager>=0.4,<0.5`。EmoraOS Dev Kit Manager 启动 RMC Studio 时会把随包 SDK 加入路径。
- 生理信号示例需要支持 WS v3 推理的 EmoraOS Dev Kit Manager，以及可用的推理服务。

代码已在 Ubuntu 验证。Python 和浏览器代码没有依赖 Linux 专有接口，但 Windows 真机尚未验收。

## 从零安装

```sh
git clone git@github.com:emoraos/devkit-example-rmc-studio.git
cd devkit-example-rmc-studio
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

这是私有仓库。使用具有读取权限的 GitHub 账号及已登记的 SSH 密钥。

以下输入均由代码生成。安装后从源码目录逐条运行，可在没有设备或服务器时检查三个算法入口。

```sh
python -m examples.point_cloud
python -m examples.vitals
node examples/stereo_direction/main.mjs
```

源码目录为 [雷达点云](examples/point_cloud/)、[生理波形和推理结果](examples/vitals/)和[双麦声源定位](examples/stereo_direction/)。

预期输出如下。第二条先输出本机相位，再解析一条示例推理消息。

```text
points=1 range=1.11 m
local phase=0.25 rad at 0.031 s
example rates=72 bpm, 15 breaths/min
direction=R delay=62.5 µs
```

不打开浏览器、也不使用麦克风，检查本机服务：

```sh
python -m rmc_studio --mode mic --print-url
```

预期输出只有一行：

```text
RMC Studio: http://127.0.0.1:<端口>
```

命令打印地址后退出。

## 启动

在 EmoraOS Dev Kit Manager 打开 **示例程序 → RMC Studio**。选择 **雷达点云** 或 **生理信号**，选中 RMC Module 并启动或打开兼容的采集。生理信号使用部署方提供的推理地址，路径为 `/emoraos/v3/radar`。用完在 Manager 停止雷达采集。

从源码目录接入已运行的兼容采集时，先按下文安装雷达所需的 radar 可选依赖。使用当前网关导出的 Viewer 应用连接文件，填入设备、连接实例和采集 ID。连接文件含凭据，请保存在本机。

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

选择 **双麦声源定位**，点 **查找麦克风**，在系统和浏览器允许访问麦克风。选择 RMC Module 的 USB 双声道输入并开始，确认收到 2 声道。完毕点 **停止**，释放输入。音频在浏览器本地处理。独立启动命令如下。

```sh
python launch.py --mode mic --language en --open-browser
```

不传 `--mode` 时，`python launch.py` 和 `python -m rmc_studio` 都启动集成式 RMC Studio。EmoraOS Dev Kit Manager 合包时将完整的版本化源码树放入 `examples/rmc_studio`，包含根目录的 `launch.py`、`VERSION_MANIFEST.json` 和网页资源。启动器调用 `launch.py`，并把同级的 `emoraos_manager.whl`、`paho_mqtt.whl` 加入 `PYTHONPATH`。

点云采用固定的前左上机体坐标（+X 前、+Y 左、+Z 上）与 1 米网格。界面显示经相邻帧确认的回波，滤波时间常数 240 ms，短暂漏检时保留点位，典型 40 Hz 采集下 420 ms 后移除。拖动旋转，按住 Shift 拖动平移，滚动缩放。点 **重置视角** 返回默认机位。

在 **双麦声源定位** 中选择 RMC Module 的 USB 音频输入并点 **开始**。通过 **收到的声道数** 确认双声道。半圆中的 0° 为左（+Y）、90° 为前（+X）、180° 为右（−Y）。420 ms 窗口先平滑时差，再换算角度。半径为两路声程差绝对值（0–31 mm）。归一化相关峰值控制蓝绿，时间控制颜色深浅，旧点在原位淡出，时长可设 1–12 秒。页面会区分未收到音频帧、单声道、重复声道、安静、削波和时差不可靠。

### 从已有采集订阅

雷达示例需要安装 `radar` 可选依赖。将 `EMORAOS_SDK_WHEELS` 设为包含 EmoraOS Dev Kit Manager 开发者交付中的标准文件 `emoraos_manager-0.4.0-py3-none-any.whl`，以及 NumPy、Paho MQTT 和 setuptools wheel 的本机目录。可从源码目录以可编辑模式安装，或在新环境使用预构建的 RMC Studio wheel。第二种方式需将 RMC Studio wheel 放入同一目录。SDK 导入语句为 `from emoraos_manager import Client`。

```sh
export EMORAOS_SDK_WHEELS='/path/to/wheelhouse'
python -m pip install --no-index --find-links "$EMORAOS_SDK_WHEELS" -e '.[radar]'
# 或在新的虚拟环境中安装预构建的 wheel
python -m pip install --no-index --find-links "$EMORAOS_SDK_WHEELS" 'rmc-studio[radar]==0.4.8'
```

在 EmoraOS Dev Kit Manager 启动原始 IQ 采集，再从源码目录运行订阅示例。把变量设为当前 Viewer 连接文件和真实硬件 UID。生理信号须在同一次采集中启用远程推理。

```sh
export FINNOX_ACCESS="$PWD/viewer-access.json"
export FINNOX_HARDWARE_UID="0123456789ABCDEF01234567"
python -m examples.subscribe_radar "$FINNOX_ACCESS" "$FINNOX_HARDWARE_UID" --mode cloud
```

程序打印设备、采集 ID 和订阅状态。刚连上时可能为 `wait_iq`，收到首帧后可用同一接口读取快照。目录读取和数据流共用一个 SDK 连接，退出时关闭，采集仍由 EmoraOS Dev Kit Manager 管理。示例源码展示了两个 `with` 入口。 [subscribe_radar.py](examples/subscribe_radar.py)

## 公共 import

从源码目录运行或执行 `pip install -e .` 后使用：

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

原有兼容导入仍可在源码目录使用：

```python
from radar import PhaseTrace, decode_point_cloud, spectrum
from streams import RadarStreams
```

浏览器算法可以脱离界面直接 import：

```js
import {axis, cloudAxes} from './rmc_studio/web/point-cloud.mjs';
import {direction, SPACING_M} from './rmc_studio/stereo/direction.mjs';
import {confidencePercent} from './rmc_studio/web/vitals-view.mjs';
```

字段、单位、错误与资源释放见 [API.md](docs/API.md)。

## 数据边界

| 程序 | 输入 | 输出 |
|---|---|---|
| 点云 | 当前采集返回的点云结果。 | 距离、机体 X/Y/Z（米）和反射峰相对幅度（dB）。+X 指向阵列前方，+Y 从 TX1 指向 TX0，+Z 从 RX0 指向 RX1。安装后的相位符号和角度精度需以标靶验证。 |
| 生理信号 | EmoraOS Dev Kit Manager 发布的远程推理结果。 | 推理服务提供的两路波形、心率、呼吸率，以及每项速率对应的置信度。 |
| 双麦方位 | 操作系统提供的实时双声道音频。 | 机体方位角、声道时差（微秒）、两路声程差绝对值（毫米）、归一化相关峰和采样率。左右麦间距 31 mm，声速按 343 m/s 计算。绝对声源距离和前后方向未解算。 |

生理信号页显示最近 20 秒的服务波形，绘图缓冲 1.55 秒，按原设备时标逐点显示。某一路暂缺样点时显示状态并保留坐标轴，已收到的同流样点在对应时间内保留。采集停止后清除本次会话。

生理信号页另有本地 OpenRadar FMCW + VMD 对照。Manager 只在同一采集、同一设备实例的 ACTIVE 配置和连续 IQ 完整匹配时，才通过本机私有控制口提供校准。对照使用 24 秒设备时间窗，显示局部位移（毫米）和本地频率估计。远程图的归一化振幅保留服务单位，两组图共用设备时间轴。本地对照用持续更新的校准区间增量显示，并以谱峰和自相关估计频率。「原始相位计算信息」默认展开。本地对照用本场 ACTIVE 定标距离门，优先选择有周期运动的回波，只在同一载荷 chirp 的接收通道一致时合并。

## 项目目录

```text
launch.py                         EmoraOS Dev Kit Manager 兼容打包入口
radar.py, streams.py              兼容 import
app.mjs, index.html, style.css    兼容浏览器入口
rmc_studio/
  access.py                       单次采集身份校验与雷达数据流
  discovery.py                    SDK 目录和当前采集
  mqtt.py                         基于 SDK 的数据流生命周期
  server.py                       本机资源与 JSON 服务
  radar/
    point_cloud.py                FFT、峰检测和名义点坐标
    signal.py                     相位展开
    vitals.py                     远程速率解析与时效
    streams.py                    IQ/结果状态机
  stereo/direction.mjs            独立双麦定位算法
  web/
    index.html, ui.mjs, style.css 浏览器界面
    point-cloud.mjs               独立绘图坐标域
    stereo-worklet.mjs            AudioWorklet 采集适配器
    vitals-view.mjs               独立结果格式化
examples/                         离线算法和 MQTT 最短调用
tests/                             合成输入 Python/Node 测试
tools/version_manifest.py          逐文件版本覆盖检查
```

## 测试

```sh
python -m unittest discover -s tests -v
node --test tests/*.test.mjs
python tools/check_readmes.py
python tools/version_manifest.py --check
git diff --check
```

测试使用合成 IQ 和双声道输入。运行 Python 测试前安装 radar 可选依赖。有 Mosquitto 时，传输用例会启动隔离的本机 Broker。

## 版本文件

当前发行版本为 `0.4.8`。源码标记记录文件最后一次实质改动的发行版本。`VERSION_MANIFEST.json` 为每个 Git 跟踪文件写明版本，包括 JSON、许可证、文本文件和清单自身。

新发行时更新 `VERSION`、Python 包版本和实际修改的源码标记。通过 `--changed` 列出改动的文档或其他无源码标记文件。已有文件未改时保留原版本。

```sh
python tools/version_manifest.py --write --changed README.md README.zh-CN.md docs/API.md
python tools/version_manifest.py --check
```

源码根目录是 Git 检出时，检查会把清单与 `git ls-files` 及未忽略的新文件逐项比较；解压的源码包则改用文件系统扫描。缺少文件、多余条目、源码标记缺失或版本格式错误都会失败。

## 硬件与离线边界

自动测试覆盖 IQ 布局、采集校验、点云符号、相位缺口、MQTT 身份与时效、结果顺序和合成双麦时差。它不证明 RF 精度、装板坐标、麦克风灵敏度或 Windows 采集。

真机验收需要：

- 已知反射物放在多个距离及左右、上下位置；
- 分别验证有效采集、重新开始采集和拒绝不匹配的输入；
- 推理服务返回与输入序号关联的结果；
- 左右两侧声源，并确认停止后 USB 输入已释放。

点云示例不依赖推理服务；生理信号示例依赖推理服务；双麦示例不依赖 MQTT 或雷达。

## 常见问题

- `Cannot start RMC Studio: Radar modes need ... emoraos-manager ...`：从 EmoraOS Dev Kit Manager 启动，或按上文用 `-e '.[radar]'` 安装 EmoraOS Dev Kit Manager Python SDK 0.4 wheel。
- Broker 或网络中断时显示「正在重新连接 EmoraOS Dev Kit Manager…」。SDK 会自动重连，首次在 1 秒后，之后最长每 30 秒一次；重新订阅后页面继续显示新数据，中断前的数据会清除。
- `Cannot start RMC Studio: MQTT subscription was not ready (state: connecting)`：8 秒内未收到订阅确认。检查 Broker 地址、凭据、TLS 设置和应用连接文件。`state: access` 表示 Broker 拒绝了订阅。Broker 或服务不可达时，启动会停在 `Cannot start RMC Studio: ... [CONNECT_TIMEOUT]` 或 `[CONNECT_FAILED]`。
- 拔插 RMC Module、重启 EmoraOS Dev Kit Manager 或开始新采集后一直显示「正在等待已核验的雷达数据。」：页面绑定启动时的设备实例和采集。请从 EmoraOS Dev Kit Manager 重新打开示例，或用新的 `--instance` 和 `--capture` 重新启动。
- 雷达数据暂不可用时，请在 EmoraOS Dev Kit Manager 停止后重新开始采集。测量生理信号时，请面对雷达、坐稳并自然呼吸，等待推理结果。
- 没有推理结果：在 EmoraOS Dev Kit Manager 检查 WS v3 服务，再启动新采集，使结果流与 IQ 采集对应。
- 麦克风被拒绝：在浏览器和操作系统设置中都允许麦克风。
- 前后声源移动方向相同：双麦系统本来无法区分前后，RMC Studio 不会伪造结果。

## 许可证与隐私

本仓库自有代码使用 MIT 许可证。NumPy、EmoraOS Dev Kit Manager Python SDK（MIT）和 Paho MQTT 是外部依赖，分别遵循自己的许可证，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。仓库不包含厂商 SDK、模型权重、服务部署、真实 IQ、录音或个人数据。
