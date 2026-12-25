#!/usr/bin/env python3
"""PC-side CLI for the ESP32 Repair Programmer.

Offline commands (profiles, simulate, us70, diff, plans) need no hardware
and no pyserial. Serial commands exit nonzero when the firmware replies
ERR, on timeout, or on a short response.
"""
from __future__ import annotations
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from repair import profiles, models, us70, external
from repair.backends import SimulatedBackend, SerialBackend, parse_response
from repair.errors import RepairError
from repair.images import sha256, diff_ranges, hexdump, parse_edid
from repair.operations import SpiNor, I2cEeprom, SpiEeprom, Microwire, confirm_token
from repair.ite import IteWorkflow
from repair.serprog import SerprogDevice, SerprogClient

def _print(obj):
    print(json.dumps(obj, indent=2, default=str))

def _pattern(n, seed=0):
    return bytes(((i * 37 + seed) & 0xFF) for i in range(n))

def simulate(kind, profile_name):
    """Full backup -> erase/write -> verify -> restore cycle on a model."""
    if kind == "spi-nor":
        p = profiles.get(profiles.SPI_NOR, profile_name or "W25Q128JV")
        cap = min(p.capacity, 1024*1024)          # model size cap for CLI speed
        prof = profiles.SpiNorProfile(p.name, p.jedec_id, cap, voltage=p.voltage)
        jedec = (p.jedec_id or bytes([0xEF,0x40,0x18])).ljust(3, b"\x18")
        backend = SimulatedBackend(spi_nor=models.SpiNorModel(cap, jedec=jedec))
        dev = SpiNor(backend, prof)
        original, meta = dev.backup(repeats=2)
        image = _pattern(cap, 7)
        log = dev.workflow(image, confirm=confirm_token(p.name, image),
                           original=original)
        backend2 = SimulatedBackend(spi_nor=backend.spi_nor)
        dev2 = SpiNor(backend2, prof)
        restore = dev2.workflow(original,
                                confirm=confirm_token(p.name, original),
                                original=image)
        return {"kind": kind, "profile": p.name, "identify": dev.identify(),
                "backup": meta, "program": log["result"],
                "restore": restore["result"], "qualification": "simulated"}
    if kind == "i2c-eeprom":
        p = profiles.get(profiles.I2C_EEPROM, profile_name or "24C256")
        backend = SimulatedBackend(i2c_eeprom=models.I2cEepromModel(
            p.capacity, p.page_size, p.address_bytes, p.base_address))
        dev = I2cEeprom(backend, p)
        original = dev.read()
        image = _pattern(p.capacity, 3)
        log = dev.workflow(image, confirm=confirm_token(p.name, image), original=original)
        return {"kind": kind, "profile": p.name, "program": log["result"],
                "qualification": "simulated"}
    if kind == "spi-eeprom":
        p = profiles.get(profiles.SPI_EEPROM, profile_name or "25LC256")
        backend = SimulatedBackend(spi_eeprom=models.SpiEepromModel(
            p.capacity, p.page_size, p.address_bytes))
        dev = SpiEeprom(backend, p)
        image = _pattern(p.capacity, 5)
        log = dev.workflow(image, confirm=confirm_token(p.name, image),
                           blank_replacement=True)
        return {"kind": kind, "profile": p.name, "program": log["result"],
                "qualification": "simulated"}
    if kind == "microwire":
        p = profiles.get(profiles.MICROWIRE, profile_name or "93C46")
        backend = SimulatedBackend(microwire=models.MicrowireModel(
            p.words, p.word_bits, p.address_bits))
        dev = Microwire(backend, p)
        image = _pattern(p.capacity, 9)
        log = dev.workflow(image, confirm=confirm_token(p.name, image),
                           blank_replacement=True)
        return {"kind": kind, "profile": p.name, "program": log["result"],
                "qualification": "simulated"}
    if kind == "ite":
        model = models.IteEcModel(initial=_pattern(262144, 11))
        wf = IteWorkflow(model)
        original, meta = wf.backup_triple()
        image = _pattern(262144, 13)
        log = wf.program_verified(image, confirm=confirm_token("IT8227E-256", image),
                                  original=original)
        return {"kind": kind, "backup": meta, "program": log["result"],
                "qualification": "simulated"}
    if kind == "serprog":
        model = models.SpiNorModel(1024*1024)
        device = SerprogDevice(lambda w, r: model.spi_transfer(w, r))
        client = SerprogClient(device.feed)
        client.sync()
        jedec = client.spi_op(bytes([0x9F]), 3)
        return {"kind": kind, "iface": client.iface(), "jedec": jedec.hex(),
                "qualification": "simulated"}
    raise RepairError(f"unknown simulate kind {kind!r}")

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="prog", description="ESP32 repair programmer CLI")
    parser.add_argument("--port", help="Serial port, e.g. COM5 or /dev/ttyUSB0")
    parser.add_argument("--voltage", type=float, choices=(1.8, 3.3),
                        help="measured target I/O voltage; required for ite-probe")
    parser.add_argument("--power-target", action="store_true",
                        help="explicitly enable the adapter's current-limited target supply")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("ports"); sub.add_parser("status"); sub.add_parser("version")
    sub.add_parser("ite-probe"); sub.add_parser("profiles")
    raw = sub.add_parser("raw"); raw.add_argument("command")
    sim = sub.add_parser("simulate")
    sim.add_argument("kind", choices=["spi-nor","i2c-eeprom","spi-eeprom",
                                      "microwire","ite","serprog"])
    sim.add_argument("--profile")
    d = sub.add_parser("diff"); d.add_argument("a"); d.add_argument("b")
    e = sub.add_parser("edid"); e.add_argument("file")
    u = sub.add_parser("us70")
    u.add_argument("--lspci", default=""); u.add_argument("--lsblk", default="")
    u.add_argument("--nvme-list", default=""); u.add_argument("--dmesg", default="")
    u.add_argument("--slot", default="")
    u.add_argument("--confirm-target", action="store_true",
                   help="confirm the selected physical slot contains the Silicon Power US70")
    u.add_argument("--target-node", default="",
                   help="specific /dev/nvmeXnY node for the US70; excludes other NVMe devices")
    u.add_argument("--resistance-ohm", type=float)
    plan = sub.add_parser("plan")
    plan.add_argument("target", choices=["esp","stm32","swd","avr","flashrom",
                                         "spi-nand","emmc","ufs"])
    plan.add_argument("--image", default="firmware.bin")
    plan.add_argument("--partition", default="user")
    args = parser.parse_args(argv)
    try:
        if args.action == "profiles":
            _print(profiles.all_profiles()); return 0
        if args.action == "simulate":
            _print(simulate(args.kind, args.profile)); return 0
        if args.action == "diff":
            a = open(args.a, "rb").read(); b = open(args.b, "rb").read()
            _print({"a_sha256": sha256(a), "b_sha256": sha256(b),
                    "identical": a == b, "diff_ranges": diff_ranges(a, b)})
            return 0 if a == b else 1
        if args.action == "edid":
            _print(parse_edid(open(args.file, "rb").read())); return 0
        if args.action == "us70":
            linux = us70.parse_linux_snapshot(args.lspci, args.lsblk,
                                              args.nvme_list, args.dmesg,
                                              target_node=args.target_node)
            meter = {}
            if args.resistance_ohm is not None:
                meter["resistance_3v3_ohm"] = args.resistance_ohm
            print(us70.build_report(linux=linux, meter=meter, slot=args.slot,
                                    target_confirmed=args.confirm_target,
                                    target_node=args.target_node).to_json())
            return 0
        if args.action == "plan":
            image = open(args.image, "rb").read() if os.path.exists(args.image) else b"\x00"
            plans = {
                "esp": lambda: external.esp_plan(args.port or "COM5", args.image, image),
                "stm32": lambda: external.stm32_uart_plan(args.port or "COM5", args.image, image),
                "swd": lambda: external.swd_plan("stlink.cfg", "stm32f1x.cfg", args.image, image),
                "avr": lambda: external.avr_isp_plan("usbasp", "m328p", args.image, image),
                "flashrom": lambda: external.flashrom_serprog_plan(args.port or "COM5", args.image),
                "spi-nand": lambda: external.nand_layout(external.SPI_NAND["W25N01GV"]),
                "emmc": lambda: external.emmc_plan(args.partition, image),
                "ufs": lambda: external.ufs_plan(image),
            }
            result = plans[args.target]()
            _print(result.__dict__ if hasattr(result, "__dict__") else result)
            return 0
        if args.action == "ports":
            from serial.tools import list_ports
            ports = [p.device for p in list_ports.comports()]
            print("\n".join(ports) if ports else "No serial ports found")
            return 0
        # serial actions
        if not args.port:
            from serial.tools import list_ports
            ports = [p.device for p in list_ports.comports()]
            if len(ports) != 1:
                print(f"choose --port from: {ports}", file=sys.stderr); return 2
            args.port = ports[0]
        command = {"status": "status", "version": "version",
                   "ite-probe": "ite probe",
                   "raw": getattr(args, "command", "")}[args.action]
        backend = SerialBackend(args.port, timeout=5.0 if args.action == "ite-probe" else 3.0,
                                power_target=args.power_target)
        try:
            if args.action == "ite-probe":
                if args.voltage is None:
                    raise RepairError("ite-probe requires --voltage 1.8 or --voltage 3.3 after measuring the target")
                backend.prepare_target(args.voltage)
            data, payload = backend.command(command)
        finally:
            backend.cleanup()
        _print({"data": data, "hex": payload.hex()})
        return 0
    except RepairError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
