# RMC Studio 开发者示例

RMC Studio 提供三个独立的 RMC 模块参考程序：

- 雷达点云：从设备 IQ 计算距离 FFT，并按名义天线相位差估计位置。
- 生理信号：显示本机 IQ 相位，以及通过现有 Finnox MQTT 主题收到的心率和呼吸率。
- 双麦方位：在浏览器内使用 RMC USB 双声道输入估计声源方位。

Finnox 负责硬件发现和推理服务。本仓库读取 Finnox 选中的一次采集，不另外定义扫描器、USB 协议或 MQTT 协议。浏览器界面与独立调用者使用同一套 Python 和 JavaScript 实现。

## 环境要求

- Python 3.10 至 3.13。
- 支持模块和 Web Audio 的现代浏览器；双麦方位还需要 AudioWorklet 和双声道采集。
- 雷达示例需要兼容的 Finnox 采集和 MQTT 连接文件。
- 生理信号示例需要带 WS v3 推理流程的 Finnox，以及可用的推理服务。

代码已在 Ubuntu 验证。Python 和浏览器代码没有依赖 Linux 专有接口，但 Windows 真机尚未验收。

## 从零安装

```sh
git clone git@github.com:emoraos/devkit-example-rmc-studio.git
cd devkit-example-rmc-studio
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

GitHub 仓库当前受账号权限控制。克隆前请为有读取权限的账号配置 SSH key。

以下输入均由代码生成。安装后从源码目录逐条运行，可在没有设备或服务器时检查三个算法入口。

```sh
python -m examples.point_cloud
python -m examples.vitals
node examples/stereo_direction/main.mjs
```

源码目录为 [雷达点云](examples/point_cloud/)、[生理波形和推理结果](examples/vitals/)和[双麦声源定位](examples/stereo_direction/)。

预期输出如下。第二条先输出本机相位，再解析一条示例推理消息。

```text
points=1 range=0.95 m
local phase=0.25 rad at 0.025 s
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

在 Finnox 打开 **示例程序 → RMC Studio**，选择点云、生理信号或双麦。两项雷达示例会用所选 RMC 启动所需采集。双麦示例直接打开系统音频选择。

若要对已经运行的兼容采集启动干净克隆，请填入当前系统的实际值：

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

双麦示例只需要系统 USB 音频输入：

```sh
python launch.py --mode mic --language en --open-browser
```

不传 `--mode` 时，`python launch.py` 和 `python -m rmc_studio` 都启动集成式 Studio。根目录 `launch.py` 继续作为 Finnox 打包入口，并与桌面启动器传入的参数保持一致。

### 从已有采集订阅

在 Finnox 启动原始 IQ 采集。先按开发包说明启用 Python SDK，再把变量设为当前 Viewer 连接文件和真实硬件 UID。选择生理信号时，采集也要启用远程推理。

```sh
export FINNOX_ACCESS="$PWD/viewer-access.json"
export FINNOX_HARDWARE_UID="0123456789ABCDEF01234567"
python -m examples.subscribe_radar "$FINNOX_ACCESS" "$FINNOX_HARDWARE_UID" --mode cloud
```

程序打印设备、采集 ID 和订阅状态。刚连上时可能为 `wait_iq`，收到首帧后可用同一接口读取快照。退出会关闭 SDK 和订阅连接，采集仍由 Finnox 管理。示例源码展示了两个 `with` 入口。 [subscribe_radar.py](examples/subscribe_radar.py)

## 公共 import

从源码目录运行或执行 `pip install -e .` 后使用：

```python
from rmc_studio import AccessFile, CaptureSelection, load_access
from rmc_studio.discovery import discover_rmc, select_capture
from rmc_studio.mqtt import radar_subscription
from rmc_studio.radar import (
    PhaseTrace,
    RadarProfile,
    RadarStreams,
    estimate_points,
    parse_metrics,
    spectrum,
)
```

0.1 的 import 仍可使用，并指向同一实现：

