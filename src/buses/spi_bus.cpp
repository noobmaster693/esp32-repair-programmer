#include <repair/buses/spi_bus.h>
#include <SPI.h>
#include <repair/board_config.h>
#include <repair/core/logic.h>

namespace repair::spi_bus {
namespace {
uint32_t g_hz = board::kDefaultSpiHz;
uint8_t g_mode = 0;
bool g_begun = false;
uint8_t spiModeConst(uint8_t mode) {
  switch (mode & 3) {
    case 0: return SPI_MODE0; case 1: return SPI_MODE1;
    case 2: return SPI_MODE2; default: return SPI_MODE3;
  }
}
void floatSpiPins() {
  for (gpio_num_t p : {board::kSpiSck, board::kSpiMiso, board::kSpiMosi, board::kSpiCs}) {
    gpio_set_direction(p, GPIO_MODE_INPUT);
    gpio_pullup_dis(p); gpio_pulldown_dis(p);
  }
}
}  // namespace

void begin(uint32_t hz, uint8_t mode) {
  g_hz = logic::clampSpiHz(hz) ? logic::clampSpiHz(hz) : board::kDefaultSpiHz;
  g_mode = mode & 3;
  SPI.begin(board::kSpiSck, board::kSpiMiso, board::kSpiMosi, board::kSpiCs);
  pinMode(board::kSpiCs, OUTPUT);
  digitalWrite(board::kSpiCs, HIGH);
  g_begun = true;
}
void end() {
  if (g_begun) SPI.end();
  g_begun = false;
  floatSpiPins();
}
void setFrequency(uint32_t hz) { uint32_t c = logic::clampSpiHz(hz); if (c) g_hz = c; }
uint32_t frequency() { return g_hz; }
void setMode(uint8_t mode) { g_mode = mode & 3; }
void setPinState(bool enabled) {
  if (enabled) begin(g_hz, g_mode); else end();
}
bool transfer(const uint8_t* write, size_t wlen, uint8_t* read, size_t rlen) {
  if (!g_begun) begin(g_hz, g_mode);
  SPI.beginTransaction(SPISettings(g_hz, MSBFIRST, spiModeConst(g_mode)));
  digitalWrite(board::kSpiCs, LOW);
  for (size_t i = 0; i < wlen; ++i) SPI.transfer(write[i]);
  for (size_t i = 0; i < rlen; ++i) read[i] = SPI.transfer(0xFF);
  digitalWrite(board::kSpiCs, HIGH);
  SPI.endTransaction();
  return true;
}
bool microwireTransfer(const char* bits, uint8_t readBits, uint32_t& value) {
  // Microwire shares the SPI pins but not the SPI peripheral. Stop hardware
  // SPI before bit-banging so the two engines cannot contend.
  if (g_begun) { SPI.end(); g_begun = false; }
  value = 0;
  pinMode(board::kSpiCs, OUTPUT); pinMode(board::kSpiSck, OUTPUT);
  pinMode(board::kSpiMosi, OUTPUT); pinMode(board::kSpiMiso, INPUT);
  digitalWrite(board::kSpiSck, LOW);
  digitalWrite(board::kSpiCs, HIGH);
  delayMicroseconds(2);
  for (const char* p = bits; *p; ++p) {
    if (*p != '0' && *p != '1') {
      digitalWrite(board::kSpiCs, LOW); floatSpiPins(); return false;
    }
    digitalWrite(board::kSpiMosi, *p == '1' ? HIGH : LOW);
    delayMicroseconds(1);
    digitalWrite(board::kSpiSck, HIGH); delayMicroseconds(1);
    digitalWrite(board::kSpiSck, LOW); delayMicroseconds(1);
  }
  for (uint8_t i = 0; i < readBits; ++i) {
    digitalWrite(board::kSpiSck, HIGH); delayMicroseconds(1);
    value = (value << 1) | (digitalRead(board::kSpiMiso) ? 1u : 0u);
    digitalWrite(board::kSpiSck, LOW); delayMicroseconds(1);
  }
  digitalWrite(board::kSpiCs, LOW);
  floatSpiPins();
  return true;
}
bool microwireWaitReady(uint32_t timeoutMs) {
  if (g_begun) { SPI.end(); g_begun = false; }
  pinMode(board::kSpiCs, OUTPUT);
  pinMode(board::kSpiMiso, INPUT);
  digitalWrite(board::kSpiCs, HIGH);  // CS high enables DO busy/ready indication
  const uint32_t deadline = millis() + timeoutMs;
  uint32_t polls = 0;
  while (static_cast<int32_t>(millis() - deadline) < 0) {
    if (digitalRead(board::kSpiMiso) == HIGH) {
      digitalWrite(board::kSpiCs, LOW);
      floatSpiPins();
      return true;
    }
    if ((++polls % 100) == 0) yield();
    delayMicroseconds(50);
  }
  digitalWrite(board::kSpiCs, LOW);
  floatSpiPins();
  return false;
}
}  // namespace repair::spi_bus
