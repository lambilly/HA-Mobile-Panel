<div align="center">

# HA Mobile Panel · HMP

**基于 ESPHome + Home Assistant 的 3.5" 横屏全屋触控面板 · v2.0.0**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform: ESP32-S3](https://img.shields.io/badge/Platform-ESP32--S3-red.svg)](https://www.espressif.com/en/products/socs/esp32-s3)
[![Framework: ESPHome](https://img.shields.io/badge/Framework-ESPHome%202026.12-31A8DC.svg)](https://esphome.io)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-Enabled-41BDF5.svg)](https://www.home-assistant.io)

480×320 横屏 · LVGL 9 · 一份通用固件通刷任意台面板（按 MAC 后 6 位自动区分）

<img src="docs/screenshots/home.png" width="720" alt="HMP 首页">

</div>

---

## 项目简介

**HA Mobile Panel（HMP）** 是针对 LCDWIKI **ES3C35P** 3.5 寸 ESP32-S3 触控屏（480×320，ST77922 QSPI + 内置 TDDI 触摸）开发的**移动全屋控制面板**固件：ESPHome 2026.12 + LVGL 9 全部 UI 编译进固件，通过 MQTT 与 Home Assistant 双向联动，带锂电池供电与通知推屏。

> **硬件资料来源**：硬件清单 / 引脚定义 / 板级参数 / **天问 ASR-PRO 语音模块** / **电池 ADC 采样** 整理在 [`docs/hardware.md`](docs/hardware.md)，本仓库对应 `ha_mobile_panel/board/board_hmp.yaml`。

### 与 HCP 的定位分工

**HMP 与 [HA Control Panel（HCP）](https://github.com/lambilly/HA-Control-Panel) 是一对姊妹项目**，按安装形态与通信方式分工、各自独立维护，共同接入同一套 Home Assistant：

| 维度 | **HMP（本项目）** | **[HCP](https://github.com/lambilly/HA-Control-Panel)** |
|---|---|---|
| 形态 | 移动面板（手持 / 可挪动摆放） | 固定 86 型墙面面板 |
| 电池 | 有 1S 锂电池，带电量显示 | 无电池，墙面 24V 供电 |
| 通信 | 可外网 MQTT | 仅内网 ESPHome Native API |
| 通知 | 有通知推屏链路 | 无通知推屏 |

手持移动与消息提醒用 HMP，墙面固定控制点用 HCP。

### 功能一览

- **480×320 横屏 UI**：首页（64px 大时钟 + 农历 + 天气、场景宫格、顶栏三状态图标）+ 场景 / 灯光 / 窗帘 / 空调 / 音乐二级页 + 通知页 + 设置页（含 6 个设置子页）
- **待机与熄屏两段式**：待机超时 `1 / 3 / 5 分钟` + 独立「自动熄屏」开关（关 = 只待机不熄屏）
- **三种待机样式**：环境（毛玻璃卡片）/ 时钟（极简对称）/ 背景图（壁纸 + 底部毛玻璃卡片），壁纸可在设置里切换
- **顶栏三状态图标**：通知铃铛（有未读=黄 / 无=灰）、手机在线（无在线灰 / Nova13 橙 / Nova12 粉 / 都在线绿）、车位状态（R3 起空闲=灰 / 轩逸=橙 / 比亚迪=粉，其余灰）；三图标在首页顶栏与待机界面同样显示
- **通知推屏**：HA `persistent_notification.create` → 模板传感器 → Node-RED 清洗 → MQTT `cmd/notify` → 屏端 30 槽缓冲 → 通知页 / 铃铛变色
- **一份固件通刷**：`name_add_mac_suffix: true`，开机读取本机 MAC 后 6 位写入 NVS，热点名 / MQTT 主题 / 设备名全部运行时生成
- **配网**：首次开机热点 `HMP Hotspot <mac6>`（密码 `hmp12345`）→ 浏览器 `192.168.4.1` 填 WiFi；同时支持蓝牙 Improv / USB 串口 Improv
- **离线语音**：天问 ASR-PRO 核心板接底板 P2 串口（IO43/IO44，115200），识别结果按行进固件，本地处理唤醒 / 切页 / 熄屏，其余指令原样上报 HA；首页顶栏显示语音状态（空闲 / 聆听中 / 执行中）
- **提示音与电池**：ES8311 DAC + I2S 播放提示音（默认音量 75%）；IO8 ADC 采样 1S 锂电池电压，首页顶栏显示分色电池图标与电量百分比

## 界面预览

无需硬件即可看完整 UI：[`hmp_firmware/preview/index.html`](hmp_firmware/preview/index.html) —— 1:1 浏览器模拟器（480×320，可点击交互，右侧有快速跳页与状态演示），内嵌子集字体与模型，直接双击打开。

> 以下截图全部由该模拟器生成：`python hmp_firmware/tools/shoot_screenshots.py`（2x 输出 960×640，存放在 [`docs/screenshots/`](docs/screenshots/)）。

### 主界面

| 首页 | 场景 |
| :---: | :---: |
| <img src="docs/screenshots/home.png" width="420" alt="首页"> | <img src="docs/screenshots/scene.png" width="420" alt="场景"> |
| **灯光** | **灯光 · 房间** |
| <img src="docs/screenshots/light.png" width="420" alt="灯光"> | <img src="docs/screenshots/light-detail.png" width="420" alt="灯光房间"> |
| **窗帘** | **窗帘 · 控制** |
| <img src="docs/screenshots/curtain.png" width="420" alt="窗帘"> | <img src="docs/screenshots/curtain-detail.png" width="420" alt="窗帘控制"> |
| **空调 · 控制** | **通知** |
| <img src="docs/screenshots/climate.png" width="420" alt="空调控制"> | <img src="docs/screenshots/notify.png" width="420" alt="通知"> |
| **客厅音乐** | **书房音响** |
| <img src="docs/screenshots/music.png" width="420" alt="客厅音乐"> | <img src="docs/screenshots/music-study.png" width="420" alt="书房音响"> |

### 设置 · 引导 · 启动

| 设置 | 显示与亮度 | 待机与屏保 |
| :---: | :---: | :---: |
| <img src="docs/screenshots/settings.png" width="272" alt="设置"> | <img src="docs/screenshots/settings-display.png" width="272" alt="显示与亮度"> | <img src="docs/screenshots/settings-standby.png" width="272" alt="待机与屏保"> |
| **个性化** | **声音** | **系统信息** |
| <img src="docs/screenshots/settings-personal.png" width="272" alt="个性化"> | <img src="docs/screenshots/settings-sound.png" width="272" alt="声音"> | <img src="docs/screenshots/settings-system.png" width="272" alt="系统信息"> |
| **硬件信息** | **首次接入引导** | **启动页** |
| <img src="docs/screenshots/settings-hardware.png" width="272" alt="硬件信息"> | <img src="docs/screenshots/provision.png" width="272" alt="首次接入引导"> | <img src="docs/screenshots/boot.png" width="272" alt="启动页"> |

### 待机三种样式

| 环境（毛玻璃卡片） | 时钟（极简对称） | 背景图（壁纸 + 底部卡片） |
| :---: | :---: | :---: |
| <img src="docs/screenshots/standby-env.png" width="272" alt="待机·环境"> | <img src="docs/screenshots/standby-clock.png" width="272" alt="待机·时钟"> | <img src="docs/screenshots/standby-wallpaper.png" width="272" alt="待机·背景图"> |

## 仓库结构

| 路径 | 说明 |
| --- | --- |
| `ha-mobile-panel.yaml` | ESPHome 主配置（WiFi / MQTT / API / LVGL / 音频 / 全局变量 / 页面 packages 引入） |
| `ha_mobile_panel/board/board_hmp.yaml` | 板级配置 ES3C35P：ESP32-S3 N16R8、QSPI 引脚、ST77922 显示与初始化序列、背光、I2C 触摸 |
| `ha_mobile_panel/components/st77922_hmp/` | 自定义 ST77922 QSPI 显示 + TDDI 触摸驱动组件 |
| `ha_mobile_panel/components/uart_read_line_sensor/` | 串口按行收指令组件（ASR-PRO 语音模块） |
| `ha_mobile_panel/ui_ha_mobile_panel/` | LVGL 页面 YAML（首页 / 场景 / 灯光 / 窗帘 / 空调 / 音乐 / 环境 / 通知 / 设置 / 配网 / 待机刷新 / 字体表等） |
| `ha_mobile_panel/include/` | C++ 头文件：通知环形缓冲、字符集、农历、主题、状态图标配色、热点名等 |
| `ha_mobile_panel/ha/` | HA 侧配套包（推送 / 控制桥 / 通知桥 / TTS / 最新通知模板传感器 / Lovelace 卡片） |
| `ha_mobile_panel/assets/` · `sounds/` · `fonts/` | 壁纸与图标、提示音 wav、Noto Sans SC 与 Material Design Icons 字体 |
| `ha_mobile_panel/secrets.yaml.example` | 密钥模板（复制到 esphome 根目录为 `secrets.yaml`） |
| `docs/hardware.md` | 硬件说明：板级引脚、底板 P2/P3/P4 外接接口、天问 ASR-PRO 接线与指令表、电池 ADC 与电量映射 |
| `docs/notification-pipeline.md` | 通知推屏链路全流程：HA 模板传感器 → Node-RED 清洗 → MQTT → 固件入库 → 通知页 |
| `docs/screenshots/` | README 界面预览截图（由 `shoot_screenshots.py` 从模拟器生成，960×640） |
| `hmp_firmware/preview/index.html` | 1:1 浏览器 UI 模拟器成品 |
| `hmp_firmware/tools/` | 模拟器模板 `preview_template.html`、生成脚本 `gen_preview.py`、截图脚本 `shoot_screenshots.py` |
| `hmp_firmware/release/README.md` | 成品固件交付说明（`.factory.bin` 内嵌编译机 MQTT 凭据，**不随仓库提交**，见该文件） |

## 硬件清单

| 项 | 型号 / 参数 |
| --- | --- |
| 开发板 | LCDWIKI ES3C35P（3.5 寸，ESP32-S3 N16R8：16MB Flash / 8MB PSRAM） |
| 屏幕 | ST77922，QSPI 四线（无 DC 引脚），物理 320×480，软件旋转为 480×320 横屏 |
| 触摸 | ST77922 内置 TDDI，I2C 地址 0x55（SCL=IO39 / SDA=IO38，400kHz），触摸 RST=IO48 |
| 背光 | PWM IO41（2kHz） |
| 音频 | ES8311 DAC（I2S：MCLK IO17 / BCLK IO18 / LRCLK IO21 / DOUT IO15，48kHz/16bit 单声道）+ 板载功放；板顶 `SPEAKER` 2P 座为喇叭输出（红 + / 黑 − 双绞线接位于 ASR-PRO 核心板下方的喇叭） |
| 语音 | **天问 ASR-PRO** 离线语音核心板（贴屏背面，接底板外接接口 P2 串口：+5V / GND / IO43 TX / IO44 RX，115200 8N1，行尾 `\r`） |
| 电池 | 1S 锂电池，IO8 ADC 采样（板载 1/2 分压，12dB 衰减，固件 ×2 还原），约 30s 上报 |
| 屏幕引脚 | QSPI CLK=IO12，D0..D3=IO11/IO13/IO14/IO9，CS=IO10 |
| 底板外接接口 | P2 串口（IO43/44 + 5V，带 SL2305 刷机电路）、P3 扩展 IO（IO45/46 + 3.3V）、P4 I2C（SDA/SCL + 3.3V） |

> 完整接线、天问 Block 设置、ASR 指令表与电量换算见 **[`docs/hardware.md`](docs/hardware.md)**。板级手册、原理图、引脚表请从 LCDWIKI / 微雪产品页下载（版权原因本仓库不收录）；开发板官方例程与本项目 `board_hmp.yaml` 的差异（双软复位、MADCTL 禁用等）已在 YAML 注释中说明。

### 语音模块（天问 ASR-PRO）

- 贴屏背面，接底板 **P2 串口**：`+5V → 核心板 5V（板载 LDO 降 3.3V）`、`GND → GND`、`IO43（TXD0）→ 核心板 RX`、`IO44（RXD0）← 核心板 TX`
- 不用 P3 扩展 IO（IO45/46）的原因：这两脚是 strapping pin，ASR-PRO 拉电平会导致冷启动 boot loop；IO43/44 非 strapping，logger 走 USB Serial/JTAG，UART0 完全空闲
- 天问 Block 串口输出设为 **115200**、指令以 `\r` 结尾；固件 `uart_read_line_sensor` 按行收指令 → `hmp_asr_dispatch`，全量上报 MQTT `state/asr`（QoS1 + retain），`idle` 静默、其余行响一声 ding
- 本地指令：`LISTEN` / `listening`（唤醒点屏）、`PAGE_HOME` / `PAGE_SCENE` / `PAGE_LIGHT` / `PAGE_CURTAIN` / `PAGE_CLIMATE` / `PAGE_MUSIC` / `PAGE_NOTIFY`（切页）、`SCREEN_SLEEP`（熄屏）；其它文本由 HA / Node-RED 解析为设备控制；HA 侧可用 MQTT `cmd/asr` 远程注入同款指令
- 喇叭装在 ASR-PRO 核心板下方，其红黑双绞线接原主板顶部 `SPEAKER` 2P 座（红 + / 黑 −）：链路 `ES8311 → 板载功放 → SPEAKER 2P → 喇叭`，本地提示音与 HA TTS 播报均走这一路；ASR-PRO 另有一对红黑线接其 **6027L MIC（麦克风）**用于离线拾音

![天问 ASR-PRO 离线语音模块实物接线](docs/asrpro-assembly.jpg)

### 电池与电量

- IO8 ADC（12dB 衰减，`multiply: 2.0` 还原 1/2 分压），实体 `Battery Voltage`（`hmp_battery_v`），约 30s 上报
- 首页顶栏显示 `WIFI — 电池图标 — 电量百分比`；百分比按线性公式 `round((V − 3.3) × 90 / 0.7)` 钳位 `3..100`（3.3V=0%、4.0V=90%、≥4.1V=100%）
- 图标分色：≥4.0V `battery-high` 绿 / 3.5–4.0V `battery-medium` 白 / 3.3–3.5V `battery-low` 黄 / <3.3V `battery-low` 红；百分比文字纯白

## 快速开始

### 1. 密钥

```bash
cp ha_mobile_panel/secrets.yaml.example secrets.yaml   # 放在与 ha-mobile-panel.yaml 同级
```

填入 WiFi / MQTT / API key（ESPHome 在线生成器可生成 32 字节 base64 密钥）。

### 2. 编译与烧录

1. 在 ESPHome Dashboard 中添加 `ha-mobile-panel.yaml`
2. 首次 USB 线刷（`esphome run ha-mobile-panel.yaml`），之后 OTA
3. 刷完自动重启进首次接入引导页；按屏幕提示连热点 `HMP Hotspot <mac6>` → 打开 `192.168.4.1` 填 2.4G WiFi

> 注意：LVGL UI 与字体全部编译进固件，任何 UI / 字体改动都要重新编译并烧录才生效。

### 3. HA 侧集成

| 文件 | 部署位置 |
| --- | --- |
| `ha_mobile_panel/ha/hmp_*.yaml` | HA `/config/packages/`（推送 `hmp_display_push.yaml`、通知桥 `hmp_display_notify_bridge.yaml`、控制桥 `hmp_control_bridge.yaml`、TTS `hmp_tts.yaml`） |
| `ha_mobile_panel/ha/lovelace_hmp_control_card.yaml` | 导入仪表盘（可选） |
| `ha_mobile_panel/ha/hmp_notify_latest_sensor.yaml` | 贴进 `template.yaml`（通知链路所需模板传感器） |

### 4. 通知推屏链路（Notification Pipeline）

屏幕上的通知不是屏自己去 HA 拉的，而是一条单向推送链路：

```mermaid
flowchart LR
  A["persistent_notification.create<br/>(Node-RED / 自动化 / UI)"] --> B["HA 模板触发器<br/>sensor.zui_xin_tong_zhi"]
  B --> C["Node-RED events:state<br/>属性获取 → 拼装与清洗"]
  C --> D["按面板补 mac"]
  D --> E["MQTT<br/>esphome/ha-mobile-panel-{mac6}/cmd/notify"]
  E --> F["ESPHome on_message<br/>mac 校验 → 30 槽通知缓冲"]
  F --> G["首页铃铛变色 + 通知页"]
```

- **HA 侧**：`template.yaml` 里一个事件驱动的模板传感器 `sensor.zui_xin_tong_zhi`，监听所有 `persistent_notification.create` 调用，把标题、清洗过的正文、`notify_id` 放 attributes，state 用时间戳保证每次都能触发状态变化。示例见 [`ha_mobile_panel/ha/hmp_notify_latest_sensor.yaml`](ha_mobile_panel/ha/hmp_notify_latest_sensor.yaml)。
- **Node-RED 侧**：`events:state` 触发 → 「属性获取」归一化换行并做 15 秒去抖 → 「拼装与清洗」把 HTML/Markdown/URL、`#`、box-drawing 分隔线清掉，`【】` 里的 emoji 按映射表换成带色 MDI 图标（未命中→★），正文其余 emoji 与字库外字符一律剔除，按 425px 硬折行、UTF-8 安全截断到 3400B → 每台面板一条分支补上 `"mac"` → QoS 1 推到 `esphome/ha-mobile-panel-<mac6>/cmd/notify`。
- **固件侧**：订阅 `esphome/+/cmd/notify`，`mac` 与本机 MAC 后 6 位一致才入列；`ns_notify::push` 再做归一化 / 断条 / 425px 折行 / 标题+正文去重，进 30 槽环形缓冲；首页铃铛有未读变黄，通知页支持翻页、显示时间与未读计数，可选「通知唤醒」自动亮屏并跳到通知页。

完整流程、MQTT 载荷契约、字符集/图标规则、分段测试与排错表见 **[`docs/notification-pipeline.md`](docs/notification-pipeline.md)**。

## MQTT 主题约定

根主题：`esphome/ha-mobile-panel-<mac6>`（`<mac6>` = 设备 MAC 后 6 位小写十六进制），方向由路径语义区分：

| 主题 | 方向 | 说明 |
| --- | --- | --- |
| `cmd/frame` | HA → 屏 | 状态帧（QoS1 + retain），屏端一次解析 |
| `cmd/notify` | HA → 屏 | 通知推送（须带 `"mac":"<mac6>"`） |
| `cmd/asr` / `cmd/ack` | HA → 屏 | 语音指令 / 确认（`cmd/asr` 为 ASR 指令原文远程注入） |
| `state/logs` · `state/heartbeat` · `state/reset_reason` · `state/set` · `state/asr` | 屏 → HA | 日志 / 心跳 / 复位原因 / 控制回传 / 语音状态 |

`mqtt.log_topic` 编译期只能是固定字符串，固件在开机时通过 `set_log_message_template()` 运行时切到 `esphome/ha-mobile-panel-<mac6>/state/logs`，因此多台 HMP 的日志按 MAC 分离、不会互相覆盖（R99）。

## 重新生成模拟器与 README 截图

```bash
python hmp_firmware/tools/gen_preview.py          # 重建 hmp_firmware/preview/index.html（16 页 + 设置/待机等扩展页）
python hmp_firmware/tools/shoot_screenshots.py    # 用无头 Chrome 截各页面 → docs/screenshots/*.png
```

- `gen_preview.py`：解析 `ha_mobile_panel/ui_ha_mobile_panel/` 的页面与字体表，把页面渲染进 `hmp_firmware/preview/index.html`（需 `pyyaml` 与 Pillow，模板见 `hmp_firmware/tools/preview_template.html`）
- `shoot_screenshots.py`：给模拟器注入「只保留 480×320 屏幕区域」的覆盖样式，以 2x 缩放输出 960×640 PNG（需 Chrome / Chromium，可用 `--chrome` 或环境变量 `CHROME` 指定路径），生成 README 中用到的 22 张截图

## 版本与沿革

- 固件基线 **v2.0.0**（`project.version` 见 `ha-mobile-panel.yaml`）
- 与固定 86 型面板 **[HA Control Panel（HCP）](https://github.com/lambilly/HA-Control-Panel)** 构成一对姊妹项目，定位分工见「与 HCP 的定位分工」

## 许可

[MIT](LICENSE)
