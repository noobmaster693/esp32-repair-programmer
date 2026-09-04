#!/usr/bin/env python3
"""PC-side CLI for the ESP32 Repair Programmer Phase 1 firmware."""

from __future__ import annotations

import argparse
import sys
import time

import serial
from serial.tools import list_ports

DEFAULT_BAUD = 115200


def available_ports() -> list[str]:
    return [p.device for p in list_ports.comports()]


def choose_port(requested: str | None) -> str:
    if requested:
        return requested
    ports = available_ports()
    if not ports:
        raise SystemExit("No serial ports found. Connect the ESP32 or use --port.")
    if len(ports) > 1:
        joined = "\n  ".join(ports)
        raise SystemExit(f"Multiple serial ports found; choose one with --port:\n  {joined}")
    return ports[0]


def send_command(port: str, command: str, timeout: float = 3.0) -> int:
    with serial.Serial(port, DEFAULT_BAUD, timeout=0.10) as ser:
        time.sleep(0.15)
        ser.reset_input_buffer()
        ser.write((command + "\n").encode("ascii"))
        ser.flush()

        deadline = time.monotonic() + timeout
        saw_end = False
        while time.monotonic() < deadline:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            print(line)
            if line == "END":
                saw_end = True
                break

        if not saw_end:
            print("ERROR: timed out waiting for END", file=sys.stderr)
            return 2
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="prog", description="ESP32 repair programmer CLI")
    parser.add_argument("--port", help="Serial port, e.g. COM5 or /dev/ttyUSB0")
    sub = parser.add_subparsers(dest="action", required=True)

    sub.add_parser("ports", help="List serial ports")
    sub.add_parser("status", help="Read programmer status")
    sub.add_parser("version", help="Read firmware/protocol version")
    sub.add_parser("ite-probe", help="Run READ-ONLY ITE DBGR probe")

    raw = sub.add_parser("raw", help="Send one raw firmware command")
    raw.add_argument("command")

    args = parser.parse_args()

    if args.action == "ports":
        ports = available_ports()
        if not ports:
            print("No serial ports found")
        else:
            for port in ports:
                print(port)
        return 0

    port = choose_port(args.port)
    command = {
        "status": "status",
        "version": "version",
        "ite-probe": "ite probe",
        "raw": getattr(args, "command", ""),
    }[args.action]
    timeout = 5.0 if args.action == "ite-probe" else 3.0
    return send_command(port, command, timeout=timeout)


if __name__ == "__main__":
    raise SystemExit(main())