```python
from radar import Profile, PhaseTrace, estimate, spectrum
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
| 点云 | 一帧 4,096 字节 IQ，形状为 `[2,2,256,2]`，编码 `int16_le`；RF 参数必须与本次采集的 ACTIVE 摘要一致。 | 距离（米）、名义 X/Y/Z 坐标（米）和反射峰相对幅度（dB）。X 使用 TX0−TX1，Y 使用 RX1−RX0，Z 指向阵列前方。几何中心距为 2.3400 mm。装板坐标和角度精度需要标定。 |
| 生理信号 | 同一 IQ，以及 Finnox MQTT 速率结果。 | 本机 RX0/TX0 解缠相位（弧度）和经过时间（秒）、远程心率（bpm）、呼吸率（次/分），有服务字段时显示 0 至 1 的置信度。结果过期或换流时清除曲线。 |
| 双麦方位 | 操作系统提供的实时双声道音频。 | 方位角（度）、声道时差（微秒）、归一化相关峰和采样率。0° 为阵列正侧向，正角指向右麦，前后无法区分。左右麦名义间距为 31 mm，声速按 343 m/s 计算。不输出距离。 |

当前服务没有波形字段。界面显示的波形是本机雷达相位，不是模型内部信号。示例不录制 IQ、音频或 MQTT 消息。

## 项目目录

```text
launch.py                         Finnox 兼容打包入口
radar.py, streams.py              兼容 import
app.mjs, index.html, style.css    兼容浏览器入口
rmc_studio/
  access.py                       连接文件与单次采集身份校验
  discovery.py                    Finnox SDK 目录和当前采集
  mqtt.py                         仅负责 Paho 连接
  server.py                       本机资源与 JSON 服务
  radar/
    profile.py                    ACTIVE RF 参数校验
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

测试用数学方法生成 IQ 和双声道输入，不需要设备、服务、模型或人体录音。

## 版本文件

当前发行版本为 `0.2.1`。源码标记记录文件最后一次实质改动的发行版本。`VERSION_MANIFEST.json` 为每个 Git 跟踪文件写明版本，包括 JSON、许可证、文本文件和清单自身。

新发行时更新 `VERSION`、Python 包版本和实际修改的源码标记。通过 `--changed` 列出改动的文档或其他无源码标记文件。已有文件未改时保留原版本。

```sh
python tools/version_manifest.py --write --changed README.md README.zh-CN.md docs/API.md
python tools/version_manifest.py --check
```

源码根目录是 Git 检出时，检查会把清单与 `git ls-files` 及未忽略的新文件逐项比较；解压的源码包则改用文件系统扫描。缺少文件、多余条目、源码标记缺失或版本格式错误都会失败。

## 硬件与离线边界

自动测试覆盖 IQ 布局、ACTIVE 摘要、点云符号、相位缺口、MQTT 身份与时效、结果顺序和合成双麦时差。它不证明 RF 精度、装板坐标、麦克风灵敏度或 Windows 采集。

真机验收需要：

- 已知反射物放在多个距离及左右、上下位置；
- 分别验证 ACTIVE 已匹配、写 RAM 后匹配和读回不匹配；
- 推理服务返回与输入序号关联的结果；
- 左右两侧声源，并确认停止后 USB 输入已释放。

点云示例不依赖推理服务；生理信号示例依赖推理服务；双麦示例不依赖 MQTT 或雷达。

## 常见问题

- `Cannot start RMC Studio: ... paho-mqtt ...`：运行 `python -m pip install -e .`。
- `MQTT subscription was not ready after 8 s`：检查 Broker 地址、凭据、TLS 设置和应用连接文件。
- `缺少有效射频设置`：在 Finnox 重新读取 ACTIVE，再启动新的兼容采集。
- 没有推理结果：在 Finnox 检查 WS v3 服务，再启动新采集，使结果流与 IQ 采集对应。
- 麦克风被拒绝：在浏览器和操作系统设置中都允许麦克风。
- 前后声源移动方向相同：双麦系统本来无法区分前后，RMC Studio 不会伪造结果。

## 许可证与隐私

本仓库自有代码使用 MIT 许可证。NumPy 和 Paho MQTT 是外部依赖，分别遵循自己的许可证，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。仓库不包含厂商 SDK、模型权重、服务部署、真实 IQ、录音或个人数据。
