"""serprog (flashrom serial programmer protocol v1) device + test client.

Implemented opcodes follow the flashrom serprog specification: ACK=0x06,
NAK=0x15, little-endian multibyte values, 24-bit lengths, SYNCNOP -> NAK+ACK.
SPI bus type bit = 0x08. The same opcode table is implemented in firmware
(src/core/serprog.cpp); this Python device is the offline reference/test peer.
"""
from __future__ import annotations
from .errors import DeviceError

ACK, NAK = 0x06, 0x15
NOP, Q_IFACE, Q_CMDMAP, Q_PGMNAME, Q_SERBUF, Q_BUSTYPE = 0x00,0x01,0x02,0x03,0x04,0x05
Q_OPBUF, Q_WRNMAXLEN, Q_RDNMAXLEN = 0x07, 0x08, 0x11
O_INIT, O_WRITEB, O_WRITEN, O_DELAY, O_EXEC = 0x0B, 0x0C, 0x0D, 0x0E, 0x0F
R_BYTE, R_NBYTES = 0x09, 0x0A
SYNCNOP, S_BUSTYPE, O_SPIOP, S_SPI_FREQ, S_PIN_STATE, S_SPI_MODE = \
    0x10, 0x12, 0x13, 0x14, 0x15, 0x17
SUPPORTED = {NOP,Q_IFACE,Q_CMDMAP,Q_PGMNAME,Q_SERBUF,Q_BUSTYPE,Q_OPBUF,
             Q_WRNMAXLEN,Q_RDNMAXLEN,R_BYTE,R_NBYTES,O_INIT,O_WRITEB,O_WRITEN,
             O_DELAY,O_EXEC,SYNCNOP,S_BUSTYPE,O_SPIOP,S_SPI_FREQ,S_PIN_STATE,
             S_SPI_MODE}
MAX_XFER = 512
NAME = b"ESP32-REPAIR\x00\x00\x00\x00"

