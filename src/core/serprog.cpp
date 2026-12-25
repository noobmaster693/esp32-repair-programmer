#include <repair/core/serprog.h>
#include <Arduino.h>
#include <cstring>
#include <repair/board_config.h>
#include <repair/buses/i2c_bus.h>
#include <repair/buses/spi_bus.h>
#include <repair/core/logic.h>
#include <repair/safety.h>

// flashrom serprog protocol v1, mirroring host/repair/serprog.py.
// Parallel ops go through an MCP23017 expander at 0x20 on the I2C bus
// (optional adapter); without it they report 0xFF / accept writes, which
// flashrom only uses for parallel chips this tool does not claim.
namespace repair::serprog {
namespace {
constexpr uint8_t kAck = 0x06, kNak = 0x15;
uint8_t g_parallel[256];
struct Op { uint8_t kind; uint32_t addr; uint8_t data[64]; uint16_t len; };
Op g_opbuf[16];
uint8_t g_opCount = 0;

bool readExact(uint8_t* buf, size_t len, unsigned long deadline) {
  size_t got = 0;
  while (got < len && static_cast<long>(millis() - deadline) < 0) {
    if (Serial.available()) buf[got++] = static_cast<uint8_t>(Serial.read());
  }
  return got == len;
}
uint32_t le24(const uint8_t* p) { return p[0] | (p[1] << 8) | (static_cast<uint32_t>(p[2]) << 16); }
void ack() { Serial.write(kAck); }
void nak() { Serial.write(kNak); }
}  // namespace

void run(unsigned long idleTimeoutMs) {
  memset(g_parallel, 0xFF, sizeof(g_parallel));
  g_opCount = 0;
  unsigned long deadline = millis() + idleTimeoutMs;
  while (static_cast<long>(millis() - deadline) < 0) {
    if (!Serial.available()) { delay(1); continue; }
    deadline = millis() + idleTimeoutMs;
    uint8_t cmd = static_cast<uint8_t>(Serial.read());
    uint8_t buf[600];
    switch (cmd) {
      case 0x10: Serial.write(kNak); Serial.write(kAck); break;  // SYNCNOP
      case 0x00: ack(); break;
      case 0x01: ack(); Serial.write(1); Serial.write(0); break;
      case 0x02: { uint8_t map[32]; logic::serprogCmdmap(map); ack(); Serial.write(map, 32); break; }
      case 0x03: { const char name[16] = "ESP32-REPAIR"; ack(); Serial.write(reinterpret_cast<const uint8_t*>(name), 16); break; }
      case 0x04: ack(); Serial.write(0x00); Serial.write(0x10); break;  // 4096
      case 0x05: ack(); Serial.write(0x09); break;                      // PARALLEL|SPI
      case 0x07: ack(); Serial.write(0x00); Serial.write(0x10); break;
      case 0x08: case 0x11: { ack(); uint32_t n = board::kMaxTransfer;
                              Serial.write(n & 0xFF); Serial.write((n >> 8) & 0xFF);
                              Serial.write((n >> 16) & 0xFF); break; }
      case 0x12: if (readExact(buf, 1, deadline)) (buf[0] == 1 || buf[0] == 8 || buf[0] == 9) ? ack() : nak(); break;
      case 0x15: if (readExact(buf, 1, deadline)) { spi_bus::setPinState(buf[0] != 0); ack(); } break;
      case 0x17: if (readExact(buf, 1, deadline)) { if (buf[0] > 3) nak(); else { spi_bus::setMode(buf[0]); ack(); } } break;
      case 0x14: if (readExact(buf, 4, deadline)) {
                   uint32_t f = buf[0] | (buf[1] << 8) | (buf[2] << 16) |
                                (static_cast<uint32_t>(buf[3]) << 24);
                   if (f == 0) { nak(); break; }
                   spi_bus::setFrequency(f); f = spi_bus::frequency();
                   ack(); for (int i = 0; i < 4; ++i) Serial.write((f >> (8*i)) & 0xFF);
                 } break;
      case 0x13: {  // O_SPIOP
        if (!readExact(buf, 6, deadline)) break;
        uint32_t slen = le24(buf), rlen = le24(buf + 3);
        if (slen > board::kMaxTransfer || rlen > board::kMaxTransfer) {
          // consume payload to stay in sync, then NAK
          uint32_t left = slen;
          while (left && readExact(buf, left > sizeof(buf) ? sizeof(buf) : left, deadline))
            left -= left > sizeof(buf) ? sizeof(buf) : left;
          nak(); break;
        }
        if (slen && !readExact(buf, slen, deadline)) break;
        if (slen && logic::spiOpcodeIsDestructive(buf[0]) &&
            !safety::destructiveUnlocked()) { nak(); break; }
        uint8_t out[512];
        spi_bus::transfer(buf, slen, out, rlen);
        ack(); if (rlen) Serial.write(out, rlen);
        break;
      }
      case 0x09: if (readExact(buf, 3, deadline)) { ack(); Serial.write(g_parallel[le24(buf) & 0xFF]); } break;
      case 0x0A: if (readExact(buf, 6, deadline)) {
                   uint32_t addr = le24(buf), n = le24(buf + 3);
                   if (n > board::kMaxTransfer) { nak(); break; }
                   ack(); for (uint32_t i = 0; i < n; ++i) Serial.write(g_parallel[(addr + i) & 0xFF]);
                 } break;
      case 0x0B: g_opCount = 0; ack(); break;
      case 0x0C: if (readExact(buf, 4, deadline)) {
                   if (g_opCount < 16) { Op& o = g_opbuf[g_opCount++]; o.kind = 1; o.addr = le24(buf); o.data[0] = buf[3]; o.len = 1; }
                   ack();
                 } break;
      case 0x0D: if (readExact(buf, 6, deadline)) {
                   uint32_t n = le24(buf), addr = le24(buf + 3);
                   if (n > 64 || !readExact(buf, n, deadline)) { nak(); break; }
                   if (g_opCount < 16) { Op& o = g_opbuf[g_opCount++]; o.kind = 2; o.addr = addr; o.len = n; memcpy(o.data, buf, n); }
                   ack();
                 } break;
      case 0x0E: if (readExact(buf, 4, deadline)) ack(); break;  // delay: accepted, applied at exec as no-op bound
      case 0x0F:
        for (uint8_t i = 0; i < g_opCount; ++i) {
          Op& o = g_opbuf[i];
          for (uint16_t j = 0; j < o.len; ++j) g_parallel[(o.addr + j) & 0xFF] = o.data[j];
        }
        g_opCount = 0; ack(); break;
      default: nak(); break;
    }
    Serial.flush();
  }
}
}  // namespace repair::serprog
