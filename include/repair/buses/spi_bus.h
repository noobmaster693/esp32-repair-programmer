#pragma once
#include <Arduino.h>

namespace repair::spi_bus {
void begin(uint32_t hz, uint8_t mode);
void end();                       // pins back to Hi-Z
void setFrequency(uint32_t hz);
uint32_t frequency();
void setMode(uint8_t mode);
void setPinState(bool enabled);   // serprog S_PIN_STATE
// One CS-framed transfer: write wlen bytes, then read rlen bytes.
bool transfer(const uint8_t* write, size_t wlen, uint8_t* read, size_t rlen);
// Microwire (93-series) bit transfer on the SPI pins; bits is '0'/'1' text.
bool microwireTransfer(const char* bits, uint8_t readBits, uint32_t& value);
bool microwireWaitReady(uint32_t timeoutMs);
}  // namespace repair::spi_bus
