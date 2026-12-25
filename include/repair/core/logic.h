#pragma once
// Pure logic shared by firmware and native (host-compiled) tests.
// No Arduino dependencies: keep it that way.
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace repair::logic {

inline bool rangeOk(uint32_t capacity, uint32_t offset, uint32_t length) {
  return offset <= capacity && length <= capacity - offset;
}

inline int hexValue(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

// Decode hex (or "-" for empty) into out; returns byte count or -1.
inline int decodeHex(const char* text, uint8_t* out, size_t maxOut) {
  if (!text) return -1;
  if (std::strcmp(text, "-") == 0) return 0;
  size_t len = std::strlen(text);
  if (len % 2 != 0 || len / 2 > maxOut) return -1;
  for (size_t i = 0; i < len / 2; ++i) {
    int hi = hexValue(text[2*i]), lo = hexValue(text[2*i+1]);
    if (hi < 0 || lo < 0) return -1;
    out[i] = static_cast<uint8_t>((hi << 4) | lo);
  }
  return static_cast<int>(len / 2);
}

// Fail-closed SPI policy: only explicitly known read/status/identity
// instructions may pass while locked. Every unknown opcode (including
// 4-byte program/erase, status writes, security registers, AAI and EWSR)
// is treated as destructive.
inline bool spiOpcodeIsSafeReadOnly(uint8_t op) {
  switch (op) {
    case 0x03: case 0x0B: case 0x05: case 0x35:
    case 0x9F: case 0x90: case 0x5A: case 0xAB:
      return true;
    default:
      return false;
  }
}
inline bool spiOpcodeIsDestructive(uint8_t op) {
  return !spiOpcodeIsSafeReadOnly(op);
}

// serprog command map (flashrom protocol v1): bit cmd in byte cmd/8.
inline void serprogCmdmap(uint8_t out[32]) {
  std::memset(out, 0, 32);
  // SPI-only implementation. Do not advertise parallel port commands
  // until they are connected to real adapter hardware and qualified.
  const uint8_t cmds[] = {0x00,0x01,0x02,0x03,0x04,0x05,0x07,0x08,
                          0x10,0x11,0x12,0x13,0x14,0x15,0x17};
  for (uint8_t c : cmds) out[c / 8] |= static_cast<uint8_t>(1u << (c % 8));
}

// ITE activation pattern: eight 1.25us states, bit0=SCL, bit1=SDA.
// 100 kHz SCL, 200 kHz SDA. Checked by native tests.
constexpr uint8_t kItePattern[8] = {0x00,0x00,0x02,0x03,0x01,0x01,0x03,0x02};
constexpr uint32_t kIteTicks = 40000;        // 50 ms / 1.25 us
constexpr uint32_t kItePreLowMs = 5;
constexpr uint32_t kItePostLowMs = 10;

inline uint32_t clampSpiHz(uint32_t requested) {
  if (requested == 0) return 0;
  if (requested < 10000) return 10000;
  if (requested > 20000000) return 20000000;
  return requested;
}
}  // namespace repair::logic
