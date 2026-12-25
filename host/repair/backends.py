"""Transports: simulated device models and the ESP32 serial protocol v2.

Serial protocol (firmware src/core/command_protocol.cpp):
  request  : one ASCII line
  response : OK/ERR line, optional DATA lines, terminating END line
  DATA hex=<hex> carries binary payloads (chunked by the caller)
An ERR line is always an error here, even when END follows it. (That was a
known baseline bug: the old CLI returned success for ERR+END.)
"""
from __future__ import annotations
from .errors import DeviceError, TransportError
from . import models

class SimulatedBackend:
    """Routes bus operations to local models. Used by tests and `simulate` CLI."""
    def __init__(self, spi_nor=None, i2c_eeprom=None, spi_eeprom=None,
                 microwire=None, ite=None):
        self.spi_nor = spi_nor
        self.i2c_eeprom = i2c_eeprom
        self.spi_eeprom = spi_eeprom
        self.microwire = microwire
        self.ite = ite
        self.uart_tx_log = bytearray()
        self.uart_rx_queue = bytearray()
        self.gpio = {}
        self.closed = False
    def prepare_target(self, voltage):
        # Models have no electrical controls, but implement the same workflow
        # hook as the physical serial backend.
        if voltage not in (1.8, 3.3):
            raise DeviceError(f"unsupported target voltage {voltage}")
    # SPI is shared: NOR model takes precedence unless caller selects EEPROM.
    def spi_transfer(self, write: bytes, read_len: int = 0, device: str = "nor") -> bytes:
        model = self.spi_eeprom if device == "eeprom" else self.spi_nor
        if model is None:
            raise DeviceError(f"simulated backend: no SPI {device} model attached")
        return model.spi_transfer(write, read_len)
    def i2c_write(self, addr, data): self._i2c().i2c_write(addr, data)
    def i2c_read(self, addr, length): return self._i2c().i2c_read(addr, length)
    def _i2c(self):
        if self.i2c_eeprom is None:
            raise DeviceError("simulated backend: no I2C EEPROM model attached")
        return self.i2c_eeprom
    def microwire_transfer(self, bits, read_bits=0):
        if self.microwire is None:
            raise DeviceError("simulated backend: no Microwire model attached")
        return self.microwire.transfer(bits, read_bits)
    def microwire_wait_ready(self, timeout_ms=20):
        if self.microwire is None:
            raise DeviceError("simulated backend: no Microwire model attached")
        self.microwire.wait_ready(timeout_ms)
    def cleanup(self):
        self.closed = True

def parse_response(lines):
    """lines -> (data dict, hex payload bytes). Raises on ERR / missing END."""
    data, payload, saw_end, error = {}, bytearray(), False, None
    for line in lines:
        line = line.strip()
        if line == "END":
            saw_end = True; break
        if line.startswith("ERR"):
            error = line
        elif line.startswith("DATA "):
            body = line[5:]
            if body.startswith("hex="):
                payload += bytes.fromhex(body[4:])
            elif "=" in body:
                k, v = body.split("=", 1); data[k] = v
        elif line.startswith("OK"):
            for token in line.split()[2:]:
                if "=" in token:
                    k, v = token.split("=", 1); data[k] = v
    if error:
        raise DeviceError(error)
    if not saw_end:
        raise TransportError("short response: END not received")
    return data, bytes(payload)

