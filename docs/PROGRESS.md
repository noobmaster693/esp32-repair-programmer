# Requirement progress record

Scope source: `PROJECT_GOAL.md` (repo root). Reread at startup, after each
checkpoint, and at final review. Status words are strict:

- **simulated** — implemented and verified against local device models/fixtures
- **implemented** — code exists; verification is compile/native-test only
- **profile** — data/plan recorded; no operation qualified
- **blocked** — exact external/physical dependency named; independent work done
- **physical** — bench-qualified (nothing is in this state yet)

Evidence command: `python tools/verify.py` (offline). See `docs/VERIFICATION.md`.

## CH341B-style repair and bench functionality
| Requirement | Status | Implementation / evidence / blocker |
|---|---|---|
| SPI NOR identify/backup/erase/program/verify, full + ranges | simulated | `host/repair/operations.py:SpiNor`, model in `models.py`; full-cycle + range + restore tests; firmware `spi xfer` |
| GD25LR128DSIG (UB3, 1.8V, 16MiB) named target | profile/blocked | Profile recorded; full JEDEC ID + clip/adapter run on the physical part outstanding (B-PHYS-1) |
| Clip/socket adapters 1.8V/3.3V | implemented (design) | `docs/HARDWARE.md` adapter design + BOM; no PCB fabricated/qualified (B-PHYS-2) |
| 24-series I2C EEPROM R/W/verify, full/range, diff/edit, restore | simulated | `I2cEeprom`, page-split + ACK-poll retry; EDID parse; diff/edit in `images.py` |
| 25-series SPI EEPROM | simulated | `SpiEeprom` + model |
| 93-series Microwire (x8/x16) | simulated | `Microwire` + model + firmware `mw xfer` bit-bang |
| Generic SPI, I2C/SMBus, target UART RX/TX | implemented | Firmware `spi/i2c/uart` commands; host serial backend |
| Parallel I/O adapter | implemented (unqualified); serprog parallel blocked | Separate firmware `par read/write` path uses MCP23017; adapter is unqualified. Serprog advertises SPI only until its parallel commands drive and verify real adapter I/O |
| serprog / flashrom SPI workflow | simulated | `host/repair/serprog.py` + firmware `src/core/serprog.cpp`, same opcode table; flashrom plan in `external.py` |

## Vertyanov-style Lenovo EC (UE1 IT8227E-256, NM-D562)
| Requirement | Status | Notes |
|---|---|---|
| Confirm connection/adapter/pinout/voltage on NM-D562 | **blocked B-ITE-2** | Battery-connector SMBus/DBGR is a candidate only. Needs board measurement: idle SDA/SCL voltage, continuity to UE1, adapter pinout. No bus driving before that. |
| Chip ID/revision | implemented | Baseline probe kept (`ite probe`), waveform timing native-tested. No confirmed response from the real board yet. |
| Stream complete 262,144-byte eFlash; 3 reads SHA-256 + byte match | simulated | `host/repair/ite.py:backup_triple` against `IteEcModel`. Real read blocked by B-ITE-1/B-ITE-2. |
| Erase/blank/program/full verify | simulated + **blocked B-ITE-1** | Workflow verified on model. Firmware refuses `ite erase/program` with `ITE_NOT_QUALIFIED`: the DBGR eFlash register sequence for IT8227E-256 is not established from public sources, and inventing destructive register writes would risk the board. Unblock: validated sequence from datasheet, a captured known-good programmer session, or qualified hardware experimentation on a sacrificial EC. Gated raw `ite reg read/write` is provided for that qualification. |
| Validate replacement image | simulated | Exact-size check, blank-image warning, confirm token, preserve-original guard |

## Broader EC coverage (ITE/ENE/Nuvoton/MEC)
Profiles with variants/connection/adapter/voltage/operations fields:
`host/repair/profiles.py:EC_PROFILES`, listed in `docs/COMPATIBILITY.md`.
All are **profile** status; none is claimed validated. In-circuit vs socketed
workflows are recorded per profile as connection methods, not as results.

## Silicon Power US70 diagnosis and repair
| Requirement | Status | Notes |
|---|---|---|
| Read-only diagnostic path: Linux snapshot + common report | simulated | `host/repair/us70.py`, fixtures in `fixtures/us70/`; four-state classification tested |
| Meter entries, ESP32 captures, scope imports in one report | simulated | `build_report`, `import_capture_csv`, `analyse_rail_capture` (missing/collapsing/reset-held) |
| Protected voltage-sense / current sense / timestamped capture hardware | implemented (design+firmware) | `sense` command, `capture run`, adapter design in HARDWARE.md; unqualified (B-PHYS-2) |
| Receive-only E16 UART / service bus | blocked | Pad function + signal voltage on this board unidentified; record before attaching (goal file rule) |
| Actual measurements (resistance, rails), cause, repair | **blocked B-US70-1** | Requires the physical drive + multimeter/scope. Next checkpoint is unchanged: unpowered 3.3V resistance first. Report keeps this as explicit missing evidence. |
| Recovery/verification on native M.2 host | blocked | Depends on diagnosis outcome; collector already distinguishes endpoint/controller/namespace/read-error states |

