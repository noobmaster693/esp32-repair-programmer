#include <repair/core/command_protocol.h>

#include <Arduino.h>

#include <repair/board_config.h>
#include <repair/core/gpio_manager.h>
#include <repair/protocols/ite/ite_dbgr.h>
#include <repair/safety.h>

#ifndef REPAIR_FW_VERSION
#define REPAIR_FW_VERSION "dev"
#endif

#ifndef REPAIR_PROTOCOL_VERSION
#define REPAIR_PROTOCOL_VERSION 1
#endif

namespace repair::command_protocol {
namespace {

void finish() {
  Serial.println("END");
}

void printHelp() {
  Serial.println("OK help");
  Serial.println("DATA help=version");
  Serial.println("DATA help=status");
  Serial.println("DATA help=gpio read <pin>");
  Serial.println("DATA help=gpio hiz <pin>");
  Serial.println("DATA help=ite probe");
  finish();
}

void printVersion() {
  Serial.printf("OK version fw=%s protocol=%d\n", REPAIR_FW_VERSION,
                REPAIR_PROTOCOL_VERSION);
  finish();
}

void printStatus() {
  Serial.println("OK status");
  Serial.printf("DATA destructive=%d\n",
                safety::kDestructiveCommandsEnabled ? 1 : 0);
  Serial.printf("DATA ite_sda=%d\n", static_cast<int>(board::kIteSda));
  Serial.printf("DATA ite_scl=%d\n", static_cast<int>(board::kIteScl));
  Serial.printf("DATA uart_rx=%d\n", static_cast<int>(board::kUartRx));
  Serial.printf("DATA cpu_mhz=%u\n", getCpuFrequencyMhz());
  finish();
}

bool parsePin(const String& text, int& pin) {
  if (text.length() == 0) return false;
  char* end = nullptr;
  const long parsed = strtol(text.c_str(), &end, 10);
  if (end == text.c_str() || *end != '\0' || parsed < 0 || parsed > 39) {
    return false;
  }
  pin = static_cast<int>(parsed);
  return true;
}

void handleGpioRead(const String& arg) {
  int pin = -1;
  if (!parsePin(arg, pin)) {
    Serial.println("ERR BAD_PIN invalid_pin");
    finish();
    return;
  }
  int level = 0;
  if (!gpio_manager::readLevel(pin, level)) {
    Serial.println("ERR PIN_NOT_MANAGED pin_not_in_target_whitelist");
    finish();
    return;
  }
  Serial.printf("OK gpio_read pin=%d level=%d\n", pin, level);
  finish();
}

void handleGpioHighZ(const String& arg) {
  int pin = -1;
  if (!parsePin(arg, pin)) {
    Serial.println("ERR BAD_PIN invalid_pin");
    finish();
    return;
  }
  if (!gpio_manager::setHighZ(pin)) {
    Serial.println("ERR PIN_NOT_MANAGED pin_not_in_target_whitelist");
    finish();
    return;
  }
  Serial.printf("OK gpio_hiz pin=%d\n", pin);
  finish();
}

void handleIteProbe() {
  Serial.println("INFO ite_probe read_only=1");
  Serial.println("INFO ite_probe activation_waveform=starting");

  const ite_dbgr::ProbeResult result = ite_dbgr::probe();
  if (!result.success) {
    Serial.printf("ERR ITE_NO_RESPONSE stage=%s wire_error=%u\n",
                  ite_dbgr::stageName(result.failedStage), result.wireError);
    finish();
    return;
  }

  const uint16_t combinedId =
      (static_cast<uint16_t>(result.chipId1) << 8) | result.chipId2;

  Serial.println("OK ite_probe");
  Serial.printf("DATA chipid1=0x%02X\n", result.chipId1);
  Serial.printf("DATA chipid2=0x%02X\n", result.chipId2);
  Serial.printf("DATA chipid=0x%04X\n", combinedId);
  Serial.printf("DATA chipver=0x%02X\n", result.chipVer);
  Serial.printf("DATA chip_revision=%u\n", result.chipVer & 0x07U);
  finish();
}

void dispatch(String line) {
  line.trim();
  if (line.length() == 0) return;

  if (line == "help") {
    printHelp();
  } else if (line == "version") {
    printVersion();
  } else if (line == "status") {
    printStatus();
  } else if (line == "ite probe") {
    handleIteProbe();
  } else if (line.startsWith("gpio read ")) {
    handleGpioRead(line.substring(10));
  } else if (line.startsWith("gpio hiz ")) {
    handleGpioHighZ(line.substring(9));
  } else {
    Serial.println("ERR UNKNOWN_COMMAND use_help");
    finish();
  }
}

}  // namespace

void begin() {
  Serial.println();
  Serial.println("ESP32 Repair Programmer");
  Serial.printf("Firmware %s / protocol %d\n", REPAIR_FW_VERSION,
                REPAIR_PROTOCOL_VERSION);
  Serial.println("SAFE STARTUP: target pins are Hi-Z");
  Serial.println("PHASE 1: destructive commands are not compiled in");
  Serial.println("Type 'help' for commands");
}

void poll() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  dispatch(line);
}

}  // namespace repair::command_protocol
