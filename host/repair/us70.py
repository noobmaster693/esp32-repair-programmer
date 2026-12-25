"""Silicon Power US70 2 TB (Phison PS5016-E16) read-only diagnostic path.

Classification distinguishes the four states PROJECT_GOAL.md requires and
keeps unavailable inputs / ambiguous causes explicit. Nothing here writes
to the drive: format, sanitize and firmware update are separate operations
outside this collector.
"""
from __future__ import annotations
import csv, io, json, re
from dataclasses import dataclass, field, asdict

STATES = ("no_pcie_endpoint", "pcie_without_nvme_controller",
          "controller_without_namespace", "namespace_with_read_errors",
          "namespace_healthy_readonly", "insufficient_evidence")

@dataclass
class Us70Report:
    target: str = "Silicon Power US70 2TB (PS5016-E16-32)"
    slot: str = ""
    seller_symptom: str = ("Windows Disk Management saw the SSD but could not "
                           "create a volume (seller report; possible intermittent operation)")
    linux: dict = field(default_factory=dict)      # collector output
    meter: dict = field(default_factory=dict)      # manual entries
    captures: list = field(default_factory=list)   # ESP32 / scope imports
    missing_evidence: list = field(default_factory=list)
    classification: str = "insufficient_evidence"
    target_confirmed: bool = False
    target_node: str = ""
    next_steps: list = field(default_factory=list)
    def to_dict(self): return asdict(self)
    def to_json(self): return json.dumps(self.to_dict(), indent=2)

def classify(linux: dict, target_confirmed=False) -> str:
    if not linux or "pcie_endpoint" not in linux:
        return "insufficient_evidence"
    if not linux.get("pcie_endpoint"):
        return "no_pcie_endpoint" if (target_confirmed or linux.get("target_match")) else "insufficient_evidence"
    # A generic NVMe endpoint is not evidence that the observed device is a
    # US70. An explicit human confirmation is only sufficient when the target
    # is absent; present endpoints must positively identify as US70 / PS5016-E16.
    if (not linux.get("target_match") or not linux.get("target_node_valid")
            or not target_confirmed):
        return "insufficient_evidence"
    if not linux.get("nvme_controller"):
        return "pcie_without_nvme_controller"
    if not linux.get("namespace"):
        return "controller_without_namespace"
    if linux.get("read_errors"):
        return "namespace_with_read_errors"
    return "namespace_healthy_readonly"

NEXT_STEPS = {
    "no_pcie_endpoint": [
        "Record unpowered 3.3V input-to-ground resistance (multimeter) before powering again",
        "Compare 3.3V at the M.2 connector vs on-board; capture input voltage/current at startup",
        "Map and capture local rails/enables/power-good in order; confirm fast transients on a scope",
        "Only then check PERST#/CLKREQ# (confirmed points/levels) and reference clock with suitable instruments",
        "Look for E16 UART / external ROM only after power, reset and clock are checked; record pad function and voltage first",
    ],
    "pcie_without_nvme_controller": [
        "Capture root-port link status and kernel/AER logs across cold boots",
        "Check controller rails/reset/clock; look for receive-only boot UART if identified",
    ],
    "controller_without_namespace": [
        "Collect nvme id-ctrl and error log read-only; do not format/sanitize",
        "Consider controller firmware service only via a verified US70-compatible path",
    ],
    "namespace_with_read_errors": [
        "Prioritise a read-only image if data matters; collect SMART/error logs",
        "Verify stable detection across cold boots on a native M.2 host",
    ],
    "namespace_healthy_readonly": [
        "Verify 2TB namespace, health/error logs and non-destructive reads across cold boots",
    ],
    "insufficient_evidence": [
        "Identify the US70 by exact model and provide its matching /dev/nvmeXnY target node; do not aggregate other NVMe devices",
        "Run the Linux collector in the known-good slot and record meter entries",
    ],
}

def build_report(linux=None, meter=None, captures=None, slot="",
                 target_confirmed=False, target_node="") -> Us70Report:
    report = Us70Report(slot=slot, linux=linux or {}, meter=meter or {},
                        captures=captures or [], target_confirmed=target_confirmed,
                        target_node=target_node)
    report.classification = classify(report.linux, target_confirmed=target_confirmed)
    report.next_steps = list(NEXT_STEPS[report.classification])
    # Missing evidence stays explicit, per the goal file.
    if "resistance_3v3_ohm" not in report.meter:
        report.missing_evidence.append("unpowered 3.3V input-to-ground resistance")
    if "rail_measurements" not in report.meter:
        report.missing_evidence.append("input and local regulator rail measurements")
    if (report.linux.get("pcie_endpoint") and (
            not report.linux.get("target_match") or not report.linux.get("target_node_valid")
            or not report.target_confirmed)) or (
            not report.linux.get("pcie_endpoint") and
            not (report.target_confirmed or report.linux.get("target_match"))):
        report.missing_evidence.append(
            "positive US70/PS5016-E16 identification and an explicit matching NVMe target node (e.g. /dev/nvme0n1)")
    if not report.captures:
        report.missing_evidence.append("timestamped power/enable/reset capture")
    if report.classification == "no_pcie_endpoint":
        report.missing_evidence.append(
            "cause is unresolved: input power, local sequencing, reset/clock, "
            "controller boot, DRAM/NAND/BGA all remain possible")
    return report

