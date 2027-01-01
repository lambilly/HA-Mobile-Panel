#pragma once

#include "esphome/components/i2c/i2c.h"
#include "esphome/components/touchscreen/touchscreen.h"
#include "esphome/core/component.h"
#include "esphome/core/gpio.h"

namespace esphome::st77922_hmp {

using namespace touchscreen;

class ST77922Touchscreen : public Touchscreen, public i2c::I2CDevice {
 public:
  void setup() override;
  void dump_config() override;

  void set_reset_pin(GPIOPin *pin) { this->reset_pin_ = pin; }
  void set_interrupt_pin(InternalGPIOPin *pin) { this->interrupt_pin_ = pin; }

 protected:
  void update_touches() override;

  GPIOPin *reset_pin_{nullptr};
  InternalGPIOPin *interrupt_pin_{nullptr};

  // 控制器支持的最大触点数（上电从 0x0009 读出），决定每次要读多少字节把 FIFO 排空
  uint8_t max_points_{1};
  // 连续读失败计数，用于避免日志刷屏
  uint16_t read_fail_count_{0};

  // ---- 上电冷静期（断电重启后按键自己乱跳乱按）----
  // 冷启动瞬间 3.3V 电源与 TDDI 触摸控制器尚未稳定，I2C 上会出现连续多帧
  // "坐标看似合理"的假触点，两帧空间一致防幽灵也拦不住，表现为开机后页面/按键
  // 自己乱跳约 1~2 秒后恢复。setup() 记起点，期间照常读以排空 FIFO 但不上报。
  static const uint32_t BOOT_SETTLE_MS = 1500;
  uint32_t boot_ms_{0};
  bool boot_settle_active_{true};

  // ---- 幽灵触摸防护（EMI 多帧确认 + 同坐标连点风暴抑制）----
  // 车载环境（热点手机贴屏发射 / 车载电源纹波）会在 I2C 数据上产生假触点：
  //   · 单帧毛刺：一帧合格就上报会导致无人触摸时页面乱切
  //   · 持续稳定假触点：相邻两帧坐标也一致，旧两帧确认照样放行，并按住→松开
  //     的节律反复点击同一格（表现为次卧床头灯自己被 toggle）
  // 策略：未确认前先记候选点，连续 CONFIRM_FRAMES 帧坐标相近才上报；
  //   同坐标区域在 GHOST_WINDOW_MS 内重复按下达到 GHOST_LIMIT 次即判定假触点风暴，
  //   锁定 GHOST_LOCK_MS 不上报并打日志。
  static const uint8_t CONFIRM_FRAMES = 3;          // 30ms/帧 → 90ms 确认
  static const uint32_t GHOST_WINDOW_MS = 3000;
  static const uint8_t GHOST_LIMIT = 3;
  static const uint32_t GHOST_LOCK_MS = 5000;
  bool phantom_pending_valid_{false};   // 有候选点待确认
  int16_t phantom_pending_x_{0};        // 候选点坐标（原生竖屏系）
  int16_t phantom_pending_y_{0};
  uint8_t confirm_frames_{0};           // 连续相近坐标帧数
  bool touch_confirmed_{false};         // 当前触摸已通过多帧确认
  uint16_t phantom_count_{0};           // 被过滤掉的候选数（诊断用）
  uint32_t last_press_ms_{0};           // 上一次确认按压时刻
  int16_t last_press_x_{0};
  int16_t last_press_y_{0};
  uint8_t repeat_press_count_{0};       // 窗口内同区域确认按压次数
  uint32_t ghost_lock_until_ms_{0};     // 假触点风暴锁定截止时刻（0=未锁）

  // ---- 释放消抖（防一次按压被拆成两次 click）----
  // 故障现象：音乐播放/暂停键（on_click + toggle）有时按一下没反应——
  //   一次物理按压变成 PRESS→RELEASE→PRESS→RELEASE = 两次 click = toggle 两次，
  //   最终状态不变（播放→暂停→播放）。
  // 根因：旧逻辑把「I2C 读失败」和「明确读到无触点」混在一起计数，连续 2 帧就
  //   强制清 touch_confirmed_ 产生假 RELEASE；手指还在按时下一帧重新走两帧确认
  //   → 第二次 PRESS。QSPI/PSRAM 抢总线时 I2C 读失败连续 2 帧很常见。
  // 修复策略：
  //   1) I2C 读失败（数据不可信）只补报保持 PRESS，不推进释放计数；
  //   2) 只有明确读到「无触点」才推进释放计数，需连续 RELEASE_FRAMES 帧才判定
  //      真松手；期间任何有效触点帧都会把计数清零。
  //   这样一次物理按压期间绝不会出现中途 RELEASE → 不会 double-click。
  // 代价与再修复（2026-12-05 用户反馈"按一下没反应/不灵"）：
  //   消抖期越长，CLICKED 越迟（松手后要等满阈值才 release），且快速连点的
  //   第二次按压会被合并进同一次按压（不产生第二次 click）。故：
  //   3) RELEASE_FRAMES 从 3 降到 2（60ms），TDDI 抖动极少连续 2 帧全空；
  //   4) 消抖期内又收到新触点 → 本帧不上报让基类先完成 RELEASE，
  //      下一帧重新走两帧确认 → 快速连点拆成两次独立 click（见 cpp）。
  static const uint8_t RELEASE_FRAMES = 2;   // 明确无触点的连续帧数阈值（30ms/帧 → 60ms）
  uint8_t release_frames_{0};        // 连续「明确无触点」帧数（0=正常触摸中）
  int16_t last_confirmed_x_{0};      // 最近一次上报坐标（原生竖屏系）
  int16_t last_confirmed_y_{0};

  // 明确无触点帧：未达阈值则补报上一坐标保持 PRESS；达阈值返回 false 由调用方判定真释放
  bool hold_touch_if_confirmed_() {
    if (!this->touch_confirmed_) return false;
    if (this->release_frames_ < RELEASE_FRAMES) {
      this->release_frames_++;
      this->add_raw_touch_position_(0, this->last_confirmed_x_, this->last_confirmed_y_, 0);
      return true;
    }
    return false;
  }
};

}  // namespace esphome::st77922_hmp
