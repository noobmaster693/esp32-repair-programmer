#include <repair/protocols/ite/ite_waveform.h>

#include <Arduino.h>
#include "driver/gpio.h"
#include "soc/gpio_reg.h"
#include "soc/soc.h"
#include "xtensa/core-macros.h"

#include <repair/board_config.h>

namespace repair::ite_waveform {
namespace {

constexpr uint32_t kSdaMask = 1UL << static_cast<uint32_t>(board::kIteSda);
constexpr uint32_t kSclMask = 1UL << static_cast<uint32_t>(board::kIteScl);
constexpr uint32_t kBusMask = kSdaMask | kSclMask;

// Eight 1.25 us states form one 10 us sequence.
// bit 0 = SCL, bit 1 = SDA.
// This produces 100 kHz SCL and 200 kHz SDA with the required phase relation.
constexpr uint8_t kPattern[8] = {0x00, 0x00, 0x02, 0x03,
                                 0x01, 0x01, 0x03, 0x02};

uint32_t currentState = 0;

inline uint32_t IRAM_ATTR cycleCount() {
  return XTHAL_GET_CCOUNT();
}

inline void IRAM_ATTR applyState(uint8_t state) {
  uint32_t target = 0;
  if (state & 0x01) target |= kSclMask;
  if (state & 0x02) target |= kSdaMask;

  const uint32_t changed = currentState ^ target;
  const uint32_t setMask = changed & target;       // release OD line
  const uint32_t clearMask = changed & currentState;  // pull OD line low

  if (clearMask) REG_WRITE(GPIO_OUT_W1TC_REG, clearMask);
  if (setMask) REG_WRITE(GPIO_OUT_W1TS_REG, setMask);
  currentState = target;
}

void configureOpenDrainOutputs() {
  gpio_config_t cfg = {};
  cfg.pin_bit_mask = kBusMask;
  cfg.mode = GPIO_MODE_OUTPUT_OD;
  cfg.pull_up_en = GPIO_PULLUP_DISABLE;
  cfg.pull_down_en = GPIO_PULLDOWN_DISABLE;
  cfg.intr_type = GPIO_INTR_DISABLE;
  gpio_config(&cfg);

  REG_WRITE(GPIO_OUT_W1TC_REG, kBusMask);
  currentState = 0;
}

void releasePins() {
  gpio_set_direction(board::kIteSda, GPIO_MODE_INPUT);
  gpio_set_direction(board::kIteScl, GPIO_MODE_INPUT);
  gpio_pullup_dis(board::kIteSda);
  gpio_pullup_dis(board::kIteScl);
  gpio_pulldown_dis(board::kIteSda);
  gpio_pulldown_dis(board::kIteScl);
}

}  // namespace

bool sendActivationWaveform() {
  const uint32_t cpuMHz = getCpuFrequencyMhz();
  if (cpuMHz == 0) {
    return false;
  }

  // 1.25 us = 5/4 microsecond.
  const uint32_t tickCycles = (cpuMHz * 5U) / 4U;
  constexpr uint32_t kTotalTicks = 40000;  // 50 ms / 1.25 us

  configureOpenDrainOutputs();

  // Chromium EC's ITE DFU implementation uses 5 ms pre-low, 50 ms special
  // waveform, then 10 ms post-low for PLL/debug logic to stabilize.
  delay(5);

  uint32_t next = cycleCount();
  noInterrupts();
  for (uint32_t i = 0; i < kTotalTicks; ++i) {
    applyState(kPattern[i & 7U]);
    next += tickCycles;
    while (static_cast<int32_t>(cycleCount() - next) < 0) {
      // Deliberately empty: deterministic short timing window.
    }
  }
  applyState(0x00);
  interrupts();

  delay(10);
  releasePins();
  return true;
}

}  // namespace repair::ite_waveform
