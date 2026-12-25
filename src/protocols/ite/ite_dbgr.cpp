#include <repair/protocols/ite/ite_dbgr.h>
#include <repair/board_config.h>
#include <repair/buses/i2c_bus.h>
#include <repair/protocols/ite/ite_waveform.h>

namespace repair::ite_dbgr {
namespace {
constexpr uint8_t kRegChipId1 = 0x00;
constexpr uint8_t kRegChipId2 = 0x01;
constexpr uint8_t kRegChipVer = 0x02;
bool activateAndBegin() {
  return ite_waveform::sendActivationWaveform() &&
         i2c_bus::begin(board::kIteSda, board::kIteScl, board::kIteI2cHz);
}
void finishBus() { i2c_bus::end(board::kIteSda, board::kIteScl); }
}  // namespace

ProbeResult probe() {
  ProbeResult result;
  if (!ite_waveform::sendActivationWaveform()) {
    result.failedStage = ProbeStage::kWaveform; return result;
  }
  if (!i2c_bus::begin(board::kIteSda, board::kIteScl, board::kIteI2cHz)) {
    result.failedStage = ProbeStage::kI2cBegin; return result;
  }
  auto step = [&](uint8_t reg, uint8_t& out, ProbeStage stage) {
    if (i2c_bus::readSplitRegister(kCommandAddress, kDataAddress, reg, out,
                                   result.wireError)) return true;
    result.failedStage = stage; finishBus(); return false;
  };
  if (!step(kRegChipId1, result.chipId1, ProbeStage::kChipId1)) return result;
  if (!step(kRegChipId2, result.chipId2, ProbeStage::kChipId2)) return result;
  if (!step(kRegChipVer, result.chipVer, ProbeStage::kChipVer)) return result;
  finishBus();
  result.success = true;
  return result;
}
bool readRegister(uint8_t reg, uint8_t& value, uint8_t& wireError) {
  if (!activateAndBegin()) { wireError = 0xFD; return false; }
  bool ok = i2c_bus::readSplitRegister(kCommandAddress, kDataAddress, reg,
                                       value, wireError);
  finishBus();
  return ok;
}
bool writeRegister(uint8_t reg, uint8_t value, uint8_t& wireError) {
  if (!activateAndBegin()) { wireError = 0xFD; return false; }
  bool ok = i2c_bus::writeSplitRegister(kCommandAddress, kDataAddress, reg,
                                        value, wireError);
  finishBus();
  return ok;
}
const char* stageName(ProbeStage stage) {
  switch (stage) {
    case ProbeStage::kNone: return "none";
    case ProbeStage::kWaveform: return "waveform";
    case ProbeStage::kI2cBegin: return "i2c_begin";
    case ProbeStage::kChipId1: return "chipid1";
    case ProbeStage::kChipId2: return "chipid2";
    case ProbeStage::kChipVer: return "chipver";
  }
  return "unknown";
}
}  // namespace repair::ite_dbgr
