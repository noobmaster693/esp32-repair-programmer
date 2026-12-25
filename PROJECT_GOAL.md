# ESP32 Repair Programmer project goal

Build a universal bench programmer and recovery tool around the classic ESP32-WROOM-32 DevKit. One PC application should handle target identification, backups, programming, readback verification, and diagnostics. The ESP32 handles supported low-speed interfaces directly. Dedicated adapters and established vendor tools extend the same workflow to other targets.

The Lenovo Legion and the Silicon Power US70 SSD are the first two real repair targets. The initial milestones cover CH341B-style repair and bench functionality, the Vertyanov-style workflow for the Lenovo's ITE IT8227E-256, and the US70's board-level diagnosis and recovery. Broader memory and controller support builds on those workflows.

## Starting point

The baseline is `main` at commit `807c5d2`. The modular PlatformIO firmware and Python CLI support a serial command interface, high-impedance startup for target pins, basic GPIO commands, and a read-only `ite probe`. The probe sends the ITE activation waveform and attempts to read the chip ID and revision. The firmware built successfully on the Windows development PC. Windows reported no serial ports during the check, so there is no off-target ESP32 dry-run or confirmed Lenovo EC response yet.

General-purpose SPI NOR, EEPROM programming, target UART, and parallel I/O are planned. Full EC reads and erase, write, and verify operations are also planned. The [existing roadmap](docs/ROADMAP.md) and [architecture notes](docs/ARCHITECTURE.md) describe the Phase 1 implementation.

## Acceptance milestones

### CH341B-style repair and bench functionality

- Identify, back up, erase, program, and verify common 25-series SPI NOR chips. Support full images and selected ranges, with clip and socket adapters for 1.8 V and 3.3 V parts.
- Cover the Lenovo's **UB3 external BIOS flash**, a 1.8 V GigaDevice GD25LR128DSIG with a 16 MiB capacity, as a named compatibility target. The original repair work used a CH341A with a 1.8 V adapter and verified the SPI flash readback.
- Read, write, and verify 24-series I²C EEPROMs. Extend serial EEPROM coverage to 25-series SPI and selected 93-series Microwire parts for configuration and calibration memory, including display EDID. Support full and range backups, edit and diff previews, and restoring an original image to a compatible replacement.
- Provide general-purpose SPI and I²C/SMBus transactions, target UART receive/transmit, and an optional parallel I/O adapter for repair workflows that use it.
- Provide a `serprog` mode for flashrom-compatible SPI workflows. Functional parity is judged by the supported repair jobs and interfaces.

### Vertyanov-style programming for the Lenovo

- Target **UE1**, the ITE IT8227E-256 with 256 KiB of internal eFlash on the Lenovo Legion 5 17ACH6H **NM-D562**. The secondary IT8176FN and the UB3 BIOS chip are separate devices.
- Confirm the exact connection, adapter, pinout, and I/O voltage on the NM-D562. The battery-connector SMBus/DBGR path is the current candidate. Its ability to communicate with UE1 still needs to be demonstrated on the board.
- Obtain a valid chip ID and revision, identify the flash geometry, and stream the complete 262,144-byte eFlash image to the PC.
- Save three reads and confirm they match by both SHA-256 and byte comparison. Preserve the verified original before enabling the erase and program workflow on this target.
- Validate the intended replacement image for this board and chip. Demonstrate erase, blank check, programming, and full byte-for-byte readback verification.

### Broader SUCCESSOR-style EC coverage

Add validated profiles for additional ITE, ENE, Nuvoton, and Microchip MEC embedded controllers. Each entry in the supported device list should specify the applicable variants, connection method, adapter, voltage, and the operations that have passed validation. Add in-circuit and socketed workflows where each has been demonstrated.

