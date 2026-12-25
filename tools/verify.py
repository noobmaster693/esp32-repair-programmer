#!/usr/bin/env python3
"""One documented verification command, runnable offline:

    python tools/verify.py              # host tests + native C++ + simulations
    python tools/verify.py --firmware   # + PlatformIO build if pio is installed
    python tools/verify.py --qemu       # + Espressif QEMU boot check if present

Anything not run is reported as SKIPPED with the reason, never as passed.
Exit status is nonzero if any executed check fails.
"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
results = []
STRICT_SKIPS = False

def run(name, argv, **kw):
    print(f"\n== {name}: {' '.join(argv)}")
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, **kw)
    print(proc.stdout[-4000:])
    if proc.stderr:
        print(proc.stderr[-4000:], file=sys.stderr)
    ok = proc.returncode == 0
    results.append({"check": name, "status": "pass" if ok else "FAIL"})
    return ok

def skip(name, reason, requested=False):
    failed = STRICT_SKIPS and requested
    status = "FAIL" if failed else "skipped"
    label = "FAIL (strict skip)" if failed else "SKIPPED"
    print(f"\n== {name}: {label} ({reason})")
    results.append({"check": name, "status": status, "reason": reason})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--firmware", action="store_true")
    ap.add_argument("--qemu", action="store_true")
    ap.add_argument("--strict", action="store_true",
                    help="treat skipped requested checks as failures")
    ap.add_argument("--report", default=os.path.join(ROOT, "verification-report.json"))
    args = ap.parse_args()
    global STRICT_SKIPS
    STRICT_SKIPS = args.strict
    py = sys.executable

    run("host unit tests", [py, "-m", "unittest", "discover", "-s", "tests", "-v"])
    # Load committed fixture files rather than maintaining divergent inline
    # snapshots. Validate their shape before handing them to the CLI.
    fixture_dir = os.path.join(ROOT, "fixtures", "us70")
    for fixture in ("no-endpoint.json", "controller-no-namespace.json",
                    "namespace-read-errors.json"):
        path = os.path.join(fixture_dir, fixture)
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
            required = {"lspci", "lsblk", "nvme_list", "dmesg", "expected"}
            if not isinstance(payload, dict) or not required.issubset(payload):
                raise ValueError("fixture must contain lspci, lsblk, nvme_list, dmesg and expected")
            argv = [py, "host/prog.py", "us70", "--lspci", payload["lspci"],
                    "--lsblk", payload["lsblk"], "--nvme-list", payload["nvme_list"],
                    "--dmesg", payload["dmesg"]]
            if payload.get("target_node"):
                argv += ["--target-node", payload["target_node"]]
            if payload.get("target_confirmed", False):
                argv.append("--confirm-target")
            proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
            actual = json.loads(proc.stdout).get("classification") if proc.returncode == 0 else None
            ok = proc.returncode == 0 and actual == payload["expected"]
            results.append({"check": "US70 fixture " + fixture,
                            "status": "pass" if ok else "FAIL",
                            "expected": payload["expected"], "actual": actual})
            if not ok:
                print(proc.stdout[-2000:], file=sys.stdout)
                print(proc.stderr[-2000:], file=sys.stderr)
        except (OSError, ValueError, TypeError) as exc:
            results.append({"check": "US70 fixture " + fixture, "status": "FAIL",
                            "reason": str(exc)})
    for kind in ("spi-nor", "i2c-eeprom", "spi-eeprom", "microwire", "ite", "serprog"):
        run(f"simulate {kind}", [py, "host/prog.py", "simulate", kind])
    run("profiles catalogue", [py, "host/prog.py", "profiles"])
    run("us70 no-endpoint fixture", [py, "host/prog.py", "us70",
        "--lspci", "00:1d.0 PCI bridge: Root Port", "--slot", "known-good M.2"])

    cxx = shutil.which("g++") or shutil.which("c++") or shutil.which("clang++")
    if cxx:
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, "test_logic")
            if run("native C++ compile", [cxx, "-std=c++17", "-I", "include",
                                          "test/native/test_logic.cpp", "-o", exe]):
                run("native C++ tests", [exe])
    else:
        skip("native C++ tests", "no host C++ compiler found", requested=True)

    if args.firmware or args.qemu:
        pio = shutil.which("pio") or shutil.which("platformio")
        if pio:
            run("PlatformIO firmware build", [pio, "run", "-e", "esp32dev"])
        else:
            skip("PlatformIO firmware build",
                 "pio not installed; install PlatformIO or use CI (.github/workflows/build.yml)",
                 requested=True)
    else:
        skip("PlatformIO firmware build", "not requested; pass --firmware")

    if args.qemu:
        qemu = shutil.which("qemu-system-xtensa")
        elf = os.path.join(ROOT, ".pio/build/esp32dev/firmware.elf")
        if qemu and os.path.exists(elf):
            # Espressif QEMU fork: boot the compiled firmware, send `status`.
            script = (
                "import subprocess,sys,time\n"
                f"p=subprocess.Popen([{qemu!r},'-nographic','-machine','esp32',"
                f"'-kernel',{elf!r}],stdin=subprocess.PIPE,stdout=subprocess.PIPE,"
                "stderr=subprocess.STDOUT,text=True)\n"
                "time.sleep(3); p.stdin.write('status\\n'); p.stdin.flush()\n"
                "time.sleep(2); p.kill(); out=p.stdout.read()\n"
                "print(out[-3000:]); sys.exit(0 if 'OK status' in out else 1)\n")
            run("Espressif QEMU boot + status", [py, "-c", script], timeout=60)
        else:
            skip("Espressif QEMU boot + status",
                 "qemu-system-xtensa (Espressif fork) and/or firmware.elf not present; "
                 "see docs/VERIFICATION.md", requested=True)
    else:
        skip("Espressif QEMU boot + status", "not requested; pass --qemu")

    failed = [r for r in results if r["status"] == "FAIL"]
    report = {"results": results,
              "summary": {"pass": sum(r["status"]=="pass" for r in results),
                          "skipped": sum(r["status"]=="skipped" for r in results),
                          "fail": len(failed)},
              "note": "Simulation/model evidence only; physical qualification is "
                      "recorded separately in docs/COMPATIBILITY.md"}
    with open(args.report, "w") as fh:
        json.dump(report, fh, indent=2)
    print(f"\n{json.dumps(report['summary'])}  report: {args.report}")
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
