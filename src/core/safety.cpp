#include <repair/safety.h>
#include <Arduino.h>
#include <cstring>
#include <repair/board_config.h>
#include <repair/core/gpio_manager.h>

namespace repair::safety {
namespace {
bool g_unlocked = false;
uint32_t g_unlockDeadline = 0;
bool g_oe = false;
bool g_power = false;
void driveControl(gpio_num_t pin, bool on) {
  gpio_set_direction(pin, GPIO_MODE_OUTPUT);
  gpio_set_level(pin, on ? 1 : 0);
}
}  // namespace

bool unlock(const char* phrase) {
  if (!phrase || std::strcmp(phrase, kUnlockPhrase) != 0) return false;
  g_unlocked = true;
  g_unlockDeadline = millis() + kUnlockTimeoutMs;
  return true;
}
void lock() { g_unlocked = false; }
bool destructiveUnlocked() {
  if (g_unlocked && static_cast<int32_t>(millis() - g_unlockDeadline) > 0) {
    g_unlocked = false;
  }
  return g_unlocked;
}
void setOutputEnable(bool on) { g_oe = on; driveControl(board::kOutputEnable, on); }
bool outputEnable() { return g_oe; }
void setTargetPower(bool on) { g_power = on; driveControl(board::kTargetPower, on); }
bool targetPower() { return g_power; }
void enterSafeState() {
  lock();
  setOutputEnable(false);
  setTargetPower(false);
  gpio_manager::initializeSafeState();
}
}  // namespace repair::safety
