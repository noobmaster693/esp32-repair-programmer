#pragma once
#include <cstdint>

namespace repair::safety {
// Destructive operations are compiled in (protocol v2) but locked at every
// boot. Unlocking requires the explicit phrase, expires, and is revoked by
// `lock`, `safe`, or reset. The hardware output enable defaults OFF
// independently of this state (docs/HARDWARE.md).
constexpr const char* kUnlockPhrase = "I-UNDERSTAND-DESTRUCTIVE";
constexpr uint32_t kUnlockTimeoutMs = 120000;

bool unlock(const char* phrase);
void lock();
bool destructiveUnlocked();   // also enforces expiry and de-energizes on expiry
void pollExpiry();              // called continuously from loop()
bool refreshUnlock();          // session keepalive; fails if already locked
void setVoltageSelect18(bool is18V);
bool voltageSelect18();
void setOutputEnable(bool on);
bool outputEnable();
void setTargetPower(bool on);
bool targetPower();
void enterSafeState();        // lock + OE off + power off + pins Hi-Z
}  // namespace repair::safety
