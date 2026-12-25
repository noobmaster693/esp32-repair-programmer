// Native (host-compiled) tests for pure firmware logic. Run by tools/verify.py.
#include <cassert>
#include <cstdio>
#include <cstring>
#include "repair/core/logic.h"

using namespace repair::logic;
int main() {
  assert(rangeOk(262144, 0, 262144));
  assert(!rangeOk(262144, 262144, 1));
  assert(!rangeOk(100, 90, 11));
  uint8_t buf[8];
  assert(decodeHex("ef4018", buf, sizeof(buf)) == 3);
  assert(buf[0] == 0xEF && buf[1] == 0x40 && buf[2] == 0x18);
  assert(decodeHex("-", buf, sizeof(buf)) == 0);
  assert(decodeHex("abc", buf, sizeof(buf)) == -1);      // odd length
  assert(decodeHex("zz", buf, sizeof(buf)) == -1);
  assert(decodeHex("00112233445566778899", buf, sizeof(buf)) == -1);  // overflow
  assert(spiOpcodeIsDestructive(0x02) && spiOpcodeIsDestructive(0xC7));
  assert(!spiOpcodeIsDestructive(0x03) && !spiOpcodeIsDestructive(0x9F));
  // Unknown and extended destructive SPI commands fail closed.
  assert(spiOpcodeIsDestructive(0x12));  // 4-byte page program
  assert(spiOpcodeIsDestructive(0x21));  // alternate sector erase
  assert(spiOpcodeIsDestructive(0x42));  // security-register program
  assert(spiOpcodeIsDestructive(0x50));  // EWSR
  assert(spiOpcodeIsDestructive(0xAD));  // SST AAI
  assert(spiOpcodeIsDestructive(0xAB));  // release from deep power-down is not a read
  uint8_t map[32]; serprogCmdmap(map);
  assert(map[0] & 0x01);                 // NOP
  assert(map[0x10/8] & (1 << (0x10%8))); // SYNCNOP
  assert(map[0x13/8] & (1 << (0x13%8))); // O_SPIOP
  assert(!(map[0x07/8] & (1 << (0x07%8)))); // Q_OPBUF not implemented
  assert(!(map[0x08/8] & (1 << (0x08%8)))); // Q_WRNMAXLEN not implemented
  assert(!(map[0x0E/8] & (1 << (0x0E%8)))); // O_DELAY requires op-buffer support
  assert(!(map[0x11/8] & (1 << (0x11%8)))); // Q_RDNMAXLEN not implemented
  // Parallel operations must not be advertised until backed by real I/O.
  for (int cmd = 0x09; cmd <= 0x0F; ++cmd)
    assert(!(map[cmd/8] & (1 << (cmd%8))));
  assert(!(map[0x06/8] & (1 << (0x06%8))));  // Q_CHIPSIZE not claimed
  // ITE waveform: 8 states x 1.25us = 10us; SCL period 10us (100kHz),
  // SDA period 5us (200kHz). Count transitions in one pattern repeat.
  int sclEdges = 0, sdaEdges = 0;
  for (int i = 0; i < 8; ++i) {
    uint8_t a = kItePattern[i], b = kItePattern[(i+1)&7];
    if ((a&1) != (b&1)) ++sclEdges;
    if ((a&2) != (b&2)) ++sdaEdges;
  }
  assert(sclEdges == 2 && sdaEdges == 4);
  assert(kIteTicks * 125 == 5000000);    // 40000 x 1.25us = 50ms (x100 scale)
  assert(clampSpiHz(0) == 0);
  assert(clampSpiHz(1) == 10000);
  assert(clampSpiHz(100000000) == 20000000);
  std::printf("native logic tests: PASS\n");
  return 0;
}
