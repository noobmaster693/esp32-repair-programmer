import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "host"))
from repair import profiles, models, us70, external, capture
from repair.backends import SimulatedBackend, SerialBackend, parse_response
from repair.errors import DeviceError, SafetyError, TransportError, VerifyError, ProfileError
from repair.images import diff_ranges, parse_intel_hex, parse_edid, sha256
from repair.operations import SpiNor, I2cEeprom, SpiEeprom, Microwire, confirm_token
from repair.ite import IteWorkflow, validate_image
from repair.serprog import SerprogDevice, SerprogClient, ACK, NAK

def pat(n, seed=0): return bytes(((i*37+seed) & 0xFF) for i in range(n))

def nor_dev(cap=262144, faults=None, initial=None):
    p = profiles.SpiNorProfile("TEST", bytes([0xEF,0x40,0x18]), cap)
    m = models.SpiNorModel(cap, initial=initial, faults=faults)
    return SpiNor(SimulatedBackend(spi_nor=m), p), m

class TestSpiNor(unittest.TestCase):
    def test_full_cycle_backup_program_verify_restore(self):
        dev, m = nor_dev(initial=pat(262144, 1))
        original, meta = dev.backup(repeats=3)
        self.assertEqual(meta["sha256"], sha256(original))
        image = pat(262144, 2)
        log = dev.workflow(image, confirm=confirm_token("TEST", image), original=original)
        self.assertEqual(log["result"], "verified")
        dev2 = SpiNor(SimulatedBackend(spi_nor=m), dev.p)
        log2 = dev2.workflow(original, confirm=confirm_token("TEST", original), original=image)
        self.assertEqual(log2["result"], "verified")
        self.assertEqual(bytes(m.data), original)
    def test_range_program_preserves_outside(self):
        dev, m = nor_dev(initial=pat(262144, 3))
        image = pat(8192, 4)
        dev.workflow(image, offset=65536, confirm=confirm_token("TEST", image),
                     original=bytes(m.data), full_image=False)
        self.assertEqual(bytes(m.data[65536:73728]), image)
        self.assertEqual(m.data[0], pat(262144,3)[0])
    def test_wrong_size_and_no_original_and_bad_confirm_refused(self):
        dev, _ = nor_dev()
        with self.assertRaises(ProfileError):
            dev.workflow(b"\x00"*10, confirm="x", original=b"")
        image = pat(262144)
        with self.assertRaises(SafetyError):
            dev.workflow(image, confirm=confirm_token("TEST", image))
        with self.assertRaises(SafetyError):
            dev.workflow(image, confirm="PROGRAM TEST wrong", blank_replacement=True)
    def test_unaligned_range_preserves_bytes_outside_requested_image(self):
        initial = pat(262144, 31)
        dev, model = nor_dev(initial=initial)
        offset = 65537
        image = pat(3001, 32)
        log = dev.workflow(image, offset=offset,
                           confirm=confirm_token("TEST", image),
                           original=initial, full_image=False)
        self.assertEqual(log["result"], "verified")
        self.assertEqual(bytes(model.data[:offset]), initial[:offset])
        end = offset + len(image)
        self.assertEqual(bytes(model.data[end:]), initial[end:])
        self.assertEqual(bytes(model.data[offset:end]), image)
        self.assertEqual(log["preserved_prefix_bytes"], offset % 4096)
        self.assertEqual(log["preserved_suffix_bytes"], (-end) % 4096)

    def test_empty_unaligned_image_is_refused_without_erasing(self):
        initial = pat(262144, 33)
        dev, model = nor_dev(initial=initial)
        with self.assertRaises(ProfileError):
            dev.workflow(b"", offset=65537,
                         confirm=confirm_token("TEST", b""),
                         original=initial, full_image=False)
        self.assertEqual(bytes(model.data), initial)

    def test_direct_unaligned_erase_is_refused(self):
        dev, _ = nor_dev()
        with self.assertRaises(ProfileError):
            dev.erase_range(1, 4096)

    def test_original_must_match_live_device_and_confirm_error_leaks_no_token(self):
        initial = pat(262144, 71)
        dev, model = nor_dev(initial=initial)
        image = pat(262144, 72)
        with self.assertRaises(SafetyError):
            dev.workflow(image, confirm=confirm_token("TEST", image),
                         original=pat(262144, 73))
        with self.assertRaises(SafetyError) as caught:
            dev.workflow(image, confirm="wrong", original=initial)
        self.assertNotIn(confirm_token("TEST", image), str(caught.exception))
        self.assertEqual(bytes(model.data), initial)

    def test_workflow_always_cleans_up_if_identity_setup_fails(self):
        class FailingBackend:
            cleaned = False
            def prepare_target(self, voltage):
                raise DeviceError("target setup failed")
            def cleanup(self):
                self.cleaned = True
        backend = FailingBackend()
        p = profiles.SpiNorProfile("TEST", bytes([0xEF,0x40,0x18]), 262144)
        dev = SpiNor(backend, p)
        image = pat(262144, 75)
        with self.assertRaises(DeviceError):
            dev.workflow(image, confirm=confirm_token("TEST", image),
                         blank_replacement=True)
        self.assertTrue(backend.cleaned)

    def test_generic_profile_cannot_authorize_programming(self):
        p = profiles.SpiNorProfile("GENERIC", None, 262144)
        model = models.SpiNorModel(262144)
        dev = SpiNor(SimulatedBackend(spi_nor=model), p)
        image = pat(262144, 74)
        with self.assertRaises(ProfileError):
            dev.workflow(image, confirm=confirm_token("GENERIC", image),
                         blank_replacement=True)

    def test_disconnect_and_mismatch_and_short_read(self):
        dev, _ = nor_dev(faults=models.Faults(disconnect_after_ops=5))
        with self.assertRaises(TransportError):
            dev.backup()
        dev, _ = nor_dev(faults=models.Faults(corrupt_read_at=100))
        image = pat(262144, 5)
        with self.assertRaises(VerifyError):
            dev.workflow(image, confirm=confirm_token("TEST", image), blank_replacement=True)
        dev, _ = nor_dev(faults=models.Faults(short_read=True))
        with self.assertRaises(TransportError):
            dev.read(0, 512)
    def test_identify_gd25_named_target(self):
        p = profiles.SPI_NOR["GD25LR128DSIG"]
        self.assertEqual(p.capacity, 16*1024*1024)
        self.assertEqual(p.voltage, 1.8)
        self.assertEqual(p.qualification, "named")   # not claimed physical

