#!/usr/bin/env python3
"""
Problem 2.1 - System health monitoring.

Reports CPU, memory, disk and top-process usage and raises an alert
(console + optional log file) when any metric crosses a threshold.

Standard library only: CPU/memory come from /proc on Linux, disk from
shutil.disk_usage, processes from `ps`.  On non-Linux systems the /proc
metrics degrade gracefully to "n/a" instead of crashing.

Exit codes: 0 = healthy, 2 = threshold breached, 1 = error.

Examples:
    python3 scripts/system_health.py
    python3 scripts/system_health.py --cpu 80 --memory 85 --disk 90
    python3 scripts/system_health.py --json --log-file /tmp/health.log
    python3 scripts/system_health.py --watch 10        # repeat every 10s
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import time

logger = logging.getLogger("system_health")


# --------------------------------------------------------------------------
# Metric collectors (pure functions where possible, so tests can drive them)
# --------------------------------------------------------------------------
def cpu_percent(interval: float = 0.2) -> float | None:
    """CPU utilisation % measured over *interval* seconds via /proc/stat."""
    def _times() -> tuple[int, int] | None:
        try:
            with open("/proc/stat") as fh:
                parts = fh.readline().split()[1:]
            values = [int(p) for p in parts]
            idle = values[3] + (values[4] if len(values) > 4 else 0)
            return idle, sum(values)
        except (OSError, ValueError, IndexError):
            return None

    first = _times()
    if first is None:
        return None
    time.sleep(interval)
    second = _times()
    if second is None:
        return None
    idle_delta = second[0] - first[0]
    total_delta = second[1] - first[1]
    if total_delta <= 0:
        return 0.0
    return round(100.0 * (1 - idle_delta / total_delta), 1)


def memory_percent() -> dict | None:
    """Memory usage from /proc/meminfo (MemAvailable is the honest number)."""
    try:
        info: dict[str, int] = {}
        with open("/proc/meminfo") as fh:
            for line in fh:
                key, _, rest = line.partition(":")
                info[key.strip()] = int(rest.split()[0])  # kB
        total = info["MemTotal"]
        available = info.get("MemAvailable", info.get("MemFree", 0))
        used = total - available
        return {
            "total_mb": round(total / 1024),
            "used_mb": round(used / 1024),
            "percent": round(100.0 * used / total, 1) if total else 0.0,
        }
    except (OSError, KeyError, ValueError, IndexError):
        return None


def disk_percent(path: str = "/") -> dict:
    usage = shutil.disk_usage(path)
    return {
        "path": path,
        "total_gb": round(usage.total / 1e9, 1),
        "used_gb": round(usage.used / 1e9, 1),
        "percent": round(100.0 * usage.used / usage.total, 1),
    }


def top_processes(limit: int = 5) -> list[dict]:
    """Top processes by CPU using `ps` (available on Linux and macOS)."""
    try:
        out = subprocess.run(
            ["ps", "-eo", "pid,pcpu,pmem,comm", "--sort=-pcpu"],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout.splitlines()[1:limit + 1]
    except (OSError, subprocess.SubprocessError):
        return []
    processes = []
    for line in out:
        parts = line.split(None, 3)
        if len(parts) == 4:
            processes.append({
                "pid": int(parts[0]),
                "cpu_percent": float(parts[1]),
                "memory_percent": float(parts[2]),
                "command": parts[3],
            })
    return processes


def collect(path: str = "/") -> dict:
    return {
        "hostname": os.uname().nodename if hasattr(os, "uname") else "unknown",
        "cpu_percent": cpu_percent(),
        "memory": memory_percent(),
        "disk": disk_percent(path),
        "top_processes": top_processes(),
        "load_average": [round(x, 2) for x in os.getloadavg()]
        if hasattr(os, "getloadavg") else None,
    }


def check_thresholds(metrics: dict, cpu: float, memory: float,
                     disk: float) -> list[str]:
    """Return a list of human-readable alerts (empty == healthy)."""
    alerts = []
    if metrics["cpu_percent"] is not None and metrics["cpu_percent"] >= cpu:
        alerts.append(
            f"CPU {metrics['cpu_percent']}% >= threshold {cpu}%")
    if metrics["memory"] and metrics["memory"]["percent"] >= memory:
        alerts.append(
            f"Memory {metrics['memory']['percent']}% >= threshold {memory}%")
    if metrics["disk"]["percent"] >= disk:
        alerts.append(
            f"Disk {metrics['disk']['path']} "
            f"{metrics['disk']['percent']}% >= threshold {disk}%")
    return alerts


def format_report(metrics: dict, alerts: list[str]) -> str:
    mem = metrics["memory"] or {}
    lines = [
        f"System health - {metrics['hostname']}",
        f"  CPU:    {metrics['cpu_percent']}%"
        if metrics["cpu_percent"] is not None else "  CPU:    n/a",
        f"  Memory: {mem.get('percent', 'n/a')}% "
        f"({mem.get('used_mb', '?')}/{mem.get('total_mb', '?')} MB)",
        f"  Disk:   {metrics['disk']['percent']}% "
        f"({metrics['disk']['used_gb']}/{metrics['disk']['total_gb']} GB "
        f"on {metrics['disk']['path']})",
        f"  Load:   {metrics['load_average']}",
        "  Top processes (pid, cpu%, mem%, command):",
    ]
    lines += [
        f"    {p['pid']:>7}  {p['cpu_percent']:>5}%  "
        f"{p['memory_percent']:>5}%  {p['command']}"
        for p in metrics["top_processes"]
    ] or ["    (unavailable)"]
    if alerts:
        lines.append("  ALERTS:")
        lines += [f"    !! {a}" for a in alerts]
    else:
        lines.append("  Status: OK - all metrics within thresholds")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--cpu", type=float, default=90.0,
                        help="CPU alert threshold %% (default 90)")
    parser.add_argument("--memory", type=float, default=90.0,
                        help="Memory alert threshold %% (default 90)")
    parser.add_argument("--disk", type=float, default=90.0,
                        help="Disk alert threshold %% (default 90)")
    parser.add_argument("--path", default="/",
                        help="Filesystem path to check (default /)")
    parser.add_argument("--watch", type=int, metavar="SECONDS",
                        help="Repeat every N seconds (Ctrl+C to stop)")
    parser.add_argument("--json", action="store_true",
                        help="Emit machine-readable JSON")
    parser.add_argument("--log-file", help="Also append alerts to this file")
    args = parser.parse_args(argv)

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if args.log_file:
        handlers.append(logging.FileHandler(args.log_file))
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s",
                        handlers=handlers)

    while True:
        metrics = collect(args.path)
        alerts = check_thresholds(metrics, args.cpu, args.memory, args.disk)
        for alert in alerts:
            logger.warning("ALERT: %s", alert)
        if args.json:
            print(json.dumps({"metrics": metrics, "alerts": alerts},
                             indent=2))
        else:
            print(format_report(metrics, alerts))
        if not args.watch:
            return 2 if alerts else 0
        try:
            time.sleep(args.watch)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
