#pragma once

#include <Arduino.h>

namespace repair::ite_dbgr {

constexpr uint8_t kCommandAddress = 0x5A;
constexpr uint8_t kDataAddress = 0x35;

enum class ProbeStage : uint8_t {
  kNone = 0,
  kWaveform,
  kI2cBegin,
  kChipId1,
  kChipId2,
  kChipVer,
};

struct ProbeResult {
  bool success = false;
  uint8_t chipId1 = 0;
  uint8_t chipId2 = 0;
  uint8_t chipVer = 0;
  uint8_t wireError = 0;
  ProbeStage failedStage = ProbeStage::kNone;
};

ProbeResult probe();
const char* stageName(ProbeStage stage);

}  // namespace repair::ite_dbgr