class TestEeproms(unittest.TestCase):
    def test_i2c_24c02_edid_and_24c256(self):
        for name in ("24C02", "24C256", "24C512"):
            p = profiles.I2C_EEPROM[name]
            b = SimulatedBackend(i2c_eeprom=models.I2cEepromModel(
                p.capacity, p.page_size, p.address_bytes, p.base_address,
                faults=models.Faults(nack_first=2)))
            dev = I2cEeprom(b, p)
            image = pat(p.capacity, 6)
            log = dev.workflow(image, confirm=confirm_token(name, image),
                               blank_replacement=True)
            self.assertEqual(log["result"], "verified")
    def test_i2c_24c512_never_exceeds_wire_tx_buffer(self):
        class BoundedI2cBackend(SimulatedBackend):
            def i2c_write(self, addr, data):
                if len(data) > 128:
                    raise DeviceError(f"Wire TX buffer overflow: {len(data)} bytes")
                return super().i2c_write(addr, data)
        p = profiles.I2C_EEPROM["24C512"]
        backend = BoundedI2cBackend(i2c_eeprom=models.I2cEepromModel(
            p.capacity, p.page_size, p.address_bytes, p.base_address))
        dev = I2cEeprom(backend, p)
        image = pat(p.capacity, 83)
        log = dev.workflow(image, confirm=confirm_token(p.name, image),
                           blank_replacement=True)
        self.assertEqual(log["result"], "verified")

    def test_spi_eeprom_and_microwire_x16_x8(self):
        p = profiles.SPI_EEPROM["25LC256"]
        dev = SpiEeprom(SimulatedBackend(spi_eeprom=models.SpiEepromModel(
            p.capacity, p.page_size, p.address_bytes)), p)
        image = pat(p.capacity, 7)
        self.assertEqual(dev.workflow(image, confirm=confirm_token(p.name, image),
                                      blank_replacement=True)["result"], "verified")
        mp = profiles.MICROWIRE["93C46"]
        dev = Microwire(SimulatedBackend(microwire=models.MicrowireModel(
            mp.words, 16, mp.address_bits)), mp)
        image = pat(mp.capacity, 8)
        self.assertEqual(dev.workflow(image, confirm=confirm_token(mp.name, image),
                                      blank_replacement=True)["result"], "verified")
        # x8 organisation: 128 words, 7 address bits
        dev8 = Microwire(SimulatedBackend(microwire=models.MicrowireModel(
            128, 8, 7)), mp, word_bits=8)
        self.assertEqual(dev8.workflow(image, confirm=confirm_token(mp.name, image),
                                       blank_replacement=True)["result"], "verified")
    def test_spi_eeprom_waits_for_wip_and_times_out(self):
        p = profiles.SPI_EEPROM["25LC256"]
        model = models.SpiEepromModel(p.capacity, p.page_size, p.address_bytes,
                                      write_busy_polls=4)
        dev = SpiEeprom(SimulatedBackend(spi_eeprom=model), p)
        payload = pat(180, 41)
        dev.write(0, payload)
        self.assertEqual(dev.read(0, len(payload)), payload)
        self.assertEqual(model.busy_polls, 0)

        stuck = models.SpiEepromModel(p.capacity, p.page_size, p.address_bytes,
                                      stuck_busy=True)
        stuck_dev = SpiEeprom(SimulatedBackend(spi_eeprom=stuck), p,
                              ready_timeout=0.005, poll_interval=0.001)
        with self.assertRaisesRegex(DeviceError, "WIP timeout"):
            stuck_dev.write(0, b"\x00")

    def test_edid_parse(self):
        block = bytearray(128)
        block[:8] = bytes([0,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0])
        block[8:10] = ((4 << 10) | (5 << 5) | 12).to_bytes(2, "big")  # DEL-ish
        block[127] = (-sum(block[:127])) & 0xFF
        info = parse_edid(bytes(block))
        self.assertTrue(info["header_ok"] and info["checksum_ok"])