## Additional targets
| Target | Status | Notes |
|---|---|---|
| ESP/STM32 bootloader, Arm SWD/JTAG, AVR ISP/UPDI | profile (integration) | Tested vendor-tool command plans in `external.py`; raw + Intel HEX images; reset/boot sequence validation in `capture.py` |
| SPI NAND ECC/spare/bad-block | profile | Layout planner preserves page+spare, bad-block list; no device qualified |
| eMMC partition backup/restore | profile | Partition plan, RPMB restore refused; adapter required |
| UFS/specialist via external programmer | profile | Same-workflow integration plan |
| Board recovery profiles | profile | Plan template; each board needs individual validation |

## Diagnostic and hardware targets
Boot/fault capture timeline, trigger/pre-trigger windowing, baud detection,
8N1 decode, sequence validation: **simulated** (`capture.py` + tests).
Passive I2C/SPI sniffing: firmware polling capture reports its measured poll
rate; **implemented with stated limits**, not logic-analyser grade.
Protected interface (voltage sense, 1.8/3.3V select, OE default-off,
current-limited power, clips/sockets): **design implemented** in
`docs/HARDWARE.md`, firmware control lines default safe; PCB unbuilt.

## Common workflow + verification requirements
Identify/profile/image/range agreement, explicit confirm token, verified
original or declared blank replacement, erase→blank→program→readback,
result log with hashes, post-interruption inspection: **simulated**, enforced
in `operations.py`/`ite.py` and tested (wrong size, disconnect, short read,
readback mismatch, ERR+END, timeout framing).
Known baseline bugs fixed: I2C `Wire.begin()` failure now reported;
CLI exits nonzero on firmware `ERR`.
One offline verification command: `python tools/verify.py`.
Wokwi/VS Code: optional, not required. QEMU: `--qemu` path implemented;
see VERIFICATION.md for what was actually run in each environment.

## Blockers (exact)
- **B-ITE-1** Validated IT8227E-256 DBGR eFlash erase/program/read sequence.
- **B-ITE-2** NM-D562 UE1 connection/pinout/I/O voltage measured on the board.
- **B-US70-1** Physical US70 measurements (resistance → rails → reset/clock → boot).
- **B-PHYS-1** Real chips (GD25LR128DSIG, EEPROMs) on clip/socket for qualification.
- **B-PHYS-2** Protected adapter PCB fabricated and electrically qualified.
- **B-PHYS-3** ESP32 on the bench for dry-run + QEMU-vs-hardware comparison.

## Run record (2026-12-25, Muse session)
- Baseline `807c5d2` cloned from `noobmaster693/esp32-repair-programmer`;
  work on branch `muse/complete-software-scope`.
- `python tools/verify.py`: 11 checks pass, 0 fail, 2 skipped
  (PlatformIO/QEMU not in that run). Host suite: 18 unit tests.
- Firmware sources pass host `g++ -fsyntax-only` against Arduino stubs.
- PlatformIO build attempted in the Muse VM: toolchain download did not
  complete within two 280 s/115 s windows (network-bound, not a compile
  error). CI workflow builds firmware and uploads the artifact; QEMU boot
  check is implemented in `tools/verify.py --qemu` for the Windows machine
  where Espressif QEMU is already set up.
- No physical ESP32, Lenovo board, US70, adapter, or real chip was available
  in this environment; all such items remain blockers above, not results.


## Follow-up safety fixes (2026-12-25)
- SPI NOR unaligned range programming snapshots the untouched prefix/suffix
  of affected erase sectors, erases complete sectors, restores untouched bytes,
  and verifies the entire expanded span. The low-level erase API rejects
  unaligned requests rather than silently erasing adjacent data.
- SPI EEPROM writes verify WEL, wait for WIP to clear with a finite timeout,
  and fail explicitly on timeout. The simulator models WIP busy polls and a
  stuck-busy fault; regression tests cover both.
- Serprog advertises and accepts SPI only. Parallel read/write/execute opcodes
  are no longer advertised or accepted until actual adapter I/O exists.
