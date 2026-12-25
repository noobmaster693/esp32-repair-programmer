#include <repair/safety.h>
#include <Arduino.h>
#include <cstring>
#include <repair/board_config.h>
#include <repair/core/gpio_manager.h>
#include <repair/buses/spi_bus.h>
#include <repair/buses/i2c_bus.h>
#include <repair/buses/uart_bus.h>

namespace repair::safety {
namespace {
bool g_unlocked = false;
uint32_t g_unlockDeadline = 0;
bool g_oe = false;
bool g_power = false;
bool g_voltage18 = true;
void driveControl(gpio_num_t pin, bool on) {
  gpio_set_direction(pin, GPIO_MODE_OUTPUT);
  gpio_set_level(pin, on ? 1 : 0);
}
}  // namespace

bool unlock(const char* phrase) {
  // If a previous session expired while the host was idle, de-energize before
  // granting a new one. Never let a late re-unlock preserve stale OE/power.
  destructiveUnlocked();
  if (!phrase || std::strcmp(phrase, kUnlockPhrase) != 0) return false;
  g_unlocked = true;
  g_unlockDeadline = millis() + kUnlockTimeoutMs;
  return true;
}
void lock() {
  g_unlocked = false;
  // Stop peripherals before returning target pins to Hi-Z. A later host
  // re-unlock will reinitialize the bus rather than reusing stale state.
  spi_bus::end();
  uart_bus::end();
  i2c_bus::end(board::kIteSda, board::kIteScl);
  g_oe = false; driveControl(board::kOutputEnable, false);
  g_power = false; driveControl(board::kTargetPower, false);
  g_voltage18 = true;
  driveControl(board::kVoltageSelect, false);  // safe default: 1.8 V
  gpio_manager::initializeSafeState();
}
bool destructiveUnlocked() {
  if (g_unlocked && static_cast<int32_t>(millis() - g_unlockDeadline) >= 0)
    lock();
  return g_unlocked;
}
bool refreshUnlock() {
  if (!destructiveUnlocked()) return false;
  g_unlockDeadline = millis() + kUnlockTimeoutMs;
  return true;
}
void pollExpiry() { destructiveUnlocked(); }
void setVoltageSelect18(bool is18V) {
  g_voltage18 = is18V;
  driveControl(board::kVoltageSelect, is18V ? 0 : 1);
}
bool voltageSelect18() { return g_voltage18; }
void setOutputEnable(bool on) { g_oe = on; driveControl(board::kOutputEnable, on); }
bool outputEnable() { return g_oe; }
void setTargetPower(bool on) { g_power = on; driveControl(board::kTargetPower, on); }
bool targetPower() { return g_power; }
void enterSafeState() {
  lock();
  setOutputEnable(false);
  setTargetPower(false);
  gpio_manager::initializeSafeState();
  g_voltage18 = true;
  driveControl(board::kVoltageSelect, false);
}
}  // namespace repair::safety
