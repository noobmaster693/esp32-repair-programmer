#include <repair/core/command_protocol.h>
#include <Arduino.h>
#include <cstring>
#include <repair/board_config.h>
#include <repair/buses/i2c_bus.h>
#include <repair/buses/spi_bus.h>
#include <repair/buses/uart_bus.h>
#include <repair/core/capture.h>
#include <repair/core/gpio_manager.h>
#include <repair/core/logic.h>
#include <repair/core/serprog.h>
#include <repair/protocols/ite/ite_dbgr.h>
#include <repair/safety.h>

#ifndef REPAIR_FW_VERSION
#define REPAIR_FW_VERSION "dev"
#endif
#ifndef REPAIR_PROTOCOL_VERSION
#define REPAIR_PROTOCOL_VERSION 2
#endif

namespace repair::command_protocol {
namespace {
void finish() { Serial.println("END"); }
void err(const char* code, const char* detail) {
  Serial.printf("ERR %s %s\n", code, detail); finish();
}
bool requireUnlocked() {
  if (safety::destructiveUnlocked()) return true;
  err("LOCKED", "operation requires an active safety unlock");
  return false;
}
bool requireBusEnabled() {
  if (!requireUnlocked()) return false;
  if (!safety::outputEnable()) {
    err("OE_OFF", "enable adapter outputs only after selecting target voltage");
    return false;
  }
  return true;
}
void printHex(const uint8_t* data, size_t len) {
  Serial.print("DATA hex=");
  for (size_t i = 0; i < len; ++i) Serial.printf("%02x", data[i]);
  Serial.println();
}
// Split line into up to 6 whitespace tokens (in place).
int tokenize(char* line, char* tok[], int maxTok) {
  int n = 0;
  char* save = nullptr;
  for (char* t = strtok_r(line, " \t", &save); t && n < maxTok;
       t = strtok_r(nullptr, " \t", &save)) tok[n++] = t;
  return n;
}
bool parseU32(const char* text, uint32_t& out) {
  if (!text || !*text) return false;
  char* end = nullptr;
  unsigned long v = strtoul(text, &end, 0);
  if (*end != '\0') return false;
  out = static_cast<uint32_t>(v);
  return true;
}

void printHelp() {
  Serial.println("OK help");
  const char* lines[] = {
    "version", "status", "safe", "lock", "unlock <phrase>",
    "oe on|off", "power on|off", "voltage 1.8|3.3", "sense",
    "gpio read|hiz <pin>", "gpio drive <pin> <0|1>  (unlock)",
    "spi config <hz> <mode>", "spi xfer <hex|-> <readlen>",
    "i2c scan", "i2c read <addr> <len>", "i2c write <addr> <hex>  (unlock)",
    "i2c wr <addr> <hex> <readlen>  (unlock if write nonempty)",
    "mw xfer <bits> <readbits>", "mw ready <timeout_ms>",
    "uart begin <baud>", "uart rx <len> <timeout_ms>", "uart tx <hex>  (unlock)",
    "par read", "par write <byte>  (unlock, MCP23017 expander)",
    "capture run <ms> [trigger_pin] [edge]",
    "ite probe", "ite reg read <reg>", "ite reg write <reg> <val>  (unlock)",
    "serprog [idle_ms]",
  };
  for (const char* l : lines) Serial.printf("DATA help=%s\n", l);
  finish();
}
void printStatus() {
  Serial.println("OK status");
  Serial.printf("DATA fw=%s\n", REPAIR_FW_VERSION);
  Serial.printf("DATA protocol=%d\n", REPAIR_PROTOCOL_VERSION);
  Serial.printf("DATA unlocked=%d\n", safety::destructiveUnlocked() ? 1 : 0);
  Serial.printf("DATA output_enable=%d\n", safety::outputEnable() ? 1 : 0);
  Serial.printf("DATA target_power=%d\n", safety::targetPower() ? 1 : 0);
  Serial.printf("DATA target_voltage_select=%s\n", safety::voltageSelect18() ? "1.8" : "3.3");
  uint16_t senseRaw = 0;
  float sensedVoltage = gpio_manager::senseTargetVoltage(senseRaw);
  Serial.printf("DATA target_voltage_sense=%.3f\n", sensedVoltage);
  Serial.printf("DATA spi_hz=%u\n", spi_bus::frequency());
  Serial.printf("DATA uart_baud=%u\n", uart_bus::baud());
  Serial.printf("DATA cpu_mhz=%u\n", getCpuFrequencyMhz());
  Serial.printf("DATA ite_sda=%d ite_scl=%d spi_sck=%d spi_miso=%d spi_mosi=%d spi_cs=%d\n",
                (int)board::kIteSda, (int)board::kIteScl, (int)board::kSpiSck,
                (int)board::kSpiMiso, (int)board::kSpiMosi, (int)board::kSpiCs);
  finish();
}

void dispatch(char* line) {
  char* tok[6] = {nullptr};
  int n = tokenize(line, tok, 6);
  if (n == 0) return;
  String cmd = tok[0];

  if (cmd == "help") return printHelp();
  if (cmd == "version") {
    Serial.printf("OK version fw=%s protocol=%d\n", REPAIR_FW_VERSION,
                  REPAIR_PROTOCOL_VERSION);
    return finish();
  }
  if (cmd == "status") return printStatus();
  if (cmd == "safe") {
    spi_bus::end(); uart_bus::end();
    i2c_bus::end(board::kIteSda, board::kIteScl);
    safety::enterSafeState();
    Serial.println("OK safe"); return finish();
  }
  if (cmd == "lock") { safety::lock(); Serial.println("OK lock"); return finish(); }
  if (cmd == "unlock") {
    if (n < 2 || !safety::unlock(tok[1])) return err("BAD_UNLOCK", "phrase mismatch");
    Serial.printf("OK unlock expires_ms=%u\n", safety::kUnlockTimeoutMs);
    return finish();
  }
  if (cmd == "oe" && n >= 2) {
    bool on = String(tok[1]) == "on";
    if (on) {
      if (!requireUnlocked()) return;
      uint16_t raw = 0;
      float sensed = gpio_manager::senseTargetVoltage(raw);
      float expected = safety::voltageSelect18() ? 1.8f : 3.3f;
      float delta = sensed - expected;
      if (delta < 0) delta = -delta;
      if (sensed < 0.5f || delta > 0.35f)
        return err("VOLTAGE_MISMATCH", "target VCC sense must match voltage select before OE on");
    }
    safety::setOutputEnable(on);
    Serial.printf("OK oe state=%d\n", on ? 1 : 0); return finish();
  }
  if (cmd == "power" && n >= 2) {
    bool on = String(tok[1]) == "on";
    if (on) {
      if (!requireUnlocked()) return;
      if (safety::outputEnable())
        return err("POWER_BUSY", "turn OE off before enabling target power");
    }
    safety::setTargetPower(on);
    Serial.printf("OK power state=%d\n", on ? 1 : 0); return finish();
  }
  if (cmd == "voltage" && n >= 2) {
    if (!requireUnlocked()) return;
    if (safety::outputEnable() || safety::targetPower())
      return err("VOLTAGE_BUSY", "turn OE and target power off before changing voltage");
    String v = tok[1];
    if (v != "1.8" && v != "3.3") return err("BAD_VOLTAGE", "expected 1.8 or 3.3");
    safety::setVoltageSelect18(v == "1.8");
    Serial.printf("OK voltage volts=%s\n", v.c_str()); return finish();
  }
  if (cmd == "sense") {
    uint16_t raw; float v = gpio_manager::senseTargetVoltage(raw);
    Serial.printf("OK sense raw=%u volts=%.3f divider=%.3f\n", raw, v,
                  board::kSenseDividerRatio);
    return finish();
  }
  if (cmd == "gpio" && n >= 3) {
    uint32_t pin; if (!parseU32(tok[2], pin)) return err("BAD_PIN", tok[2]);
    String sub = tok[1];
    if (sub == "read") {
      int level; if (!gpio_manager::readLevel(pin, level))
        return err("PIN_NOT_MANAGED", tok[2]);
      Serial.printf("OK gpio_read pin=%u level=%d\n", pin, level); return finish();
    }
    if (sub == "hiz") {
      if (!gpio_manager::setHighZ(pin)) return err("PIN_NOT_MANAGED", tok[2]);
      Serial.printf("OK gpio_hiz pin=%u\n", pin); return finish();
    }
    if (sub == "drive" && n >= 4) {
      if (!requireBusEnabled()) return;
      uint32_t level; if (!parseU32(tok[3], level)) return err("BAD_LEVEL", tok[3]);
      if (!gpio_manager::driveLevel(pin, level)) return err("PIN_NOT_DRIVABLE", tok[2]);
      Serial.printf("OK gpio_drive pin=%u level=%u\n", pin, level); return finish();
    }
    return err("BAD_GPIO", "read|hiz|drive");
  }
  if (cmd == "spi" && n >= 2) {
    String sub = tok[1];
    if (sub == "config" && n >= 4) {
      if (!requireBusEnabled()) return;
      uint32_t hz, mode;
      if (!parseU32(tok[2], hz) || !parseU32(tok[3], mode) || mode > 3)
        return err("BAD_SPI_CONFIG", "hz mode(0-3)");
      spi_bus::begin(hz, mode);
      Serial.printf("OK spi_config hz=%u mode=%u\n", spi_bus::frequency(), mode);
      return finish();
    }
    if (sub == "xfer" && n >= 4) {
      if (!requireBusEnabled()) return;
      static uint8_t writeBuf[board::kMaxTransfer];
      static uint8_t readBuf[board::kMaxTransfer];
      int wlen = logic::decodeHex(tok[2], writeBuf, board::kMaxTransfer);
      uint32_t rlen;
      if (wlen < 0 || !parseU32(tok[3], rlen) || rlen > board::kMaxTransfer)
        return err("BAD_SPI_XFER", "hex readlen<=512");
      if (wlen > 0 && logic::spiOpcodeIsDestructive(writeBuf[0]) &&
          !requireUnlocked()) return;
      spi_bus::transfer(writeBuf, wlen, readBuf, rlen);
      Serial.println("OK spi_xfer");
      printHex(readBuf, rlen);
      return finish();
    }
    return err("BAD_SPI", "config|xfer");
  }
  if (cmd == "i2c" && n >= 2) {
    if (!requireBusEnabled()) return;
    String sub = tok[1];
    if (!i2c_bus::begin(board::kIteSda, board::kIteScl, 100000))
      return err("I2C_BEGIN_FAILED", "Wire.begin returned false");
    uint8_t wireError = 0;
    if (sub == "scan") {
      uint8_t found[32]; uint8_t count = i2c_bus::scan(found, 32);
      Serial.printf("OK i2c_scan count=%u\n", count);
      printHex(found, count);
    } else if (sub == "read" && n >= 4) {
      uint32_t addr, len;
      if (!parseU32(tok[2], addr) || !parseU32(tok[3], len) ||
          addr > 0x7F || len > board::kMaxTransfer) {
        i2c_bus::end(board::kIteSda, board::kIteScl);
        return err("BAD_I2C_READ", "addr len<=512");
      }
      static uint8_t buf[board::kMaxTransfer];
      if (!i2c_bus::read(addr, buf, len, wireError)) {
        i2c_bus::end(board::kIteSda, board::kIteScl);
        return err("I2C_NACK", String(wireError).c_str());
      }
      Serial.println("OK i2c_read"); printHex(buf, len);
    } else if ((sub == "write" && n >= 4) || (sub == "wr" && n >= 5)) {
      uint32_t addr, rlen = 0;
      static uint8_t writeBuf[board::kMaxTransfer];
      static uint8_t readBuf[board::kMaxTransfer];
      int wlen = logic::decodeHex(tok[3], writeBuf, board::kMaxTransfer);
      if (!parseU32(tok[2], addr) || addr > 0x7F || wlen < 0 || wlen > 128 ||
          (sub == "wr" && (!parseU32(tok[4], rlen) || rlen > board::kMaxTransfer))) {
        i2c_bus::end(board::kIteSda, board::kIteScl);
        return err("BAD_I2C_WRITE", "addr hex [readlen]");
      }
      if (wlen > 0 && !safety::destructiveUnlocked()) {
        i2c_bus::end(board::kIteSda, board::kIteScl);
        return err("LOCKED", "i2c write requires unlock");
      }
      bool ok = (sub == "wr")
          ? i2c_bus::writeRead(addr, writeBuf, wlen, readBuf, rlen, wireError)
          : i2c_bus::write(addr, writeBuf, wlen, wireError);
      if (!ok) {
        i2c_bus::end(board::kIteSda, board::kIteScl);
        return err("I2C_NACK", String(wireError).c_str());
      }
      Serial.println("OK i2c_write");
      if (sub == "wr") printHex(readBuf, rlen);
    } else {
      i2c_bus::end(board::kIteSda, board::kIteScl);
      return err("BAD_I2C", "scan|read|write|wr");
    }
    i2c_bus::end(board::kIteSda, board::kIteScl);
    return finish();
  }
  if (cmd == "mw" && n >= 3 && String(tok[1]) == "ready") {
    if (!requireBusEnabled()) return;
    uint32_t timeout = 20;
    if (n >= 3 && (!parseU32(tok[2], timeout) || timeout == 0 || timeout > 100))
      return err("BAD_MW_TIMEOUT", "timeout_ms 1..100");
    if (!spi_bus::microwireWaitReady(timeout))
      return err("MW_BUSY_TIMEOUT", "Microwire device did not become ready");
    Serial.println("OK mw_ready"); return finish();
  }
  if (cmd == "mw" && n >= 4 && String(tok[1]) == "xfer") {
    if (!requireBusEnabled()) return;
    uint32_t readBits;
    if (!parseU32(tok[3], readBits) || readBits > 32)
      return err("BAD_MW", "bits readbits<=32");
    // WRITE/ERASE/EWEN opcodes (01/11, or 00 with sub-op != EWDS) need unlock.
    const char* bits = tok[2];
    bool destructive = strlen(bits) >= 3 &&
        !(bits[1] == '1' && bits[2] == '0') &&          // not READ
        !(bits[1] == '0' && bits[2] == '0' && strlen(bits) >= 5 &&
          bits[3] == '0' && bits[4] == '0');            // not EWDS
    if (destructive && !requireUnlocked()) return;
    uint32_t value;
    if (!spi_bus::microwireTransfer(bits, readBits, value))
      return err("BAD_MW_BITS", bits);
    Serial.printf("OK mw_xfer value=0x%X\n", value);
    return finish();
  }
  if (cmd == "uart" && n >= 2) {
    String sub = tok[1];
    if (sub == "begin" && n >= 3) {
      if (!requireBusEnabled()) return;
      uint32_t baud; if (!parseU32(tok[2], baud) || baud == 0)
        return err("BAD_BAUD", tok[2]);
      uart_bus::begin(baud);
      Serial.printf("OK uart_begin baud=%u\n", baud); return finish();
    }
    if (sub == "rx" && n >= 4) {
      if (!requireBusEnabled()) return;
      uint32_t len, timeout;
      if (!parseU32(tok[2], len) || !parseU32(tok[3], timeout) ||
          len > board::kMaxTransfer) return err("BAD_UART_RX", "len<=512 timeout_ms");
      static uint8_t buf[board::kMaxTransfer];
      size_t got = uart_bus::readBytes(buf, len, timeout);
      Serial.printf("OK uart_rx count=%u\n", (unsigned)got);
      printHex(buf, got);
      return finish();
    }
    if (sub == "tx" && n >= 3) {
      if (!requireBusEnabled()) return;
      static uint8_t buf[board::kMaxTransfer];
      int len = logic::decodeHex(tok[2], buf, board::kMaxTransfer);
      if (len < 0) return err("BAD_HEX", tok[2]);
      size_t sent = uart_bus::writeBytes(buf, len);
      Serial.printf("OK uart_tx count=%u\n", (unsigned)sent); return finish();
    }
    return err("BAD_UART", "begin|rx|tx");
  }
  if (cmd == "par" && n >= 2) {
    if (!requireBusEnabled()) return;
    // Optional parallel adapter: MCP23017 at 0x20, port A = data bus.
    if (!i2c_bus::begin(board::kIteSda, board::kIteScl, 400000))
      return err("I2C_BEGIN_FAILED", "expander bus");
    uint8_t wireError = 0;
    String sub = tok[1];
    if (sub == "read") {
      if (!requireBusEnabled()) { i2c_bus::end(board::kIteSda, board::kIteScl); return; }
      uint8_t reg = 0x12, value = 0;   // GPIOA
      bool ok = i2c_bus::writeRead(0x20, &reg, 1, &value, 1, wireError);
      i2c_bus::end(board::kIteSda, board::kIteScl);
      if (!ok) return err("PAR_NO_EXPANDER", "MCP23017 at 0x20 not responding");
      Serial.printf("OK par_read value=0x%02X\n", value); return finish();
    }
    if (sub == "write" && n >= 3) {
      if (!requireBusEnabled()) {
        i2c_bus::end(board::kIteSda, board::kIteScl);
        return;
      }
      uint32_t value; if (!parseU32(tok[2], value) || value > 0xFF) {
        i2c_bus::end(board::kIteSda, board::kIteScl);
        return err("BAD_PAR_VALUE", tok[2]);
      }
      uint8_t iodir[2] = {0x00, 0x00};              // IODIRA = outputs
      uint8_t gpio[2] = {0x12, (uint8_t)value};     // GPIOA
      bool ok = i2c_bus::write(0x20, iodir, 2, wireError) &&
                i2c_bus::write(0x20, gpio, 2, wireError);
      i2c_bus::end(board::kIteSda, board::kIteScl);
      if (!ok) return err("PAR_NO_EXPANDER", "MCP23017 at 0x20 not responding");
      Serial.printf("OK par_write value=0x%02X\n", (unsigned)value); return finish();
    }
    i2c_bus::end(board::kIteSda, board::kIteScl);
    return err("BAD_PAR", "read|write");
  }
  if (cmd == "capture" && n >= 3 && String(tok[1]) == "run") {
    uint32_t ms; if (!parseU32(tok[2], ms) || ms > 60000)
      return err("BAD_CAPTURE", "ms<=60000");
    int triggerPin = -1, edge = 1;
    uint32_t v;
    if (n >= 4 && parseU32(tok[3], v)) triggerPin = v;
    if (n >= 5 && parseU32(tok[4], v)) edge = v;
    Serial.println("OK capture");
    capture::run(ms, triggerPin, edge);
    return finish();
  }
  if (cmd == "ite" && n >= 2) {
    String sub = tok[1];
    if (sub == "probe") {
      if (!requireBusEnabled()) return;
      Serial.println("INFO ite_probe activation_waveform=starting");
      auto result = ite_dbgr::probe();
      if (!result.success) {
        Serial.printf("ERR ITE_NO_RESPONSE stage=%s wire_error=%u\n",
                      ite_dbgr::stageName(result.failedStage), result.wireError);
        return finish();
      }
      Serial.println("OK ite_probe");
      Serial.printf("DATA chipid=0x%02X%02X\n", result.chipId1, result.chipId2);
      Serial.printf("DATA chipver=0x%02X\n", result.chipVer);
      Serial.printf("DATA chip_revision=%u\n", result.chipVer & 0x07U);
      Serial.printf("DATA eflash_capacity=%u\n", ite_dbgr::kEflashCapacity);
      return finish();
    }
    if (sub == "reg" && n >= 4) {
      if (!requireBusEnabled()) return;
      uint32_t reg; if (!parseU32(tok[3], reg) || reg > 0xFF)
        return err("BAD_REG", tok[3]);
      uint8_t value = 0, wireError = 0;
      if (String(tok[2]) == "read") {
        if (!requireBusEnabled()) return;
        if (!ite_dbgr::readRegister(reg, value, wireError))
          return err("ITE_NO_RESPONSE", String(wireError).c_str());
        Serial.printf("OK ite_reg_read reg=0x%02X value=0x%02X\n",
                      (unsigned)reg, value);
        return finish();
      }
      if (String(tok[2]) == "write" && n >= 5) {
        // Raw DBGR writes are not safe to expose as a generic register API:
        // the IT8227E register side effects and eFlash sequence are not yet
        // qualified. Keep physical writes blocked until a register allowlist
        // and board-level sequence are validated.
        return err("ITE_WRITE_NOT_QUALIFIED",
                   "raw DBGR register writes are blocked pending a validated IT8227E register map and physical sequence");
      }
    }
    if (sub == "read" || sub == "erase" || sub == "program") {
      // Honest refusal, not a fake success: sequence not yet qualified.
      return err("ITE_NOT_QUALIFIED",
                 "eFlash sequence unvalidated for IT8227E-256 (blocker B-ITE-1)");
    }
    return err("BAD_ITE", "probe|reg read|reg write");
  }
  if (cmd == "serprog") {
    if (!requireBusEnabled()) return;
    uint32_t idle = 30000;
    if (n >= 2) parseU32(tok[1], idle);
    Serial.println("INFO serprog entering binary mode");
    Serial.flush();
    serprog::run(idle);
    safety::lock();
    Serial.println("OK serprog_exit");
    return finish();
  }
  err("UNKNOWN_COMMAND", "use help");
}
}  // namespace

void begin() {
  Serial.println();
  Serial.println("ESP32 Repair Programmer");
  Serial.printf("Firmware %s / protocol %d\n", REPAIR_FW_VERSION,
                REPAIR_PROTOCOL_VERSION);
  Serial.println("SAFE STARTUP: target pins Hi-Z, output enable OFF, destructive LOCKED");
  Serial.println("Type 'help' for commands");
}
void poll() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line.length() == 0) return;
  static char buf[1200];
  line.toCharArray(buf, sizeof(buf));
  dispatch(buf);
}
}  // namespace repair::command_protocol
