# Verification

One command, offline by default:
```text
python tools/verify.py
```
Runs: host unit tests (18), six simulation cycles (SPI NOR, I2C EEPROM,
SPI EEPROM, Microwire, ITE, serprog), profile catalogue, US70 fixture,
native C++ logic tests. Writes `verification-report.json`. Skipped checks
are reported as skipped with reasons, never as passes.

Optional, when tools are present:
```text
python tools/verify.py --firmware   # PlatformIO build (pio run -e esp32dev)
python tools/verify.py --qemu       # Espressif QEMU boot + `status` check
```
QEMU needs the Espressif fork (`qemu-system-xtensa -machine esp32`) and a
built `firmware.elf`. Wokwi/VS Code are optional and not required; local
tests run without Wokwi credentials.

## What each layer proves — and does not
| Layer | Proves | Does not prove |
|---|---|---|
| Device-model tests | workflow logic, framing, guards, failure handling | electrical compatibility, real chip acceptance |
| Native C++ tests | pure logic: ranges, hex, destructive-opcode table, serprog map, ITE waveform timing | GPIO timing on silicon |
| PlatformIO build | firmware compiles/links for ESP32 | runtime behaviour |
| Espressif QEMU | compiled firmware boots, serial commands answer | peripheral/electrical behaviour vs real board |
| Physical qualification | real chip/board operation | — (none recorded yet) |

Failure cases covered: wrong-size image, missing verified original, bad
confirm token, simulated disconnect, short reads, readback mismatch,
I2C busy-NACK retry, ERR+END framing, missing END, oversize serprog op
without stream desync, US70 missing/collapsing rails and reset-held.
