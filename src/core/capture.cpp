#include <repair/core/capture.h>
#include <repair/board_config.h>
#include <repair/buses/uart_bus.h>

namespace repair::capture {
void run(uint32_t durationMs, int triggerPin, int triggerEdge) {
  // Pre-trigger ring: keep last levels; report trigger time so the host can
  // window the timeline (host/repair/capture.py).
  int levels[4];
  for (int i = 0; i < 4; ++i) {
    gpio_set_direction(board::kCapturePins[i], GPIO_MODE_INPUT);
    levels[i] = gpio_get_level(board::kCapturePins[i]);
    Serial.printf("DATA event t_us=0 kind=gpio channel=GPIO%d value=%d\n",
                  static_cast<int>(board::kCapturePins[i]), levels[i]);
  }
  uint32_t start = millis();
  uint32_t polls = 0;
  bool triggered = triggerPin < 0;
  while (millis() - start < durationMs) {
    ++polls;
    for (int i = 0; i < 4; ++i) {
      int level = gpio_get_level(board::kCapturePins[i]);
      if (level != levels[i]) {
        uint32_t t = (millis() - start) * 1000;
        Serial.printf("DATA event t_us=%u kind=gpio channel=GPIO%d value=%d\n",
                      t, static_cast<int>(board::kCapturePins[i]), level);
        if (!triggered && static_cast<int>(board::kCapturePins[i]) == triggerPin &&
            ((triggerEdge == 1 && levels[i] == 0 && level == 1) ||
             (triggerEdge == 0 && levels[i] == 1 && level == 0))) {
          triggered = true;
          Serial.printf("DATA trigger t_us=%u pin=%d\n", t, triggerPin);
        }
        levels[i] = level;
      }
    }
    uint8_t byte;
    if (uart_bus::baud() && Serial2.available()) {
      byte = static_cast<uint8_t>(Serial2.read());
      Serial.printf("DATA event t_us=%u kind=uart channel=uart_rx value=%u\n",
                    (millis() - start) * 1000, byte);
    }
  }
  Serial.printf("DATA capture_polls=%u\n", polls);
  Serial.printf("DATA capture_poll_hz_approx=%u\n",
                durationMs ? polls * 1000 / durationMs : 0);
  Serial.printf("DATA triggered=%d\n", triggered ? 1 : 0);
}
}  // namespace repair::capture
