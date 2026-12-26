#include <Arduino.h>
#include <repair/board_config.h>
#include <repair/core/command_protocol.h>
#include <repair/core/gpio_manager.h>
#include <repair/safety.h>

void setup() {
  // First application-level action: float target pins, OE/power off, locked.
  repair::gpio_manager::initializeSafeState();
  // Match serprog Q_SERBUF to the actual UART RX ring buffer.
  Serial.setRxBufferSize(256);
  Serial.begin(repair::board::kConsoleBaud);
  Serial.setTimeout(100);
  delay(500);
  repair::command_protocol::begin();
}
void loop() {
  // De-energize on unlock expiry even when no command arrives.
  repair::safety::pollExpiry();
  repair::command_protocol::poll();
  delay(1);
}
