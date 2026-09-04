#include <repair/protocols/ite/ite_dbgr.h>

#include <repair/board_config.h>
#include <repair/buses/i2c_bus.h>
#include <repair/protocols/ite/ite_waveform.h>

namespace repair::ite_dbgr {
namespace {

constexpr uint8_t kRegChipId1 = 0x00;
constexpr uint8_t kRegChipId2 = 0x01;
constexpr uint8_t kRegChipVer = 0x02;

bool readReg(uint8_t reg, uint8_t& value, uint8_t& error) {
  return i2c_bus::readSplitRegister(kCommandAddress, kDataAddress, reg, value, error);
}

}  // namespace

ProbeResult probe() {
  ProbeResult result;

  if (!ite_waveform::sendActivationWaveform()) {
    result.failedStage = ProbeStage::kWaveform;
    return result;
  }

  if (!i2c_bus::begin(board::kIteSda, board::kIteScl, board::kIteI2cHz)) {
    result.failedStage = ProbeStage::kI2cBegin;
    return result;
  }

  if (!readReg(kRegChipId1, result.chipId1, result.wireError)) {
    result.failedStage = ProbeStage::kChipId1;
    i2c_bus::end(board::kIteSda, board::kIteScl);
    return result;
  }
  if (!readReg(kRegChipId2, result.chipId2, result.wireError)) {
    result.failedStage = ProbeStage::kChipId2;
    i2c_bus::end(board::kIteSda, board::kIteScl);
    return result;
  }
  if (!readReg(kRegChipVer, result.chipVer, result.wireError)) {
    result.failedStage = ProbeStage::kChipVer;
    i2c_bus::end(board::kIteSda, board::kIteScl);
    return result;
  }

  i2c_bus::end(board::kIteSda, board::kIteScl);
  result.success = true;
  return result;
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
