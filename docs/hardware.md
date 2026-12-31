# 硬件说明 · HMP（ES3C35P）

> 说明：HMP 与已归档的姊妹项目 **[HA Home Portal（HPH）](https://github.com/lambilly/HA-Home-Portal)** 使用同一块 **LCDWIKI ES3C35P** 3.5 寸 ESP32-S3 开发板。本文件的板级参数、外接接口口名、**天问 ASR-PRO 语音模块**接线与**电池 ADC 采样**方案整理自 HPH（1.0）；语音词表来自姊妹项目 **HA Smart Remote（HSR）**。自 v2.0.0 起硬件资料由本项目独立维护。

## 1. 硬件清单

| 项 | 型号 / 参数 |
| --- | --- |
| 开发板 | LCDWIKI ES3C35P（3.5 寸，ESP32-S3 **N16R8**：16MB Flash / 8MB PSRAM，octal PSRAM 80MHz） |
| 屏幕 | ST77922，QSPI 四线（无 DC 引脚），物理 320×480，软件旋转为 480×320 横屏 |
| 触摸 | ST77922 内置 TDDI，I2C 地址 0x55（SCL=IO39 / SDA=IO38，400kHz） |
| 背光 | PWM IO41（2kHz，LEDC） |
| 音频 | ES8311 DAC（I2S，48kHz / 16bit 单声道）+ 板载功放；板顶 `SPEAKER` 2P 座为喇叭输出（红 + / 黑 − 双绞线接喇叭，喇叭位于 ASR-PRO 核心板下方） |
| 语音 | **天问 ASR-PRO** 离线语音核心板（贴屏背面，经底板外接接口 P2 串口与主控通信） |
| 电池 | 1S 锂电池，板载 IO8 ADC 采样（1/2 分压），约 30s 上报一次电压 |
| 板载其它 | WS2812 指示灯 @ IO40（当前 HMP 2.0 固件未使用） |

### 引脚速查

| 功能 | 引脚 |
| --- | --- |
| QSPI 屏 | CLK=IO12，D0..D3=IO11 / IO13 / IO14 / IO9，CS=IO10（屏 RST 与 EN 共用，无 GPIO） |
| 触摸 I2C | SCL=IO39，SDA=IO38；触摸 RST=IO48 |
| 背光 | IO41（PWM 2kHz） |
| 音频 I2S（ES8311） | MCLK=IO17，BCLK=IO18，LRCLK=IO21，DOUT=IO15；I2C 复用触摸总线 |
| 喇叭输出 | 板顶左上角 `SPEAKER` 2P 座（红 + / 黑 − 双绞线 → 位于 ASR-PRO 核心板下方的喇叭） |
| 语音串口（ASR-PRO） | RX=IO44 ← ASR-PRO TX，TX=IO43 → ASR-PRO RX，115200 8N1 |
| 电池采样 | IO8（ADC1，12dB 衰减，1/2 分压） |
| 日志口 | USB Serial/JTAG（logger `hardware_uart: USB_SERIAL_JTAG`，UART0 留给 ASR-PRO） |

> 板级配置见 [`ha_mobile_panel/board/board_hmp.yaml`](../ha_mobile_panel/board/board_hmp.yaml)。开发板官方例程与本项目配置的差异（双软复位序列、MADCTL 禁用、ESP-IDF 固定 5.5.6 等）以该 YAML 注释为准。板级手册、原理图、引脚表请从 LCDWIKI / 微雪产品页下载（版权原因本仓库不收录）。

## 2. 底板「外接接口」

底板外接接口是三个 4 针排针，口名沿用 HPH 的确认（勿混淆）：

| 口名 | 类型 | 引脚 | 备注 |
| --- | --- | --- | --- |
| **P2** | 串口 | IO43 / IO44 + 5V + GND | 带 SL2305 刷机电路，原本留给刷机；**ASR-PRO 现接此口** |
| **P3** | 扩展 IO | IO45 / IO46 + 3.3V + GND | IO45/46 是 strapping pin（决定 flash 电压 / JTAG），外设拉电平会导致冷启动异常 |
| **P4** | I2C | SDA / SCL + 3.3V + GND | 预留 I2C 扩展 |

## 3. 天问 ASR-PRO 语音模块

离线语音识别核心板（天问 Block 开发），贴在屏背面，通过 **P2 串口** 接主控：

| P2 引脚 | 接 ASR-PRO 核心板 | 说明 |
| --- | --- | --- |
| pin1 +5V | 5V | 核心板板载 LDO 降 3.3V |
| pin2 GND | GND | 共地 |
| pin3 IO43（TXD0） | RX | 主控 → 模块，发送反馈/应答 |
| pin4 IO44（RXD0） | TX | 模块 → 主控，识别结果按行输出 |

**为什么是 P2 而不是 P3**：2026-12-03 之前 ASR-PRO 接在 P3 扩展 IO（IO45/IO46）。这两脚是 strapping pin，断电冷启动时 ASR-PRO 拉电平会让 ESP32-S3 采样错误 → **boot loop / 卡死**。迁到 P2 的 IO43/44（非 strapping）后彻底避开；logger 走 USB Serial/JTAG，UART0（IO43/44）完全空闲。

**实物接线补充**（见 [`asrpro-assembly.jpg`](asrpro-assembly.jpg)）：
- **喇叭**：装在 ASR-PRO 核心板下方，红黑双绞线接原主板顶部 `SPEAKER` 2P 座（红 + / 黑 −），并非接 ASR-PRO 的功放输出；播报与提示音都由主板 `ES8311 → 板载功放 → SPEAKER 2P → 喇叭` 出声
- **MIC**：**6027L** 麦克风，ASR-PRO 另有一对红黑线接其 MIC，负责离线语音拾音

**天问 Block 侧设置**
- 串口输出：**115200 8N1**，每条词条输出以 `\r` 结尾
- 词表从 HSR 移植（唤醒词 + 切页 / 熄屏 / 设备控制指令）；改词条需在 ASR-PRO 侧重新烧录，固件只认约定的指令字符串

**固件侧链路**

```mermaid
flowchart LR
  A["天问 ASR-PRO<br/>串口 115200，行尾 \\r"] --> B["uart_read_line_sensor<br/>ASR CMD（internal）"]
  B --> C["hmp_asr_dispatch"]
  C --> D["全量上报 MQTT<br/>state/asr（QoS1 + retain）"]
  C --> E["本地处理<br/>唤醒 / 切页 / 熄屏"]
  C --> F["非 idle 行响 ding"]
  M["MQTT cmd/asr（远程注入）"] --> C
```

- 配置位置：`ha-mobile-panel.yaml` 的 `uart: asr_uart`、`text_sensor: hmp_asr_cmd`、`script: hmp_asr_dispatch`
- 串口按行收指令（`uart_read_line_sensor` 组件），**不过滤**：`asrpro:idle` / `asrpro:listening` / 真实指令都会进调度，匹配不上的行被忽略，但**每一行都原样上报** `esphome/ha-mobile-panel-<mac6>/state/asr`（QoS1 + retain；连上 broker 时还补发一条 `asrpro:idle`，HA 重启后能立即拿到状态）
- 提示音：`idle` 静默；检测到 `idle` 以外且非空的行（`listening` / 真实指令 / 远程指令）都会在本地响一声 `ding.wav`（受「语音提示音」开关 `hmp_voice_sound` 控制）；通知 / 告警走专用提示音

**指令表（固件本地处理）**

| 指令 | 动作 |
| --- | --- |
| `LISTEN` 或含 `listening` 的行 | 唤醒点亮屏幕（需开启语音唤醒 `hmp_wake_voice`） |
| `PAGE_HOME` | 切到首页（熄屏/待机时先唤醒） |
| `PAGE_SCENE` | 切到场景页 |
| `PAGE_LIGHT` | 切到灯光页 |
| `PAGE_CURTAIN` | 切到窗帘页 |
| `PAGE_CLIMATE` | 切到空调控制页 |
| `PAGE_MUSIC` | 切到音乐页 |
| `PAGE_NOTIFY` | 切到通知页 |
| `PAGE_OVERVIEW` / `PAGE_DASH` / `PAGE_NET` / `PAGE_SYS` | 兼容 1.0 词条 → 回到首页 |
| `SCREEN_SLEEP` | 熄屏 |
| 其它文本 | 固件不处理，原样上报 `state/asr`，由 HA / Node-RED 解析为设备控制指令 |

**远程注入**（HA / Node-RED 测试与联动）：向 `esphome/ha-mobile-panel-<mac6>/cmd/asr` 发一条指令原文（等同串口收到一行）；JSON 载荷带 `"mac"` 时按本机编号过滤。设备完成首次配网（adopted）后才会执行。

## 4. 电池与电量显示

- **电池**：1S 锂电池（标称 3.7V / 满电 4.2V），接板载电池座；板载 **1/2 分压**（1% 精度电阻）送 **IO8 ADC**
- **固件配置**（`ha-mobile-panel.yaml`）：

```yaml
sensor:
  - platform: adc
    pin: GPIO8
    id: hmp_battery_v
    name: "Battery Voltage"
    icon: mdi:battery
    update_interval: 33s   # 与 30s 的 uptime / wifi_rssi 错开，避免同帧批量上报 MQTT 造成尖峰
    attenuation: 12dB
    filters:
      - multiply: 2.0      # IO8 为 1/2 分压，还原电池电压
```

- **首页顶栏显示**（`ui_common.yaml`）：从左到右 `WIFI — 2px — 电池图标 — 0px — 电量百分比`（贴右缘 12px，百分比宽度随 1/2/3 位数自适应）
- **电量百分比**（线性近似，1% 步进）：

  `pct = round((V − 3.3) × 90 / 0.7)`，钳位 `3..100` → 3.3V = 0%、4.0V = 90%、≥4.1V = 100%，最低显示 `3%`

- **图标与配色**（按电压分档）：

| 电池电压 | 图标（MDI） | 颜色 |
| --- | --- | --- |
| ≥ 4.0V | `mdi:battery-high`（F12A3） | 绿 `0x59D98B` |
| 3.5V – 4.0V | `mdi:battery-medium`（F12A2） | 白 `0xFFFFFF` |
| 3.3V – 3.5V | `mdi:battery-low`（F12A1） | 黄 `0xFFD54F` |
| < 3.3V | `mdi:battery-low`（F12A1） | 红 `0xFF5252` |

  百分比文字统一纯白，仅图标保留电压语义色。

- **已知限制**：百分比是线性近似，不贴合真实放电曲线，没有库仑计；ADC 无校准（±5% 误差），大电流时内阻压降会让读数偏低，深度放电时百分比会提前掉到低位。

## 5. 音频

- ES8311 DAC，I2S 48kHz / 16bit 单声道，`media_player` 走 `speaker` 平台播报提示音（`hmp_ding.wav` / `hmp_notify.wav` / `hmp_alarm.wav`）
- **喇叭输出**：开发板顶部左上角标 `SPEAKER` 的 2P 白座，经红（+）/ 黑（−）双绞线接位于 ASR-PRO 核心板下方的喇叭；音频链路为 `ES8311 DAC → 板载功放 → SPEAKER 2P → 喇叭`。本地提示音与 HA TTS 播报均走这一路，实物接线见 [`asrpro-assembly.jpg`](asrpro-assembly.jpg)
- 音量设置项（默认 75%）直接写本机扬声器增益；「静音」时全部提示音静音
- 语音反馈 `ding`、通知 `notify`、告警 `alarm` 三类提示音分离；远程播报入口为 MQTT `cmd/ack`