class TestIte(unittest.TestCase):
    def test_triple_backup_and_program(self):
        model = models.IteEcModel(initial=pat(262144, 9))
        wf = IteWorkflow(model)
        original, meta = wf.backup_triple()
        self.assertEqual(len(original), 262144)
        image = pat(262144, 10)
        log = wf.program_verified(image, confirm=confirm_token("IT8227E-256", image),
                                  original=original)
        self.assertIn("simulated", log["result"])
    def test_guards(self):
        wf = IteWorkflow(models.IteEcModel())
        with self.assertRaises(ProfileError):
            validate_image(b"\x00"*100)
        image = pat(262144)
        with self.assertRaises(SafetyError):
            wf.program_verified(image, confirm=confirm_token("IT8227E-256", image))
        physical = IteWorkflow(models.IteEcModel(), physical=True)
        with self.assertRaises(SafetyError):
            physical.program_verified(image, confirm=confirm_token("IT8227E-256", image),
                                      blank_replacement=True)

class FakeSerial:
    def __init__(self, *args, **kwargs):
        self.commands = []
        self.pending = []
        self.oe = False
        self.power = False
        self.voltage = 1.8
    def reset_input_buffer(self):
        self.pending = []
    def write(self, data):
        cmd = data.decode("ascii").strip()
        self.commands.append(cmd)
        if cmd.startswith("unlock "):
            self.pending = [b"OK unlock expires_ms=120000\n", b"END\n"]
        elif cmd == "status":
            self.pending = [
                b"OK status\n",
                f"DATA unlocked=1\n".encode(),
                f"DATA output_enable={int(self.oe)}\n".encode(),
                f"DATA target_power={int(self.power)}\n".encode(),
                f"DATA target_voltage_select={self.voltage:.1f}\n".encode(),
                b"END\n"]
        elif cmd == "oe on":
            self.oe = True; self.pending = [b"OK oe state=1\n", b"END\n"]
        elif cmd == "oe off":
            self.oe = False; self.pending = [b"OK oe state=0\n", b"END\n"]
        elif cmd.startswith("voltage "):
            self.voltage = float(cmd.split()[1])
            self.pending = [f"OK voltage volts={self.voltage:.1f}\n".encode(), b"END\n"]
        elif cmd == "power on":
            self.power = True; self.pending = [b"OK power state=1\n", b"END\n"]
        elif cmd == "power off":
            self.power = False; self.pending = [b"OK power state=0\n", b"END\n"]
        elif cmd == "sense":
            self.pending = [f"OK sense raw=1000 volts={self.voltage:.3f} divider=4.03\n".encode(), b"END\n"]
        elif cmd in ("lock", "safe"):
            self.oe = False; self.power = False; self.voltage = 1.8
            self.pending = [b"OK safe\n", b"END\n"]
        else:
            self.pending = [b"OK command\n", b"END\n"]
        return len(data)
    def flush(self): pass
    def readline(self):
        return self.pending.pop(0) if self.pending else b""
    def close(self): pass