class SerialBackend:
    """ESP32 over USB serial. pyserial is imported lazily so offline
    simulation and tests never require it."""
    def __init__(self, port, baud=115200, timeout=5.0, serial_factory=None,
                 power_target=False):
        self.power_target = bool(power_target)
        if serial_factory is None:
            import serial  # noqa
            serial_factory = serial.Serial
        self.ser = serial_factory(port, baud, timeout=0.1)
        self.timeout = timeout
        self._unlocked_at = 0.0
        self._oe_enabled = False
        self._target_power_enabled = False
        self._voltage = None
        self._requested_voltage = None
        # Keep partial serial lines across reads. Once a response times out,
        # the protocol has no request IDs, so this connection cannot be safely
        # resynchronized; require reconnect rather than consuming a late reply.
        self._rx_buffer = bytearray()
        self._desynced = False
    def _ensure_session(self, voltage=None):
        import time
        if voltage is not None and voltage not in (1.8, 3.3):
            raise DeviceError(f"unsupported target voltage {voltage}")
        if voltage is not None:
            self._requested_voltage = voltage
        if self._requested_voltage is None:
            self._requested_voltage = 1.8  # fail-safe default for unprofiled raw access
        now = time.monotonic()
        state = {}
        if not self._unlocked_at or now - self._unlocked_at >= 60.0:
            self.command("unlock I-UNDERSTAND-DESTRUCTIVE")
            self._unlocked_at = now
            # Query actual interlock state after renewal: if firmware expired
            # the session, lock() has already de-energized and reset voltage.
            state, _ = self.command("status")
            self._oe_enabled = state.get("output_enable") == "1"
            self._target_power_enabled = state.get("target_power") == "1"
            try:
                self._voltage = float(state.get("target_voltage_select", ""))
            except (TypeError, ValueError):
                self._voltage = None
        wanted_voltage = self._requested_voltage
        if wanted_voltage is not None and wanted_voltage != self._voltage:
            if not state:
                state, _ = self.command("status")
                self._oe_enabled = state.get("output_enable") == "1"
                self._target_power_enabled = state.get("target_power") == "1"
                try:
                    self._voltage = float(state.get("target_voltage_select", ""))
                except (TypeError, ValueError):
                    self._voltage = None
            if state.get("target_power") == "1":
                raise DeviceError("turn target power off before changing voltage select")
            if self._oe_enabled:
                self.command("oe off")
                self._oe_enabled = False
            self.command(f"voltage {wanted_voltage:.1f}")
            self._voltage = wanted_voltage
        if self.power_target and not self._target_power_enabled:
            if self._oe_enabled:
                raise DeviceError("turn OE off before enabling target power")
            self.command("power on")
            self._target_power_enabled = True
        if not self._oe_enabled:
            sense, _ = self.command("sense")
            try:
                measured = float(sense["volts"])
            except (KeyError, TypeError, ValueError):
                raise DeviceError("target voltage sense unavailable; refusing to enable OE")
            if measured < 0.5 or abs(measured - self._requested_voltage) > 0.35:
                raise DeviceError(
                    f"target VCC sense {measured:.3f} V does not match selected "
                    f"{self._requested_voltage:.1f} V; check target power, wiring and calibration")
            self.command("oe on")
            self._oe_enabled = True
    def prepare_target(self, voltage):
        self._ensure_session(voltage)
    def command(self, text: str, timeout=None):
        import time
        if self._desynced:
            raise TransportError("serial protocol is desynchronized after a timeout; reconnect before issuing another command")
        self.ser.write((text + "\n").encode("ascii")); self.ser.flush()
        deadline = time.monotonic() + (timeout or self.timeout)
        lines = []
        while time.monotonic() < deadline:
            raw = self.ser.readline()
            if raw:
                self._rx_buffer.extend(raw)
                if len(self._rx_buffer) > 4096:
                    self._desynced = True
                    raise TransportError("serial response line buffer exceeded 4096 bytes; reconnect required")
                while b"\n" in self._rx_buffer:
                    raw_line, _, remainder = self._rx_buffer.partition(b"\n")
                    self._rx_buffer = bytearray(remainder)
                    line = raw_line.decode("utf-8", errors="replace").rstrip("\r")
                    lines.append(line)
                    if line.strip() == "END":
                        return parse_response(lines)
        self._desynced = True
        raise TransportError(f"serial response timed out waiting for END ({text!r}); reconnect required to avoid accepting a late response")
    def spi_transfer(self, write, read_len=0, device="nor"):
        self._ensure_session()
        _, payload = self.command(f"spi xfer {write.hex() or '-'} {read_len}")
        if len(payload) != read_len:
            raise TransportError(f"SPI short read: wanted {read_len}, got {len(payload)}")
        return payload
    def i2c_write(self, addr, data):
        self._ensure_session()
        self.command(f"i2c write {addr} {data.hex() or '-'}")
    def i2c_read(self, addr, length):
        self._ensure_session()
        _, payload = self.command(f"i2c read {addr} {length}")
        if len(payload) != length:
            raise TransportError(f"I2C short read: wanted {length}, got {len(payload)}")
        return payload
    def microwire_transfer(self, bits, read_bits=0):
        self._ensure_session()
        data, _ = self.command(f"mw xfer {bits} {read_bits}")
        return int(data.get("value", "0"), 0)
    def microwire_wait_ready(self, timeout_ms=20):
        self._ensure_session()
        self.command(f"mw ready {timeout_ms}")
    def unlock(self, phrase="I-UNDERSTAND-DESTRUCTIVE"):
        result = self.command(f"unlock {phrase}")
        self._unlocked_at = __import__("time").monotonic()
        self._oe_enabled = False
        return result
    def lock(self):
        return self.command("lock")
    def cleanup(self):
        try:
            self.command("lock", timeout=1.0)
            self.command("safe", timeout=1.0)
        except Exception:
            pass
        self._oe_enabled = False
        self._target_power_enabled = False
        self._unlocked_at = 0.0
        self.ser.close()
