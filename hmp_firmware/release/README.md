# HMP 成品固件交付说明

> ⚠️ **本仓库不提交 `factory.bin` / `ota.bin`**：成品固件用自用的 `secrets.yaml` 编译，**内嵌编译机的 MQTT broker 地址、用户名和密码**（WiFi 账号密码是配网时写入 NVS 的，不在固件里），不能公开。`.gitignore` 已忽略 `hmp_firmware/release/*.bin` 与 `*.factory.bin`。需要成品固件请按下方「自行编译」，或把自制固件放 GitHub Release 附件（不要进仓库历史）。

## 自行编译

1. 复制密钥模板并填自己的值（放在与 `ha-mobile-panel.yaml` 同级）：
   ```bash
   cp ha_mobile_panel/secrets.yaml.example secrets.yaml
   ```
2. ESPHome Dashboard 打开 `ha-mobile-panel.yaml` 编译（或命令行 `esphome compile ha-mobile-panel.yaml`），产物在 `.esphome/build/ha-mobile-panel/.pioenvs/ha-mobile-panel/firmware.factory.bin`。
3. 源码基线 **v2.0.0**（`project.version` 见 `ha-mobile-panel.yaml`；一份固件通刷所有 HMP 面板，`name_add_mac_suffix: true` 按 MAC 后 6 位自动区分设备）。

## 成品包校验（本机自编译记录）

| 项 | 值 |
| --- | --- |
| 源码版本 | `v2.0.0-R5`（`20270101-R5`，当前 `project.version`） |
| 当前成品版本 | `v2.0.0-R5`（`20270101-R5`，2027-01-02 20:10 编译，已覆盖本目录两个 bin） |
| factory 成品 | `ha-mobile-panel-firmware.factory.bin`，6,009,904 字节，MD5 `d4a2c5701cb1cd98f7c237c13d330d37` |
| OTA 成品 | `ha-mobile-panel-firmware.ota.bin`，5,944,368 字节，MD5 `ab18b388c974472053ccb24a9f51d4a3` |
| 硬件 | ES3C35P（ESP32-S3，480×320，ST77922 TDDI 触摸，ES8311 音频） |
| 说明 | 成品含 R0~R5 全部修复：通知 mac 校验、MQTT 日志按 mac6 分离、通知容量 30、待机两段式、音量默认 75%、顶栏三图标（铃铛/手机/车位，空闲车位灰）、三种待机样式、DMA 堆根因修复，以及 R5 的 LVGL 暂停守护/语音唤醒清抑制标志/反馈音错峰/串口单行投递；已移除 Loop Time 与 WiFi BSSID 实体 |

> 历史成品：`v2.0.0-R2`（6,007,968 字节，MD5 `7637c95e3b880c24550683344335a49c`）

## 刷机

1. Type-C 线接电脑，浏览器打开 <https://web.esphome.io> → **Connect**（选串口）→ **Install** → 选编译出的 `firmware.factory.bin`（分区方式选 **Factory**）。USB 线刷最稳，首次刷入不建议 WiFi OTA。
2. 刷完自动重启进首次接入引导页。

## 配网与接入

1. **热点配网**：首次开机面板开热点 **`HMP Hotspot <mac6>`**（`<mac6>` = 设备 MAC 后 6 位，小写十六进制），密码 **`hmp12345`**。手机连上热点后打开 `192.168.4.1`（或自动弹出的配网页）填自家 **2.4G** WiFi，无需账号密码。也支持蓝牙 Improv / USB 串口 Improv 配网。
2. **设备编号**：开机自动把硬件 MAC 后 6 位写入 NVS，决定热点名、MQTT 设备名 `HMP MQTT <mac6>` 与 MQTT 主题根 `esphome/ha-mobile-panel-<mac6>`，无需手输。
3. **HA / MQTT**：固件所有下行数据走 MQTT（`esphome/ha-mobile-panel-<mac6>/cmd/*`），HA 侧配套包在 `ha_mobile_panel/ha/`：
   - `hmp_display_notify_bridge.yaml`：通知推屏（`script.hmp_notify_to_screen` + `hmp_notify` 事件转发）
   - 其余 `hmp_control_bridge.yaml` / `hmp_display_push.yaml` / `hmp_tts.yaml` 按需选用
4. **通知推屏链路**（persistent_notification → 模板传感器 → Node-RED → MQTT → 屏幕）见 [`docs/notification-pipeline.md`](../../docs/notification-pipeline.md)。

## 版本记录（只列成品包；历史版本号统一大写 R，与屏幕显示一致：R0/R1/R2 依次对应旧 R81/R84/R97）

| 版本 | 日期 | 要点 |
| --- | --- | --- |
| v2.0.0-R5 | 2027-01-02 | **当前定版（已出成品）**：显示冻结修复（LVGL 暂停守护 2s 兜底 resume + 清唤醒抑制标志、串口一次只投递一行）、语音唤醒分支先清 `hmp_wake_suppress`（首唤不刷新）、唤醒反馈音延后 400ms 与 QSPI 刷新错峰（避开 `spi:186 err 101`）、删除 Loop Time / WiFi BSSID 实体；factory 与 OTA 两个成品同批编译；与 LB01 同号 |
| v2.0.0-R4 | 2027-01-01 | UI 动态 MQTT 主题、TDDI 上电冷静期与幽灵连点防护、内存看门狗（30s，阈值 largest<4096 或 dma<6144）、熄屏巡检早退、屏保亮度 75%、micro-opus 编译警告精准消除、回滚 PSRAM 迁移（修复 SPI DMA 0x101 导致的画面/触摸失效与重启）；与 LB01 同号 |
| v2.0.0-R3 | 2026-12-31 | 统一 HMP 与 LB01 版本号为 v2.0.0-R3；MQTT 日志按 mac6 分离、通知容量 30、首页车位图标 x321 且空闲改灰、模拟页与截图同步 |
| v2.0.0-R2 | 2026-12-30 | 编译修复（lv_obj_update_layout(page->obj)、snprintf 格式）、首页手机图标 19px 并与车位垂直中线对齐、手机/车位按三字「执行中」预留并缩间距 |
| v2.0.0-R1 | 2026-12-30 | 待机两段式改造：取消「从不」档，新增独立「自动熄屏」开关（关=只待机不熄屏），旧 NVS 一次迁移 |
| v2.0.0-R0 | 2026-12-30 | 首页铃铛热区、场景键随模式变图标/颜色、音乐键状态对齐 HCP + 图标旋转、灯光三级布局对齐、二三级标题与返回箭头居中 |

## 更新约定

每次重新编译后：把新的 `firmware.factory.bin` 与 `firmware.ota.bin` 覆盖到本目录（不进 git）→ 更新上面的版本 / 大小 / MD5 与版本记录。