def cmdmap() -> bytes:
    out = bytearray(32)
    for cmd in SUPPORTED:
        out[cmd // 8] |= 1 << (cmd % 8)
    return bytes(out)

class SerprogDevice:
    """Feed bytes, get response bytes. spi_transfer(write, read_len)->bytes."""
    def __init__(self, spi_transfer, parallel=None):
        self.spi = spi_transfer
        self.parallel = parallel or {}     # addr -> byte, for R/O parallel ops
        self.buf = bytearray()
        self.opbuf = []
        self.pin_state = 0
        self.spi_freq = 1_000_000
        self.spi_mode = 0
    def feed(self, data: bytes) -> bytes:
        self.buf += data
        out = bytearray()
        while self.buf:
            consumed, response = self._step(bytes(self.buf))
            if consumed == 0:
                break
            del self.buf[:consumed]
            out += response
        return bytes(out)
    def _need(self, buf, n):
        return len(buf) >= n
    def _step(self, buf):
        cmd = buf[0]
        if cmd == SYNCNOP:
            return 1, bytes([NAK, ACK])
        if cmd == NOP:
            return 1, bytes([ACK])
        if cmd == Q_IFACE:
            return 1, bytes([ACK, 1, 0])
        if cmd == Q_CMDMAP:
            return 1, bytes([ACK]) + cmdmap()
        if cmd == Q_PGMNAME:
            return 1, bytes([ACK]) + NAME[:16]
        if cmd == Q_SERBUF:
            return 1, bytes([ACK]) + (4096).to_bytes(2, "little")
        if cmd == Q_BUSTYPE:
            return 1, bytes([ACK, 0x09])           # PARALLEL | SPI
        if cmd == Q_OPBUF:
            return 1, bytes([ACK]) + (4096).to_bytes(2, "little")
        if cmd in (Q_WRNMAXLEN, Q_RDNMAXLEN):
            return 1, bytes([ACK]) + MAX_XFER.to_bytes(3, "little")
        if cmd == S_BUSTYPE:
            if not self._need(buf, 2): return 0, b""
            return 2, bytes([ACK if buf[1] in (0x01, 0x08, 0x09) else NAK])
        if cmd == S_PIN_STATE:
            if not self._need(buf, 2): return 0, b""
            self.pin_state = buf[1]; return 2, bytes([ACK])
        if cmd == S_SPI_MODE:
            if not self._need(buf, 2): return 0, b""
            if buf[1] > 3: return 2, bytes([NAK])
            self.spi_mode = buf[1]; return 2, bytes([ACK])
        if cmd == S_SPI_FREQ:
            if not self._need(buf, 5): return 0, b""
            freq = int.from_bytes(buf[1:5], "little")
            if freq == 0: return 5, bytes([NAK])
            self.spi_freq = min(freq, 20_000_000)
            return 5, bytes([ACK]) + self.spi_freq.to_bytes(4, "little")
        if cmd == O_SPIOP:
            if not self._need(buf, 7): return 0, b""
            slen = int.from_bytes(buf[1:4], "little")
            rlen = int.from_bytes(buf[4:7], "little")
            if slen > MAX_XFER or rlen > MAX_XFER:
                # consume the announced payload before NAKing, or stream desyncs
                if not self._need(buf, 7 + slen): return 0, b""
                return 7 + slen, bytes([NAK])
            if not self._need(buf, 7 + slen): return 0, b""
            try:
                data = self.spi(bytes(buf[7:7+slen]), rlen)
            except Exception:
                return 7 + slen, bytes([NAK])
            if len(data) != rlen:
                return 7 + slen, bytes([NAK])
            return 7 + slen, bytes([ACK]) + data
        if cmd == R_BYTE:
            if not self._need(buf, 4): return 0, b""
            addr = int.from_bytes(buf[1:4], "little")
            return 4, bytes([ACK, self.parallel.get(addr, 0xFF)])
        if cmd == R_NBYTES:
            if not self._need(buf, 7): return 0, b""
            addr = int.from_bytes(buf[1:4], "little")
            n = int.from_bytes(buf[4:7], "little")
            if n > MAX_XFER: return 7, bytes([NAK])
            return 7, bytes([ACK]) + bytes(self.parallel.get(addr+i, 0xFF) for i in range(n))
        if cmd == O_INIT:
            self.opbuf = []; return 1, bytes([ACK])
        if cmd == O_WRITEB:
            if not self._need(buf, 5): return 0, b""
            self.opbuf.append(("writeb", int.from_bytes(buf[1:4], "little"), buf[4]))
            return 5, bytes([ACK])
        if cmd == O_WRITEN:
            if not self._need(buf, 7): return 0, b""
            n = int.from_bytes(buf[1:4], "little")
            addr = int.from_bytes(buf[4:7], "little")
            if not self._need(buf, 7 + n): return 0, b""
            self.opbuf.append(("writen", addr, bytes(buf[7:7+n])))
            return 7 + n, bytes([ACK])
        if cmd == O_DELAY:
            if not self._need(buf, 5): return 0, b""
            self.opbuf.append(("delay", int.from_bytes(buf[1:5], "little")))
            return 5, bytes([ACK])
        if cmd == O_EXEC:
            for op in self.opbuf:
                if op[0] == "writeb":
                    self.parallel[op[1]] = op[2]
                elif op[0] == "writen":
                    for i, b in enumerate(op[2]):
                        self.parallel[op[1]+i] = b
            self.opbuf = []
            return 1, bytes([ACK])
        return 1, bytes([NAK])

class SerprogClient:
    """Minimal client used to test the device (and a real firmware in serprog
    mode) the way flashrom would: sync, iface, cmdmap, SPI op."""
    def __init__(self, exchange):
        self.exchange = exchange      # bytes -> bytes
    def _cmd(self, data, expect=1):
        resp = self.exchange(data)
        if len(resp) < expect:
            raise DeviceError(f"serprog short response to 0x{data[0]:02X}")
        return resp
    def sync(self):
        resp = self._cmd(bytes([SYNCNOP]), 2)
        if resp[:2] != bytes([NAK, ACK]):
            raise DeviceError("serprog sync failed")
    def iface(self):
        resp = self._cmd(bytes([Q_IFACE]), 3)
        if resp[0] != ACK:
            raise DeviceError("serprog Q_IFACE NAK")
        return int.from_bytes(resp[1:3], "little")
    def spi_op(self, write: bytes, read_len: int) -> bytes:
        req = bytes([O_SPIOP]) + len(write).to_bytes(3, "little") \
            + read_len.to_bytes(3, "little") + write
        resp = self._cmd(req, 1 + read_len)
        if resp[0] != ACK:
            raise DeviceError("serprog O_SPIOP NAK")
        return resp[1:1+read_len]