The commercial reference from the repair handoff is the **Vertyanov SUCCESSOR/JIG**. The handoff also discussed the **SVOD4** at approximately €256 plus shipping. A previously checked listing showed the **SUCCESSOR V3 + BASE3** at $410 and out of stock. These are historical references. The JIG manual documents ITE programming and automatic verification, and the SUCCESSOR listing describes multiple EC families, SPI flash, and 1.8 V and 3.3 V signaling. The exact supported connection to the NM-D562 remains an open item. [Vertyanov JIG manual](https://vssh.store/VERTYANOV_JIG/UPD/Instruction%20Vertyanov%20JIG%20ver3.pdf) · [SUCCESSOR BASE3 listing](https://lapparts.net/product/vertyanov-successor-base3-programmer/) · [WCH CH341 datasheet](https://bitsavers.trailing-edge.com/components/wch/_dataSheets/CH341DS1.PDF#page=1)

### Silicon Power US70 2 TB NVMe diagnosis and repair

- **Target hardware.** The US70 is an M.2 PCIe 4.0 ×4 SSD with a Phison PS5016-E16-32 controller, four NAND packages marked `TABHG65AWV`, and two SK hynix DDR4 packages marked `H5AN8G8NAFR-UHC`.
- **Last confirmed result.** The seller reported that Windows Disk Management saw the SSD but could not create a volume. In the later Linux Mint test, the US70 was installed alone in the exact M.2 slot that worked with the Crucial T500. It produced no PCIe endpoint in `lspci`, no NVMe subsystem, and no controller or namespace device. The fault is currently at the board or controller-startup stage.
- **Next diagnostic checkpoint.** The handoff calls for recording the unpowered 3.3 V input-to-ground resistance first, then checking input and local regulator rails if appropriate. Board measurements should establish whether controller, DRAM, and NAND power are present before investigating reset, reference clock, and controller startup. The archive has no resistance reading, rail measurements, confirmed cause, or repair attempt.
- **Programmer contribution.** Build a US70 diagnostic profile for timestamped capture of confirmed low-speed power, enable, and reset signals. Add receive-only boot logging if an E16 UART is identified, or service-bus inspection if a usable interface is confirmed. Record the pad function and signal voltage before attaching the probe. Any external SPI ROM or controller programming route remains to be identified on this board. PCIe link analysis and the reference clock require separate instrumentation.
- **Recovery and verification.** Determine the repair from the measurements. If controller or firmware service is indicated, use a verified US70-compatible recovery path and retain any readable original data. Once the device enumerates, use a native M.2 host to verify stable detection across cold boots, the expected 2 TB namespace, available health and error logs, and non-destructive reads. The programmer milestone is a validated diagnostic profile and any supported recovery functions. The repair milestone is a usable drive.

The evidence is in `fixability of nvme ssd-20261220T194107Z-1-001.zip`. Its latest SSD handoff is `fixability_of_nvme_ssd_Full_Context_Handoff_2026-09-05_1934_CEST.md`. Seller screenshot `1000118450.png` records the original symptom. Board photos `1000121128.jpg` and `1000121129.jpg` show the two sides.

#### US70 failure modes and required capabilities

Investigate in the order below. The lack of a PCIe endpoint determines where diagnosis starts. The failure component remains unknown. Preserve the seller's earlier symptom as evidence of possible intermittent operation.

| Candidate failure | Evidence to collect | What the project needs |
| --- | --- | --- |
| **M.2 input power path**. Poor contact, an open input path, a shorted component, or input voltage collapse. | Record unpowered resistance with a multimeter. Compare the 3.3 V at the connector and on the board, and capture input voltage and current during startup. | Add a protected voltage-sense front end, optional inline current sensing, and timestamped capture. Allow manual meter entries until the adapter exists. A confirmed input fault leads to component-level repair. |
| **Local power or sequencing**. A missing, delayed, or collapsing controller, DRAM, or NAND supply can stall startup. | Capture the order and duration of mapped rail, enable, and power-good events. Confirm fast transients with an oscilloscope where the recorder's bandwidth is insufficient. Verify the function and expected range of each point before interpreting it. | Capture analog rail events and digital edges on one timeline, with a trigger and pre-trigger history. Preserve calibration and probe identification with the trace. Use the evidence to distinguish missing enable, regulator failure, and a rail pulled down by a load. |
| **Reset, reference clock, or PCIe link**. Reset may remain asserted, clock may be absent, or the connector, traces, or PHY may prevent link training. | Compare the cold-start reset sequence and the Linux root-port evidence with a known-good run. Capture `PERST#` and `CLKREQ#` when their points and electrical levels are confirmed. Check reference clock and PCIe lanes with suitable external instruments. | Add protected input-only sideband capture and a Linux collector for PCIe topology, available link information, and kernel/AER logs. Any inline M.2 fixture needs link validation with a known-good device before its results can be trusted. [PCIe signal overview](https://www.ti.com/lit/an/spradh9/spradh9.pdf) · [Linux PCIe AER](https://docs.kernel.org/PCI/pcieaer-howto.html) |
| **Controller boot or firmware**. The E16 could stall early, including while loading its firmware or initializing storage. | Look for boot activity after power, reset, and clock have been checked. The E16 controller documentation lists UART and external-ROM interfaces. Their presence, pinout, and I/O voltage on this US70 still need confirmation. | Add receive-only raw UART capture with timestamps and configurable baud. Add read-only SPI identification and backup if an actual external ROM is identified. Implement a write backend only after a compatible board-specific image and verified recovery interface are established. [Phison E16 controller brief](https://ssd-tester.de/downloads/controller/Phison%20PS5016-E16.pdf) |
| **DRAM, NAND, or controller hardware**. Memory initialization, a failing NAND channel, or a controller or BGA fault are possible. | Use repeated boot evidence, the relevant supply traces, and any available device diagnostics. Identify whether the controller starts and where it stops. An absent endpoint or silent UART alone leaves these possibilities unresolved. | Import external instrument captures and service reports into the same case log. Use specialist memory diagnostics or board repair if evidence points to this branch. Generic SPI NOR programming and raw NAND reads cannot by themselves reconstruct the SSD's flash translation layer. |
| **NVMe or media failure after detection**. The controller may appear on PCIe but fail to initialize, present no namespace, or report read errors. | Capture the PCIe endpoint, NVMe controller and namespace data, then SMART and error logs where available. Prioritize a read-only image if important data becomes accessible. | Collect read-only reports with Linux and `nvme-cli`, matched to the selected drive's identity and slot. Treat format, sanitize, and firmware updates as separate operations outside the diagnostic collector. [nvme-cli documentation](https://github.com/linux-nvme/nvme-cli/tree/master/Documentation) |

Build the **read-only US70 diagnostic path first**. Start with a Linux host snapshot and a common report format that can accept meter entries, ESP32 captures, and scope exports. Then connect the shared rail, sideband, and serial capture functions to that report. A report should distinguish **no PCIe endpoint**, **PCIe endpoint without an initialized NVMe controller**, **controller without a usable namespace**, and **namespace with read errors**. Unavailable inputs and ambiguous causes must remain explicit.

Verify the reporting and capture logic with recorded or synthetic fixtures for missing power, a collapsing rail, reset held, missing endpoint, controller without a namespace, and read errors. Check that the tool preserves the observations and marks missing evidence accurately. Physical qualification establishes the actual US70 signals, electrical measurements, and cause of failure.

## Additional programming and recovery targets

| Target | Intended capability |
| --- | --- |
| **Microcontroller firmware** | Use established tools for supported ESP and STM32 bootloader modes. Extend to Arm SWD/JTAG and AVR ISP/UPDI through compatible probes or adapters. Support raw binaries and address-aware firmware formats where applicable. |
| **SPI NAND** | Read, back up, program, and verify selected devices with the correct ECC, spare-area layout, and bad-block handling for each supported part. |
| **eMMC** | Provide partition-aware backup and restore on selected devices through a suitable adapter. Support explicit partition selection and preserve device-specific data during repair. |
| **UFS and other specialist storage** | Integrate a dedicated external programmer via the PC application so image selection, backup, verification, and logging use the same workflow. |
| **Board recovery** | Coordinate reset and boot signals, detect supported recovery modes, and launch the relevant vendor tool. Add selected embedded and older Android devices as individually validated profiles. |

## Diagnostic and hardware targets

- **Boot and fault capture.** Record target UART logs and GPIO events on a common timeline, with reset or power-good triggers and exportable captures. Add baud-rate detection and passive low-speed I²C/SMBus and SPI capture within measured limits. Use the US70 to validate this workflow on the signals that can be identified on its board.
- **Configurable timing.** Allow repeatable, target-specific reset and boot sequences. Keep waveform generation and capture reusable across drivers.
- **Protected interface hardware.** Include target-voltage sensing, selectable 1.8 V and 3.3 V signaling, and a hardware output-enable stage that defaults off. Plan optional current-limited power for loose chips and interchangeable clips, sockets, ribbon adapters, and test leads.
- **Device and board profiles.** Keep chip geometry and supported operations in device profiles. Put connector mappings, expected signaling voltage, and sequence details in board profiles. A generic bus mode should let the user work with an unfamiliar board before a profile exists.

## Common programming workflow

1. Identify the target and check that the selected profile, adapter, image size, and address ranges agree.
2. Show the ranges to erase and program and any device-specific data to preserve. Require an explicit programming action.
3. Keep a verified original where readable. Use a separate replacement workflow for an already blank chip.
4. Erase and blank-check where the device and operation require it. Program the intended range and compare the readback with the intended contents.
5. Save the original, the intended image, and a result log containing the target identity, ranges, and verification result. After an interruption, inspect the actual chip contents before continuing.

## Verification without manual ESP32 testing during development

- Keep the firmware build, host tests, and simulator scenarios runnable through one documented verification command for the controller. Produce a flashable artifact and a record of what passed.
- Test file sizes and address bounds, command framing, timeouts, short reads, interrupted transfers, bus cleanup, and nonzero CLI exit status for device errors. Two known issues to address are the I²C wrapper reporting success after a failed `Wire.begin()` and the Python CLI reporting success when the firmware replies `ERR` followed by `END`.
- Use a known virtual flash image to prove a complete backup, program, verify, and restore cycle. Include a wrong-size image, simulated disconnect, and readback mismatch.
- Try [Wokwi CLI on Windows](https://docs.wokwi.com/wokwi-ci/cli-installation) with the compiled PlatformIO firmware. It needs a Wokwi token for automated runs. Its [optional MCP server](https://docs.wokwi.com/wokwi-ci/mcp-support) is available if interactive simulator control is useful. Keep local tests runnable without Wokwi credentials and use [PlatformIO native tests](https://docs.platformio.org/en/stable/advanced/unit-testing/runner.html) where they fit.
- Model the ITE command exchange and failure paths in simulation. Capture and check the digital activation timings where supported. Establish electrical compatibility, signal quality, and real chip acceptance by physical qualification. Record simulated and physically qualified operations in the compatibility list so each claim has a clear basis.

## Build order and autonomous completion

1. **Ship a SPI NOR programming workflow.** Build and simulate identification, backup, erase, programming, full verification, and restore. Add I²C EEPROM programming to reach the core CH341B-style milestone.
2. **Bring the Lenovo EC path from identification to verified reflash.** Prepare and simulate the software during development. Qualify the bench connection, repeatable backups, and readback on physical hardware before treating the Lenovo workflow as proven.
3. **Bring up the US70 diagnostic workflow.** Start the SSD's board-level measurements alongside software development. Implement target UART, triggered boot and GPIO capture, and generic bus access. Qualify the protected adapter hardware and use the findings to determine the SSD's repair path.
4. **Broaden coverage.** Add other EC families and MCU recovery, followed by SPI NAND, eMMC, and external storage programmers.

Run the entire project as **one persistent Codex Agent Controller objective**. The build order sets the sequence of checkpoints. Continue directly from each checkpoint into the remaining work.

- Use this file as the complete scope for the run, including every acceptance milestone, US70 fault-tree branch, programming and recovery target, diagnostic and hardware target, common workflow step, and verification requirement. Read it at startup and compare it with progress after resuming, after each milestone, and before reporting completion.
- Maintain a requirement-by-requirement progress record in the worktree. For each requirement, record the implementation and verification evidence or the exact unresolved dependency. Keep the scope intact when individual items are blocked. Try supported alternatives, continue independent work, and revisit blockers when their dependencies change and during the final review.
- Complete everything that can be meaningfully implemented and verified with the available tools. Where a physical prerequisite blocks an operation, finish its independent software, fixtures, and documentation and record exactly what physical evidence or external access remains. Keep simulated results, physical qualification, and actual repair outcomes explicit.
- Deliver a flashable firmware build, usable PC tools, relevant protected-interface and adapter designs, supported chip and board profiles, operating instructions, reproducible tests, and a compatibility record. Complete a final scope review against every requirement before closing the run. Update the compatibility record as bench qualification becomes available.