# ---------------------------------------------------------- Linux collector
def parse_linux_snapshot(lspci: str, lsblk: str = "", nvme_list: str = "",
                         dmesg: str = "", target_node: str = "") -> dict:
    """Parse recorded output, restricting storage evidence to one chosen node."""
    valid_node = bool(re.fullmatch(r"(?:/dev/)?nvme\d+(?:n\d+)?", target_node.strip()))
    node = target_node.strip().removeprefix("/dev/") if valid_node else ""
    controller_name = re.match(r"nvme\d+", node).group(0) if node else ""
    model_re = re.compile(r"Silicon Power\s+US70|PS5016[- ]?E16", re.I)
    lspci_target_lines = [line for line in lspci.splitlines() if model_re.search(line)]
    storage_lines = (nvme_list + "\n" + lsblk).splitlines()
    node_lines = [line for line in storage_lines
                  if node and re.search(rf"\b{re.escape(node)}\b", line)]
    target_match = bool(lspci_target_lines or any(model_re.search(line) for line in node_lines))
    endpoint = bool(lspci_target_lines or any(model_re.search(line) for line in node_lines)
                    or re.search(r"Non-Volatile memory controller|NVMe|Phison|PS5016",
                                 lspci, re.I))
    # Controller/namespace/error evidence is scoped to the explicitly selected node.
    node_is_namespace = bool(re.fullmatch(r"nvme\d+n\d+", node))
    log_key = node if node_is_namespace else controller_name
    node_logs = "\n".join(line for line in dmesg.splitlines()
                           if log_key and log_key in line)
    controller = bool(controller_name and (
        re.search(rf"/dev/{controller_name}\b", nvme_list) or
        re.search(rf"\b{controller_name}:", node_logs, re.I)))
    namespace = bool(node_is_namespace and
                     re.search(rf"\b{re.escape(node)}\b", "\n".join(node_lines)))
    if namespace:
        controller = True
    read_errors = bool(re.search(r"I/O error|blk_update_request|nvme.*error|"
                                 r"critical warning|media.*error", node_logs, re.I)) and namespace
    capacity_tb = None
    m = re.search(r"(\d+(?:\.\d+)?)\s*TB", "\n".join(node_lines))
    if m: capacity_tb = float(m.group(1))
    bdf = None
    if lspci_target_lines:
        bm = re.search(r"\b(?:[0-9a-f]{4}:)?[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]\b",
                       lspci_target_lines[0], re.I)
        if bm: bdf = bm.group(0)
    aer_source = "\n".join(line for line in dmesg.splitlines()
                            if bdf and bdf.lower() in line.lower())
    return {"target_match": target_match, "target_node": target_node,
            "target_node_valid": valid_node, "pcie_endpoint": endpoint,
            "nvme_controller": controller, "namespace": namespace,
            "read_errors": bool(read_errors), "capacity_tb": capacity_tb,
            "aer_errors": len(re.findall(r"AER|PCIe Bus Error", aer_source))}

def collect_linux(runner, slot="", target_confirmed=False, target_node=""):
    """runner(argv)->str. Read-only commands only."""
    def safe(argv):
        try: return runner(argv)
        except Exception as exc: return f"<unavailable: {exc}>"
    linux = parse_linux_snapshot(
        safe(["lspci", "-nn"]), safe(["lsblk", "-o", "NAME,SIZE,TYPE,MODEL"]),
        safe(["nvme", "list"]), safe(["dmesg", "--level=err,warn"]),
        target_node=target_node)
    linux["commands"] = ["lspci -nn", "lsblk", "nvme list", "dmesg (err,warn)"]
    return build_report(linux=linux, slot=slot, target_confirmed=target_confirmed,
                        target_node=target_node)

# ---------------------------------------------------------- capture import
def import_capture_csv(text: str, source="scope"):
    """timestamp_us,channel,value[,note] rows -> timeline dicts."""
    events = []
    for row in csv.DictReader(io.StringIO(text)):
        events.append({"t_us": int(row["timestamp_us"]), "channel": row["channel"],
                       "value": row["value"], "note": row.get("note", ""),
                       "source": source})
    events.sort(key=lambda e: e["t_us"])
    return events

def analyse_rail_capture(events, rails=("3v3_in","vcc_core","vcc_dram","vcc_nand"),
                         collapse_ratio=0.85):
    """Flag missing / collapsing rails and reset-held from a capture.
    Expected voltages must be confirmed per point before interpretation;
    this only reports shape, not pass/fail against invented limits."""
    findings = []
    by_channel = {}
    for e in events:
        by_channel.setdefault(e["channel"], []).append(e)
    for rail in rails:
        rows = by_channel.get(rail, [])
        if not rows:
            findings.append({"rail": rail, "finding": "no_evidence"})
            continue
        values = [float(r["value"]) for r in rows]
        peak = max(values)
        if peak <= 0:
            findings.append({"rail": rail, "finding": "missing"})
        elif min(values[-max(1,len(values)//4):]) < peak * collapse_ratio and len(values) > 3:
            findings.append({"rail": rail, "finding": "collapsing", "peak": peak})
        else:
            findings.append({"rail": rail, "finding": "present", "peak": peak})
    reset = by_channel.get("PERST#", [])
    if reset and all(str(r["value"]) in ("0","0.0","low") for r in reset):
        findings.append({"rail": "PERST#", "finding": "reset_held_asserted"})
    return findings
