#include <Arduino.h>

#include <repair/board_config.h>
#include <repair/core/command_protocol.h>
#include <repair/core/gpio_manager.h>

void setup() {
  // First application-level action: float every target-facing pin.
  repair::gpio_manager::initializeSafeState();

  Serial.begin(repair::board::kConsoleBaud);
  Serial.setTimeout(100);
  delay(500);

  repair::command_protocol::begin();
}

void loop() {
  repair::command_protocol::poll();
  delay(1);
}
