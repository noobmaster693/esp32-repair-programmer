#pragma once
#include <Arduino.h>

namespace repair::uart_bus {
void begin(uint32_t baud);
void end();
uint32_t baud();
size_t writeBytes(const uint8_t* data, size_t len);
// Read up to len bytes waiting at most timeoutMs; returns count (may be 0).
size_t readBytes(uint8_t* data, size_t len, uint32_t timeoutMs);
}  // namespace repair::uart_bus
