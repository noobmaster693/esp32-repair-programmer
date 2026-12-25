#pragma once
#include <Arduino.h>

namespace repair::ite_dbgr {
constexpr uint8_t kCommandAddress = 0x5A;
constexpr uint8_t kDataAddress = 0x35;
constexpr uint32_t kEflashCapacity = 262144;   // IT8227E-256

enum class ProbeStage : uint8_t { kNone=0, kWaveform, kI2cBegin, kChipId1, kChipId2, kChipVer };
struct ProbeResult {
  bool success = false;
  uint8_t chipId1 = 0, chipId2 = 0, chipVer = 0, wireError = 0;
  ProbeStage failedStage = ProbeStage::kNone;
};
ProbeResult probe();
const char* stageName(ProbeStage stage);
// Raw DBGR register access after activation. Register *writes* are gated by
// the safety unlock in the command layer. The eFlash erase/program register
// sequence for IT8227E-256 is NOT established from public sources, so no
// erase/program command is offered until it is qualified on hardware
// (blocker B-ITE-1, docs/PROGRESS.md).
bool readRegister(uint8_t reg, uint8_t& value, uint8_t& wireError);
bool writeRegister(uint8_t reg, uint8_t value, uint8_t& wireError);
}  // namespace repair::ite_dbgr
