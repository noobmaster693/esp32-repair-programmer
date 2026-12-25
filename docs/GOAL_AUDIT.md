# Final review against PROJECT_GOAL.md

Audited 2026-12-25 by rereading `PROJECT_GOAL.md` section by section against
the implementation. This is deliberately stricter than PROGRESS.md: gaps
found on re-read are listed even where a related feature exists.

## Verdict by section
| Goal section | Verdict |
|---|---|
| CH341B-style SPI NOR / EEPROM / generic buses / serprog | Implemented + model-verified, with gaps G1–G4 below |
| Vertyanov-style Lenovo EC | Workflow simulated; board connection + eFlash sequence blocked (B-ITE-1/2) |
| Broader EC coverage | Profiles only; no additional EC drivers (G5) |
| US70 diagnosis/repair | Diagnostic software simulated; measurements/repair blocked (B-US70-1), gaps G6 |
| Additional targets (MCU/NAND/eMMC/UFS/board recovery) | Integration plans only (G7) |
| Diagnostic/hardware targets | Capture/UART/sequence simulated; adapter is a design, not hardware (G8) |
| Common workflow | Implemented and tested |
| Verification without manual ESP32 testing | Offline command works; QEMU/firmware build not completed in the Muse VM (G9) |
| Deliverables | PC tools, profiles, instructions, tests, compatibility record delivered; flashable firmware binary and adapter designs-as-CAD not delivered (G8/G9) |

## Gaps found on re-read
- **G1** SPI NOR: SFDP is signature-check only (no parameter-table parsing);
  no quad mode, no 4-byte addressing for >16 MiB parts, SST AAI not implemented.
- **G2** EEPROM edit/diff is library + CLI diff; no interactive hex editor.
  The GUI (`host/gui.py`) is minimal and untested headless; destructive
  workflows are CLI/library only.
- **G3** Parallel I/O remains unqualified. The separate `par read/write`
  firmware path uses the MCP23017 expander, but serprog parallel operations
  are now deliberately not advertised or accepted until equivalent real
  adapter I/O and qualification are implemented.
- **G4** Generic bus access exists in firmware, but the host CLI exposes it
  only via `raw`; no typed host wrappers for generic SPI/I2C/UART sessions.
- **G5** ENE/Nuvoton/MEC and extra ITE parts are profile entries with no
  protocol drivers and no validation, in-circuit or socketed.
- **G6** US70: no inline current-sensing implementation; Linux collector is
  library-level (CLI takes pasted command output); AER/link detail parsing
  is shallow; no E16 UART identification.
- **G7** MCU/SPI-NAND/eMMC/UFS/board-recovery are tested command/layout
  plans. Nothing executes a vendor tool, detects a recovery mode, or talks
  to NAND/eMMC hardware.
- **G8** Protected adapter is a textual design + BOM-level description.
  No schematic, PCB layout, or fabricated/qualified hardware.
- **G9** The Muse VM did not produce a firmware binary because its
  PlatformIO toolchain download timed out. GitHub Actions subsequently
  completed the `esp32dev` PlatformIO build and uploaded firmware BIN/ELF
  artifacts (CI evidence); QEMU boot was not run, Wokwi was not tried, and
  PlatformIO `native` remains untested (host g++ native tests were used).
- **G10** Passive I2C/SPI sniffing is not implemented; capture is polling
  GPIO + UART with reported poll rate. Baud detection is host-side only.
  Analog capture is a single `sense` reading, not a sampled timeline.
- **G11** ITE register-write encoding is an experimental mirror of the read
  path; eFlash streaming read is model-side only.
- **G12** Project license remains undecided (pre-existing).

## What the verification does establish
`python tools/verify.py`: 11 checks pass, 0 fail, 2 skipped (firmware/QEMU
not in that run); 18 host unit tests; six simulation cycles; native C++
logic tests. That proves workflow logic, framing, guards and failure
handling against models. It does not prove electrical compatibility, real
chip acceptance, Lenovo EC communication, or US70 cause/repair.
