"""Boot/fault capture: common timeline, triggers, baud detection, sequences.

Firmware captures GPIO edges + UART bytes with microsecond timestamps;
this module is the host-side timeline/analysis and the offline model.
Passive I2C/SPI sniffing is bounded by ESP32 polling/interrupt rates and is
reported with its measured limits, never as a logic-analyser replacement.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import statistics

@dataclass
class Event:
    t_us: int
    kind: str            # gpio | uart | analog | marker | i2c | spi
    channel: str
    value: object = None
    note: str = ""

@dataclass
class Capture:
    events: list = field(default_factory=list)
    probe: str = ""
    calibration: str = ""
    def add(self, event: Event):
        self.events.append(event); self.events.sort(key=lambda e: e.t_us)
    def window(self, trigger_t_us, pre_us, post_us):
        return [e for e in self.events
                if trigger_t_us - pre_us <= e.t_us <= trigger_t_us + post_us]
    def find_trigger(self, channel, edge="rising"):
        prev = None
        for e in self.events:
            if e.kind == "gpio" and e.channel == channel:
                if prev is not None:
                    if edge == "rising" and prev == 0 and e.value == 1:
                        return e.t_us
                    if edge == "falling" and prev == 1 and e.value == 0:
                        return e.t_us
                prev = e.value
        return None
    def uart_text(self, channel="uart_rx"):
        return bytes(e.value for e in self.events
                     if e.kind == "uart" and e.channel == channel
                     and isinstance(e.value, int))
    def to_dict(self):
        return {"probe": self.probe, "calibration": self.calibration,
                "events": [vars(e) for e in self.events]}

STANDARD_BAUDS = [9600,19200,38400,57600,115200,230400,460800,921600,1500000,3000000]

def detect_baud(edge_times_us):
    """Estimate baud from shortest pulse widths (autobaud helper).
    Returns (baud, confidence) snapped to a standard rate, or (None, 0)."""
    if len(edge_times_us) < 4:
        return None, 0.0
    deltas = [b-a for a, b in zip(edge_times_us, edge_times_us[1:]) if b > a]
    if not deltas:
        return None, 0.0
    # shortest decile approximates one bit period
    deltas.sort()
    bit_us = statistics.median(deltas[:max(1, len(deltas)//10)])
    if bit_us <= 0:
        return None, 0.0
    raw = 1_000_000 / bit_us
    best = min(STANDARD_BAUDS, key=lambda b: abs(b-raw)/b)
    err = abs(best-raw)/best
    return (best, max(0.0, 1.0-err*4)) if err < 0.08 else (None, 0.0)

def decode_uart_8n1(samples, baud, sample_rate_hz):
    """Decode 8N1 from a 0/1 sample list (offline fixture / capture import)."""
    bit = sample_rate_hz / baud
    out, i, n = bytearray(), 0, len(samples)
    while i < n:
        if samples[i] == 0:                      # start bit
            centre = i + bit * 1.5
            value, ok = 0, True
            for b in range(8):
                idx = int(centre + b*bit)
                if idx >= n: ok = False; break
                if samples[idx]: value |= 1 << b
            stop = int(centre + 8*bit)
            if ok and stop < n and samples[stop] == 1:
                out.append(value); i = stop + 1; continue
        i += 1
    return bytes(out)

@dataclass
class SequenceStep:
    channel: str
    action: str          # drive_high | drive_low | release | wait_ms | sample
    value: int = 0
    note: str = ""

def validate_sequence(steps, allowed_channels, max_wait_ms=10000):
    """Configurable reset/boot sequences are validated before they can run:
    known channels only, bounded waits, and the sequence must end released."""
    errors = []
    for i, s in enumerate(steps):
        if s.channel not in allowed_channels:
            errors.append(f"step {i}: channel {s.channel!r} not allowed")
        if s.action == "wait_ms" and not (0 <= s.value <= max_wait_ms):
            errors.append(f"step {i}: wait {s.value} ms out of bounds")
        if s.action not in ("drive_high","drive_low","release","wait_ms","sample"):
            errors.append(f"step {i}: unknown action {s.action!r}")
    if steps and steps[-1].action != "release":
        errors.append("sequence must end with release (return pins to Hi-Z)")
    return errors

def run_sequence_model(steps, allowed_channels):
    errors = validate_sequence(steps, allowed_channels)
    if errors:
        raise ValueError("; ".join(errors))
    t, events = 0, []
    for s in steps:
        if s.action == "wait_ms":
            t += s.value * 1000
        else:
            events.append(Event(t, "gpio", s.channel,
                                {"drive_high":1,"drive_low":0,"release":None,
                                 "sample":None}[s.action], s.note))
    return Capture(events=events)
