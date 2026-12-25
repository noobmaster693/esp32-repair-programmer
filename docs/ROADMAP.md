# Roadmap

Build order from PROJECT_GOAL.md, with current state. Detail: PROGRESS.md.

1. **SPI NOR + I2C EEPROM (CH341B-style core)** — simulated/verified offline;
   physical qualification on GD25LR128DSIG + EEPROMs outstanding.
2. **Lenovo EC identification → verified reflash** — probe implemented,
   workflow simulated; board connection + eFlash sequence blocked (B-ITE-1/2).
3. **US70 diagnostic workflow** — report/collector/fixtures done; physical
   measurements and repair outstanding (B-US70-1). UART/capture/generic bus
   access implemented.
4. **Broader coverage** — EC family profiles, MCU vendor-tool plans, SPI NAND
   layout, eMMC/UFS integration plans recorded; each needs individual
   hardware validation before any support claim.

## Next physical checkpoints (in order)
- [ ] Dry-run firmware on the ESP32, no target; compare with QEMU boot
- [ ] Fabricate/qualify protected adapter (OE default-off, 1.8/3.3V, sense, current limit)
- [ ] Qualify SPI NOR on a loose chip, then UB3 via 1.8V clip (triple-read)
- [ ] Measure NM-D562 SMBus idle voltage/continuity; obtain first UE1 chip ID
- [ ] US70: unpowered 3.3V resistance, then rails
- [ ] Validate ITE eFlash sequence on a sacrificial EC before touching UE1
