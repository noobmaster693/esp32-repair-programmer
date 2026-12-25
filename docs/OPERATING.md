# Operating instructions

## Safety rules (non-negotiable)
1. Measure target bus voltage before connecting. Select 1.8 V or 3.3 V to match.
2. Never connect ESP32 3V3/5V/VIN to a motherboard. In-circuit targets use
   their own power; loose chips use the current-limited adapter supply. Firmware
   does not automatically enable target power; confirm target VCC is present
   before enabling OE or running a host workflow.
3. Firmware boots locked, OE off, pins Hi-Z. Destructive commands need
   `unlock I-UNDERSTAND-DESTRUCTIVE` (expires after 120 s) **and** the host
   workflow's confirm token. `safe` returns everything to the boot state.
4. Keep a verified original (repeated reads matching) before erase. After
   any interruption, inspect actual chip contents before continuing.

## Build / flash / verify
```text
pio run                 # build firmware
pio run -t upload       # flash ESP32
pio device monitor -b 115200
python tools/verify.py  # offline verification (host+native+simulations)
python tools/verify.py --firmware --qemu   # + build/QEMU when available
```

## Host CLI (offline, no hardware)
```text
python host/prog.py profiles
python host/prog.py simulate spi-nor|i2c-eeprom|spi-eeprom|microwire|ite|serprog
python host/prog.py diff original.bin new.bin
python host/prog.py edid edid.bin
python host/prog.py us70 --lspci "..." --nvme-list "..." --slot "known-good M.2" --target-node /dev/nvme0n1 --confirm-target --resistance-ohm 1234
python host/prog.py plan esp|stm32|swd|avr|flashrom|spi-nand|emmc|ufs --image fw.bin
```

## Host CLI (serial)
```text
python host/prog.py ports
python host/prog.py --port COM5 status
python host/prog.py --port COM5 --voltage 3.3 ite-probe
# Raw target-bus commands require a prior unlock + voltage select + OE enable.
```
Exit status is nonzero on firmware `ERR`, timeout, or short response.

## Firmware commands
`help` lists them. Summary: `version status safe lock unlock oe power sense`,
`gpio read|hiz|drive`, `voltage 1.8|3.3`, `spi config|xfer`, `i2c scan|read|write|wr`,
`mw xfer`, `uart begin|rx|tx`, `par read|write`, `capture run`,
`ite probe`, `serprog`. Raw `ite reg` access is blocked pending qualification.
`ite read|erase|program` deliberately return `ERR ITE_NOT_QUALIFIED` until
the eFlash sequence is validated (docs/PROGRESS.md B-ITE-1).

## flashrom via serprog
Before a physical session, identify the exact target and measure its voltage.
Unlock, select the matching voltage (`voltage 1.8` or `voltage 3.3`), then
enable OE. The host checks the measured target VCC against the selected
voltage (±0.35 V) before enabling OE; the sense divider must be calibrated.
Host bus workflows do not turn target power on by default. For a loose chip,
construct `SerialBackend(..., power_target=True)` or use the CLI's
`--power-target` option where supported, and only after checking adapter
current limit and wiring. Cleanup/lock always turns that supply back off.
The firmware returns to locked/OE-off/power-off/1.8V on lock or 120-second expiry. The serprog session renews its unlock while active and
locks/de-energizes when it exits.

Unlock first, select the measured voltage, and enable OE; then enter serprog
mode and point flashrom at the same serial port:
```text
flashrom -p serprog:dev=COM5:115200 -r backup.bin
```

## Lenovo NM-D562 sequence (when hardware is ready)
1. UB3: 1.8 V adapter + clip, identify, triple-read backup, verify hashes.
2. UE1: measure battery-connector SMBus idle voltage and continuity to UE1
   before driving anything; then `ite probe` for chip ID/revision.
3. Only after a validated eFlash sequence exists: triple-read 262,144 bytes,
   preserve original, then erase/blank/program/verify per host workflow.

## US70 sequence
Record unpowered 3.3 V resistance first. Then rails, then reset/clock, then
boot evidence — in that order, into one report (`host/prog.py us70`).
Do not format/sanitize/update firmware as a diagnostic step.


## Medium-severity protocol hardening
- Serial command responses are assembled from complete newline-terminated
  frames. A timeout poisons that serial session because protocol v2 has no
  request IDs; reconnect before sending another command so a late reply cannot
  be mistaken for the next command's response.
- serprog advertises only the direct SPI command set it implements. It does
  not advertise operation-buffer commands (including O_DELAY), Q_OPBUF, or
  write/read-N buffer commands; those are not partially emulated. Q_SERBUF
  reports the ESP32 Arduino RX buffer size (256 bytes). O_SPIOP transfer lengths
  are capped at 512 bytes; oversized write payloads are consumed before NAK so
  the next command stays aligned. If a frame cannot be fully received before
  timeout, the binary session exits rather than parsing leftover payload as
  a new command.
- ITE raw DBGR register access remains blocked until its register map and
  physical access sequence are qualified. The ID probe is diagnostic only.
- RPMB is excluded from generic eMMC image operations; even backup/read needs
  authenticated, device-specific protocol handling.
- CI actions and the ESP32 PlatformIO platform/core versions are pinned;
  requested-but-unavailable checks fail in strict verification mode. US70
  fixture files are loaded and their expected classifications are asserted.
