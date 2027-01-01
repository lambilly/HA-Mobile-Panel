#include "st77922_hmp.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

namespace esphome::st77922_hmp {

static const char *const TAG = "st77922_hmp";

// ST77922 TDDI 触摸寄存器（16 位地址，大端发送）
static const uint16_t REG_TOUCH_INFO = 0x0010;   // bit3 = 有触摸
static const uint16_t REG_MAX_POINTS = 0x0009;   // 支持的触点数
static const uint16_t REG_POINT0 = 0x0014;       // 首点数据
static const uint8_t POINT_SIZE = 7;             // 每点 7 字节
static const uint8_t MAX_POINTS_LIMIT = 5;       // 协议上限
static const uint8_t INFO_TOUCH_MASK = 0x08;     // 有触摸
static const uint8_t POINT_VALID_MASK = 0x80;    // 该点有效
static const uint8_t POINT_XY_MASK = 0x3F;       // X/Y 高 6 位

void ST77922Touchscreen::setup() {
  ESP_LOGCONFIG(TAG, "Setting up ST77922 touchscreen...");

  // 触摸控制器复位：低电平 10ms，然后放高等它启动（与厂家例程一致）
  if (this->reset_pin_ != nullptr) {
    this->reset_pin_->setup();
    this->reset_pin_->digital_write(false);
    delay(10);
    this->reset_pin_->digital_write(true);
    delay(100);
  }

  // 中断引脚仅作输入保留（本驱动用轮询，不依赖中断上报）
  if (this->interrupt_pin_ != nullptr) {
    this->interrupt_pin_->pin_mode(gpio::FLAG_INPUT | gpio::FLAG_PULLUP);
    this->interrupt_pin_->setup();
  }

  // 触摸原始坐标范围：上报芯片原生竖屏坐标（320x480），与显示层原生方向一致；
  // 横装旋转交给 LVGL rotation（LVGL 会同时旋转渲染与触摸输入）。
  // YAML 里的 calibration 与此一致；这里只作未写 calibration 时的兜底。
  if (this->x_raw_max_ == this->x_raw_min_) {
    this->x_raw_max_ = 320;
  }
  if (this->y_raw_max_ == this->y_raw_min_) {
    this->y_raw_max_ = 480;
  }

  // 探活：读状态寄存器，读得到说明触摸那一半活着
  uint8_t info = 0;
  if (this->read_register16(REG_TOUCH_INFO, &info, 1) == i2c::ERROR_OK) {
    ESP_LOGI(TAG, "Touch controller answered, status reg=0x%02X", info);
    this->status_clear_warning();
  } else {
    ESP_LOGE(TAG, "Touch controller not responding at 0x%02X", this->address_);
    this->status_set_warning();
  }

  // 读最大触点数：它决定每次必须读多少字节才能把 FIFO 排空。
  // 只读 7 字节而实际有 N 个点时，剩余数据留在缓冲里，
  // 会让状态位一直保持"有触摸"，表现为只能点一次、之后再也触发不了按下事件。
  uint8_t max_points = 0;
  if (this->read_register16(REG_MAX_POINTS, &max_points, 1) == i2c::ERROR_OK && max_points > 0 &&
      max_points <= MAX_POINTS_LIMIT) {
    this->max_points_ = max_points;
  } else {
    this->max_points_ = 1;
    ESP_LOGW(TAG, "Max touch points unreadable (got %u), assuming 1", max_points);
  }
  ESP_LOGI(TAG, "Max touch points: %u (drain %u bytes per poll)", this->max_points_,
           (unsigned) (this->max_points_ * POINT_SIZE));

  // 上电冷静期起点（含复位等待 100ms 之后），避免冷启动瞬态假触点触发 LVGL 点击
  this->boot_ms_ = millis();
  this->boot_settle_active_ = true;
}

void ST77922Touchscreen::update_touches() {
  // 【性能关键】一次 I2C 突发读把「状态字节 + 4 字节间隔 + N 个触点」全部取回，
  // 取代原来「先读状态、再读触点」的两次事务。两次事务之间会被 LVGL 渲染、
  // 共享 PSRAM 总线抢占，实际间隔远大于理论值，是点按迟滞/需要按两下的主因。
  // 突发长度 4 + 7N ≈ 39 字节，400kHz 下 <1.2ms，可稳定 40ms 轮询。
  const size_t points_len = (size_t) this->max_points_ * POINT_SIZE;
  const size_t burst = (size_t) (REG_POINT0 - REG_TOUCH_INFO) + points_len;
  static const size_t BURST_MAX = 4 + POINT_SIZE * MAX_POINTS_LIMIT;
  uint8_t buf[BURST_MAX];
  if (burst > BURST_MAX) {
    return;
  }

  // 上电冷静期：照常突发读排空 TDDI FIFO，但不向 LVGL 上报任何触点，
  // 同时清掉幽灵候选/确认态，避免刚恢复输入时残留旧坐标造成一次误点击。
  if (this->boot_settle_active_) {
    if (millis() - this->boot_ms_ < BOOT_SETTLE_MS) {
      if (this->read_register16(REG_TOUCH_INFO, buf, burst) == i2c::ERROR_OK) {
        this->phantom_pending_valid_ = false;
        this->touch_confirmed_ = false;
        this->confirm_frames_ = 0;
        this->release_frames_ = 0;
      }
      return;
    }
    this->boot_settle_active_ = false;
    ESP_LOGI(TAG, "Touch boot settle done (%u ms), input enabled", (unsigned) BOOT_SETTLE_MS);
  }

  if (this->read_register16(REG_TOUCH_INFO, buf, burst) != i2c::ERROR_OK) {
    this->read_fail_count_++;
    if (this->read_fail_count_ % 100 == 1) {
      ESP_LOGW(TAG, "I2C read failed (%u times)", this->read_fail_count_);
      this->status_set_warning();
    }
    // I2C 读失败：数据不可信，不计入释放判定（否则抢总线连续失败会让手指还按着
    // 却被强制抬起 → 下一帧重新按下 → 一次点击变两次）。若当前按压已确认，
    // 补报上一坐标保持 PRESS，交给基类维持触摸态。
    if (this->touch_confirmed_)
      this->add_raw_touch_position_(0, this->last_confirmed_x_, this->last_confirmed_y_, 0);
    return;
  }
  if (this->read_fail_count_ > 0) {
    this->read_fail_count_ = 0;
    this->status_clear_warning();
  }

  const uint8_t info = buf[0];
  if ((info & INFO_TOUCH_MASK) == 0) {
    // 明确无触点（读到状态位且 bit3=0）：走释放消抖，补报保持 PRESS 最多 RELEASE_FRAMES 帧
    if (this->hold_touch_if_confirmed_())
      return;
    // 连续 RELEASE_FRAMES 帧无点：判定真松手，清掉候选点与确认态
    this->phantom_pending_valid_ = false;
    this->touch_confirmed_ = false;
    this->confirm_frames_ = 0;
    this->release_frames_ = 0;
    return;  // 交给基类判定为"抬起"
  }

  // 触点数据紧跟状态字节之后（0x0014 - 0x0010 = 4 字节偏移）
  const uint8_t *pts = buf + (REG_POINT0 - REG_TOUCH_INFO);

  // 【核心不变式】一次物理按压期间，每一帧都必须调用一次 add_raw_touch_position_，
  // 绝不能有"空帧"——基类 touches_ 每帧重建，某帧完全不 add 就判 RELEASE 并清空
  // touches_，下一帧再 add 就成了新的 PRESSED → LVGL 触发第二次 CLICKED（double-click，
  // 播放/暂停等 toggle 键连按两次＝回到原状，表现为"按了没效果"）。
  // 因此下面任何"丢弃本次采样"的分支，在 touch_confirmed_ 时都必须补报最近坐标。

  // 取第一个有效点（单点模式）
  for (size_t i = 0; i + POINT_SIZE <= points_len; i += POINT_SIZE) {
    if ((pts[i] & POINT_VALID_MASK) == 0)
      continue;

    // 芯片原生坐标：tx ∈ [0,320) 竖屏横向、ty ∈ [0,480) 竖屏纵向
    int16_t tx = ((pts[i] & POINT_XY_MASK) << 8) | pts[i + 1];
    int16_t ty = ((pts[i + 2] & POINT_XY_MASK) << 8) | pts[i + 3];

    // 上电瞬间可能读到 0,0，忽略，避免误判成角点点击
    if (tx == 0 && ty == 0) {
      // 已确认按压中读到 0,0：补报最近坐标，不能漏帧
      if (this->touch_confirmed_)
        this->add_raw_touch_position_(0, this->last_confirmed_x_, this->last_confirmed_y_, 0);
      continue;
    }

    // 边界钳位：边缘按压时 TDDI 可能报出 320/480（越界 1px），
    // 不钳位会被 LVGL 判成屏幕外坐标、点击直接丢掉，表现为"边缘点不灵"。
    const int16_t xmax = this->x_raw_max_ > this->x_raw_min_ ? this->x_raw_max_ - 1 : 319;
    const int16_t ymax = this->y_raw_max_ > this->y_raw_min_ ? this->y_raw_max_ - 1 : 479;
    if (tx < 0) tx = 0;
    if (ty < 0) ty = 0;
    if (tx > xmax) tx = xmax;
    if (ty > ymax) ty = ymax;

    // ---- 连点拆分：松手消抖期内又收到新触点，说明是第二次快速按压 ----
    // 若直接续报会把两次物理按压合并成一次（LVGL 只看到一次 click），表现为"不灵"。
    // 本帧故意不上报 → 基类判定 RELEASE（第一次 click 完成），下一帧重新走两帧确认 → 新 PRESS。
    if (this->release_frames_ > 0) {
      this->release_frames_ = 0;
      this->touch_confirmed_ = false;
      this->phantom_pending_valid_ = false;
      this->confirm_frames_ = 0;
      return;
    }

    // ---- 幽灵触摸防护：EMI 毛刺几乎都是孤立单帧，两帧空间一致才放行 ----
    if (!this->touch_confirmed_) {
      // 第一帧：只记候选点（未确认态本来 touches_ 为空，不上报不会造成 double-click）
      if (!this->phantom_pending_valid_) {
        this->phantom_pending_valid_ = true;
        this->phantom_pending_x_ = tx;
        this->phantom_pending_y_ = ty;
        this->confirm_frames_ = 1;
        return;
      }
      // 后续帧：与候选点相差 >64px（原生系）视为随机毛刺，丢弃并重新记候选
      const int16_t dx = tx - this->phantom_pending_x_;
      const int16_t dy = ty - this->phantom_pending_y_;
      if (dx > 64 || dx < -64 || dy > 64 || dy < -64) {
        this->phantom_count_++;
        if (this->phantom_count_ % 20 == 1) {
          ESP_LOGW(TAG, "Phantom touch filtered x%u (candidate(%d,%d) vs (%d,%d))",
                   this->phantom_count_, this->phantom_pending_x_, this->phantom_pending_y_, tx, ty);
        }
        this->phantom_pending_x_ = tx;
        this->phantom_pending_y_ = ty;
        this->confirm_frames_ = 1;
        return;
      }
      // 连续 CONFIRM_FRAMES 帧坐标相近才确认，过滤持续瞬态假触点
      if (++this->confirm_frames_ < CONFIRM_FRAMES)
        return;
      this->confirm_frames_ = 0;

      // 同坐标连点风暴抑制：稳定假触点会按「按住→松开」节律反复点同一格
      const uint32_t now = millis();
      if (this->ghost_lock_until_ms_ != 0) {
        if (now < this->ghost_lock_until_ms_) {
          this->phantom_pending_valid_ = false;
          return;
        }
        this->ghost_lock_until_ms_ = 0;
        this->repeat_press_count_ = 0;
      }
      const int16_t sx = tx - this->last_press_x_;
      const int16_t sy = ty - this->last_press_y_;
      const bool same_spot = (sx >= -48 && sx <= 48 && sy >= -48 && sy <= 48);
      if (same_spot && now - this->last_press_ms_ < GHOST_WINDOW_MS) {
        this->repeat_press_count_++;
        if (this->repeat_press_count_ >= GHOST_LIMIT) {
          this->ghost_lock_until_ms_ = now + GHOST_LOCK_MS;
          this->repeat_press_count_ = 0;
          this->phantom_pending_valid_ = false;
          ESP_LOGW(TAG, "Ghost touch storm locked (%d,%d) for %u ms", tx, ty,
                   (unsigned) GHOST_LOCK_MS);
          return;
        }
      } else {
        this->repeat_press_count_ = 1;
      }
      this->last_press_ms_ = now;
      this->last_press_x_ = tx;
      this->last_press_y_ = ty;

      this->touch_confirmed_ = true;
      this->phantom_pending_valid_ = false;
    }

    // 有效上报：清零释放计数（本次按压仍在继续，绝不中途 RELEASE），记录最近坐标
    this->release_frames_ = 0;
    this->last_confirmed_x_ = tx;
    this->last_confirmed_y_ = ty;

    // 上报芯片原生坐标（竖屏 320x480），不做任何板级换轴——
    // 旋转由 LVGL rotation 统一处理（渲染与触摸输入同步旋转）。
    ESP_LOGV(TAG, "Touch native (%d, %d) pressure=%u", tx, ty, pts[i + 4]);
    this->add_raw_touch_position_(0, tx, ty, pts[i + 4]);
    return;
  }

  // 走到这里：info 说有触摸，但所有点都无效（VALID=0 或坐标 0,0）。
  // 这是 TDDI 偶发的抖动帧——必须补报，否则一次按压被切成两次 CLICKED。
  // 注意：不推进也不清零 release_frames_——若手指其实已松开，这只是
  // 松手后的残留报点，清零会把松手判定无限推迟（松手后触摸卡住）。
  if (this->touch_confirmed_) {
    this->add_raw_touch_position_(0, this->last_confirmed_x_, this->last_confirmed_y_, 0);
  }
  ESP_LOGV(TAG, "Info=0x%02X says touched, but no valid point in %u bytes", info, (unsigned) points_len);
}

void ST77922Touchscreen::dump_config() {
  ESP_LOGCONFIG(TAG, "ST77922 Touchscreen (TDDI, I2C 0x%02X):", this->address_);
  LOG_PIN("  Reset Pin: ", this->reset_pin_);
  LOG_PIN("  Interrupt Pin: ", this->interrupt_pin_);
  ESP_LOGCONFIG(TAG,
                "  Max Touch Points: %u\n"
                "  X Raw Range: [%d, %d]\n"
                "  Y Raw Range: [%d, %d]\n"
                "  Display: %dx%d",
                this->max_points_, this->x_raw_min_, this->x_raw_max_, this->y_raw_min_,
                this->y_raw_max_, this->display_width_, this->display_height_);
  LOG_UPDATE_INTERVAL(this);
}

}  // namespace esphome::st77922_hmp
