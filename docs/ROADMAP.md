# Roadmap

## Phase 0 - project foundation

- [x] PlatformIO project for classic ESP32-WROOM-32 DevKit
- [x] target GPIO Hi-Z startup policy
- [x] line-oriented USB serial command protocol
- [x] PC-side Python CLI skeleton
- [x] destructive commands compile-time disabled

## Phase 1 - read-only ITE probe

- [x] 5 ms pre-low / 50 ms activation waveform / 10 ms settle
- [x] 100 kHz SCL + 200 kHz SDA activation pattern
- [x] DBGR command/data transactions
- [x] CHIPID1 / CHIPID2 / CHIPVER probe command
- [ ] compile on the user's exact PlatformIO installation
- [ ] dry-run firmware on the ESP32 with no target connected
- [ ] measure Lenovo SMBus SDA/SCL idle voltage
- [ ] connect through series resistors and obtain first real EC response

## Phase 2 - verified EC read path

- [ ] identify internal eFlash / geometry
- [ ] implement 256-byte page reads
- [ ] stream complete 256 KiB dump to PC
- [ ] dump three times
- [ ] SHA-256 and byte-compare all dumps

## Phase 3 - destructive EC operations

Only after Phase 2 produces repeatable known-good dumps:

- [ ] explicit destructive-unlock mechanism
- [ ] erase
- [ ] blank verification
- [ ] program exact 256 KiB image
- [ ] full readback verification

## Later modules

- [ ] SPI NOR / flashrom-oriented functionality
- [ ] I2C EEPROM
- [ ] UART capture and auto-baud
- [ ] passive bus sniffers
- [ ] protected target voltage sensing
- [ ] selectable level shifting / hardware OE interface PCB
- [ ] eMMC ISP experiments
