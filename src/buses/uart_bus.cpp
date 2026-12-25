#include <repair/buses/uart_bus.h>
#include <repair/board_config.h>

namespace repair::uart_bus {
namespace { uint32_t g_baud = 0; }
void begin(uint32_t baud) {
  g_baud = baud;
  Serial2.begin(baud, SERIAL_8N1, board::kUartRx, board::kUartTx);
}
void end() {
  Serial2.end(); g_baud = 0;
  gpio_set_direction(board::kUartRx, GPIO_MODE_INPUT);
  gpio_set_direction(board::kUartTx, GPIO_MODE_INPUT);
}
uint32_t baud() { return g_baud; }
size_t writeBytes(const uint8_t* data, size_t len) {
  if (!g_baud) begin(115200);
  return Serial2.write(data, len);
}
size_t readBytes(uint8_t* data, size_t len, uint32_t timeoutMs) {
  if (!g_baud) begin(115200);
  size_t got = 0;
  uint32_t deadline = millis() + timeoutMs;
  while (got < len && static_cast<int32_t>(millis() - deadline) < 0) {
    if (Serial2.available()) data[got++] = static_cast<uint8_t>(Serial2.read());
    else delay(1);
  }
  return got;
}
}  // namespace repair::uart_bus