class TestSerprogAndProtocol(unittest.TestCase):
    def test_serial_backend_unlocks_selects_voltage_and_enables_oe(self):
        fake = FakeSerial()
        backend = SerialBackend("TEST", serial_factory=lambda *a, **k: fake)
        backend.prepare_target(3.3)
        self.assertIn("unlock I-UNDERSTAND-DESTRUCTIVE", fake.commands)
        self.assertIn("voltage 3.3", fake.commands)
        self.assertIn("oe on", fake.commands)
        self.assertTrue(fake.oe)
        self.assertEqual(fake.voltage, 3.3)
        backend.i2c_write(0x50, b"\\x00")
        self.assertTrue(any(x.startswith("i2c write 80") for x in fake.commands))
        backend.cleanup()
        self.assertFalse(fake.oe)
        self.assertEqual(fake.voltage, 1.8)

    def test_serial_backend_powers_target_only_when_explicitly_requested(self):
        fake = FakeSerial()
        backend = SerialBackend("TEST", serial_factory=lambda *a, **k: fake,
                                power_target=True)
        backend.prepare_target(3.3)
        self.assertIn("power on", fake.commands)
        self.assertTrue(fake.power)
        self.assertTrue(fake.oe)
        backend.cleanup()
        self.assertFalse(fake.power)

    def test_serial_backend_renews_without_unnecessarily_toggling_oe(self):
        fake = FakeSerial()
        fake.oe = True
        fake.voltage = 3.3
        backend = SerialBackend("TEST", serial_factory=lambda *a, **k: fake)
        backend._unlocked_at = 0.0
        backend.prepare_target(3.3)
        self.assertTrue(fake.oe)
        self.assertNotIn("oe off", fake.commands)
        self.assertNotIn("voltage 3.3", fake.commands)

    def test_serprog_flashrom_sequence(self):
        model = models.SpiNorModel(262144)
        device = SerprogDevice(lambda w, r: model.spi_transfer(w, r))
        client = SerprogClient(device.feed)
        client.sync(); self.assertEqual(client.iface(), 1)
        self.assertEqual(client.spi_op(bytes([0x9F]), 3), bytes([0xEF,0x40,0x18]))
        self.assertEqual(device.feed(bytes([0x05])), bytes([ACK, 0x08]))
        self.assertEqual(device.feed(bytes([0x12, 0x08])), bytes([ACK]))
        self.assertEqual(device.feed(bytes([0x12, 0x09])), bytes([NAK]))
        advertised = device.feed(bytes([0x02]))
        self.assertEqual(advertised[0], ACK)
        command_map = advertised[1:]
        self.assertTrue(command_map[0x16 // 8] & (1 << (0x16 % 8)))
        for unsupported in range(0x09, 0x10):
            self.assertFalse(command_map[unsupported // 8] & (1 << (unsupported % 8)))
        self.assertEqual(device.feed(bytes([0x09])), bytes([NAK]))
        # unknown command NAKs; oversize SPI op NAKs without desync
        self.assertEqual(device.feed(bytes([0x7F])), bytes([NAK]))
        resp = device.feed(bytes([0x13]) + (9999).to_bytes(3,"little")
                           + (0).to_bytes(3,"little") + bytes(9999))
        self.assertEqual(resp, bytes([NAK]))
        # Oversized operations are NAKed only after the announced write
        # payload has been consumed, so the following command stays aligned.
        header = bytes([0x13]) + (600).to_bytes(3, "little") + (0).to_bytes(3, "little")
        self.assertEqual(device.feed(header + bytes(200)), b"")
        self.assertEqual(device.feed(bytes(400)), bytes([NAK]))
        self.assertEqual(device.feed(bytes([0x00])), bytes([ACK]))
        # S_DELAY is bounded and accepts fragmented command frames.
        self.assertEqual(device.feed(bytes([0x16, 10, 0])), b"")
        self.assertEqual(device.feed(bytes([0, 0])), bytes([ACK]))
        self.assertEqual(device.feed(bytes([0x16]) + (100001).to_bytes(4, "little")),
                         bytes([NAK]))
    def test_serial_backend_preserves_partial_lines_and_poison_timeout(self):
        class PartialSerial(FakeSerial):
            def __init__(self):
                super().__init__()
                self.chunks = []
            def readline(self):
                return self.chunks.pop(0) if self.chunks else b""
            def write(self, data):
                self.chunks.extend([b"OK sta", b"tus\r", b"\nDATA value=1\n", b"END\n"])
                return len(data)
        fake = PartialSerial()
        backend = SerialBackend("TEST", serial_factory=lambda *a, **k: fake)
        data, _ = backend.command("status")
        self.assertEqual(data["value"], "1")

        class TimeoutSerial(FakeSerial):
            def readline(self): return b""
        timed_out = SerialBackend("TEST", serial_factory=lambda *a, **k: TimeoutSerial())
        timed_out.timeout = 0.001
        with self.assertRaises(TransportError):
            timed_out.command("status")
        with self.assertRaisesRegex(TransportError, "reconnect"):
            timed_out.command("status")

    def test_err_end_is_error(self):
        # Known baseline bug: ERR followed by END must not be success.
        with self.assertRaises(DeviceError):
            parse_response(["ERR LOCKED nope", "END"])
        with self.assertRaises(TransportError):
            parse_response(["OK status"])          # missing END = short response
        data, payload = parse_response(["OK spi_xfer", "DATA hex=ef4018", "END"])
        self.assertEqual(payload, bytes([0xEF,0x40,0x18]))

class TestUs70(unittest.TestCase):
    def test_classification_states(self):
        cases = [
            ("", "", "", "", "no_pcie_endpoint"),
            ("01:00.0 Non-Volatile memory controller: Phison PS5016-E16", "", "", "",
             "pcie_without_nvme_controller"),
            ("Non-Volatile memory controller: Phison PS5016-E16", "", "/dev/nvme0", "",
             "controller_without_namespace"),
            ("Non-Volatile memory controller: Phison PS5016-E16", "nvme0n1 1.9TB",
             "/dev/nvme0n1 2.0 TB", "nvme0n1: I/O error",
             "namespace_with_read_errors"),
        ]
        for lspci, lsblk, nvme, dmesg, expected in cases:
            node = ("/dev/nvme0" if expected in ("pcie_without_nvme_controller",
                                                   "controller_without_namespace")
                    else "/dev/nvme0n1")
            linux = us70.parse_linux_snapshot(lspci, lsblk, nvme, dmesg,
                                               target_node=node)
            self.assertEqual(us70.classify(linux, target_confirmed=True), expected, linux)
    def test_generic_nvme_is_not_assumed_to_be_us70(self):
        linux = us70.parse_linux_snapshot(
            "01:00.0 Non-Volatile memory controller: Generic NVMe Controller",
            "nvme0n1 2.0TB", "/dev/nvme0n1", "",
            target_node="/dev/nvme0n1")
        self.assertFalse(linux["target_match"])
        self.assertEqual(us70.classify(linux), "insufficient_evidence")
        self.assertEqual(us70.classify(linux, target_confirmed=True),
                         "insufficient_evidence")

    def test_report_keeps_missing_evidence(self):
        report = us70.build_report(linux={"pcie_endpoint": False})
        self.assertEqual(report.classification, "insufficient_evidence")
        confirmed = us70.build_report(linux={"pcie_endpoint": False}, target_confirmed=True)
        self.assertEqual(confirmed.classification, "no_pcie_endpoint")
        self.assertTrue(any("resistance" in m for m in report.missing_evidence))
        self.assertTrue(any("US70" in m for m in report.missing_evidence))
        self.assertTrue(any("unresolved" in m for m in confirmed.missing_evidence))
    def test_rail_capture_analysis(self):
        fixture = os.path.join(os.path.dirname(__file__), "..", "fixtures",
                               "us70", "rail-collapse.csv")
        with open(fixture, encoding="utf-8") as fh:
            events = us70.import_capture_csv(fh.read(), source="fixture")
        findings = {f["rail"]: f["finding"] for f in us70.analyse_rail_capture(events)}
        self.assertEqual(findings["3v3_in"], "present")
        self.assertEqual(findings["vcc_core"], "collapsing")
        self.assertEqual(findings["vcc_nand"], "no_evidence")
        self.assertEqual(findings["PERST#"], "reset_held_asserted")

class TestCaptureAndExternal(unittest.TestCase):
    def test_baud_and_uart_decode_and_sequence(self):
        edges = [i * 9 for i in range(40)]       # ~115200 baud bit period
        baud, conf = capture.detect_baud(edges)
        self.assertEqual(baud, 115200)
        # 8N1 'A' at 10 samples/bit
        samples = [1]*10 + [0]*10
        for b in range(8):
            samples += [ (0x41 >> b) & 1 ] * 10
        samples += [1]*20
        self.assertEqual(capture.decode_uart_8n1(samples, 1000, 10000), b"A")
        steps = [capture.SequenceStep("BOOT0","drive_high"),
                 capture.SequenceStep("RESET","drive_low"),
                 capture.SequenceStep("RESET","wait_ms",10),
                 capture.SequenceStep("RESET","release")]
        self.assertEqual(capture.validate_sequence(steps, {"BOOT0","RESET"}), [])
        bad = [capture.SequenceStep("X","drive_high")]
        self.assertTrue(capture.validate_sequence(bad, {"BOOT0"}))
    def test_external_plans_and_guards(self):
        self.assertIn("esptool", external.esp_plan("COM5","fw.bin",b"\x00").shell())
        self.assertIn("serprog", external.flashrom_serprog_plan("COM5","fw.bin").shell())
        layout = external.nand_layout(external.SPI_NAND["W25N01GV"], bad_blocks=[3])
        self.assertEqual(layout["bad_blocks"], [3])
        for operation in ("backup", "restore", "erase"):
            with self.assertRaises(SafetyError):
                external.emmc_plan("rpmb", b"\x00", operation=operation)
        self.assertEqual(external.emmc_plan("rpmb", b"", operation="info")["partition"], "rpmb")
        with self.assertRaises(ProfileError):
            external.emmc_plan("user", b"\x00", operation="sanitize")
        self.assertEqual(external.emmc_plan("boot0", b"\x00")["partition"], "boot0")
    def test_images(self):
        self.assertEqual(diff_ranges(b"aaaa", b"aaba"), [(2,1)])
        base, image = parse_intel_hex(":0400000001020304F2\n:00000001FF\n")
        self.assertEqual((base, image), (0, bytes([1,2,3,4])))
        with self.assertRaises(ProfileError):
            parse_intel_hex(":040000000102030400\n")

if __name__ == "__main__":
    unittest.main()
