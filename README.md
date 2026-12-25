# ESP32 Repair Programmer

Universal bench programmer / recovery tool around a classic ESP32-WROOM-32
DevKit. One PC application handles target identification, backups,
programming, readback verification and diagnostics; the ESP32 handles
supported low-speed interfaces directly, and established vendor tools /
dedicated adapters extend the same workflow to other targets.

Scope and acceptance milestones: `PROJECT_GOAL.md`.
Requirement-by-requirement status and exact blockers: `docs/PROGRESS.md`.
Compatibility evidence: `docs/COMPATIBILITY.md` — read the basis column;
`simulated` never means a real chip was programmed.

## Current status (protocol v2, fw 0.2.0)
- **Simulated & tested:** SPI NOR identify/backup/erase/program/verify/restore
  (full + ranges), 24-series I2C EEPROM (+EDID), 25-series SPI EEPROM,
  93-series Microwire, serprog/flashrom SPI, ITE triple-read + program
  workflow, US70 diagnostic classification/report, capture timeline/baud/UART
  decode, vendor-tool plans (ESP/STM32/SWD/AVR/flashrom, SPI NAND, eMMC, UFS).
- **Implemented in firmware:** Hi-Z safe startup, destructive lock with
  expiring unlock, OE/target-power control, voltage sense, generic
  SPI/I2C-SMBus/UART/GPIO, Microwire bit-bang, MCP23017 parallel adapter
  (separate unqualified path), timestamped capture, ITE probe + gated raw
  DBGR register access, and SPI-only serprog. Serprog parallel opcodes are
  intentionally not advertised until real adapter I/O is implemented.
- **Blocked on physical evidence:** NM-D562 UE1 connection/voltage, validated
  IT8227E-256 eFlash sequence, US70 measurements/repair, adapter PCB
  qualification, real-chip qualification. See `docs/PROGRESS.md` blockers.

## Verify (offline)
```text
python tools/verify.py
python tools/verify.py --firmware --qemu   # when pio / Espressif QEMU present
```

## Build / flash
```text
pio run
pio run -t upload
pio device monitor -b 115200
```

## Use
See `docs/OPERATING.md`. In short: measure target voltage first, select
1.8 V/3.3 V, keep a verified original before erase, and never connect
ESP32 power rails to a motherboard.

```text
python host/prog.py simulate spi-nor
python host/prog.py --port COM5 status
python host/prog.py --port COM5 ite-probe
```

## License
License choice is intentionally left open; select one before formal release.
