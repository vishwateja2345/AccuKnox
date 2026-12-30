#!/usr/bin/env python3
"""
Problem 2.3 - Log file analyzer.

Parses web-server access logs in Apache/Nginx *combined* log format and
produces a summary report: total requests, status-code breakdown, number
of 404s, most-requested pages, top client IPs, top user agents and total
bytes served.  Malformed lines are counted and skipped, never fatal.

Exit codes: 0 = report produced, 1 = log file unreadable.

Examples:
    python3 scripts/log_analyzer.py /var/log/nginx/access.log
    python3 scripts/log_analyzer.py access.log --top 10 --json
    python3 scripts/log_analyzer.py access.log.gz        # gzip supported
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path

# Combined log format:
#   IP - user [time] "METHOD path HTTP/x" status bytes "referer" "agent"
LOG_RE = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] '
    r'"(?P<method>[A-Z]+) (?P<path>\S+)(?: HTTP/[\d.]+)?" '
    r'(?P<status>\d{3}) (?P<bytes>\d+|-)'
    r'(?: "[^"]*" "(?P<agent>[^"]*)")?'
)


def parse_line(line: str) -> dict | None:
    """Parse one combined-format line; return None if it doesn't match."""
    match = LOG_RE.match(line.strip())
    if not match:
        return None
    data = match.groupdict()
    data["status"] = int(data["status"])
    data["bytes"] = 0 if data["bytes"] == "-" else int(data["bytes"])
    return data


def analyze(lines) -> dict:
    """Aggregate an iterable of log lines into a report dict."""
    total = 0
    malformed = 0
    status_counts: Counter[int] = Counter()
    path_counts: Counter[str] = Counter()
    ip_counts: Counter[str] = Counter()
    agent_counts: Counter[str] = Counter()
    total_bytes = 0

    for line in lines:
        if not line.strip():
            continue
        entry = parse_line(line)
        if entry is None:
            malformed += 1
            continue
        total += 1
        status_counts[entry["status"]] += 1
        # Strip query strings so /search?q=a and /search?q=b aggregate.
        path_counts[entry["path"].split("?", 1)[0]] += 1
        ip_counts[entry["ip"]] += 1
        if entry.get("agent"):
            agent_counts[entry["agent"]] += 1
        total_bytes += entry["bytes"]

    return {
        "total_requests": total,
        "malformed_lines": malformed,
        "status_counts": dict(sorted(status_counts.items())),
        "not_found_404": status_counts.get(404, 0),
        "server_errors_5xx": sum(c for s, c in status_counts.items()
                                 if s >= 500),
        "total_bytes": total_bytes,
        "unique_ips": len(ip_counts),
        "_paths": path_counts,
        "_ips": ip_counts,
        "_agents": agent_counts,
    }


def build_report(stats: dict, top: int = 5) -> dict:
    """Turn raw counters into a JSON-serialisable report."""
    return {
        "total_requests": stats["total_requests"],
        "malformed_lines": stats["malformed_lines"],
        "status_counts": stats["status_counts"],
        "not_found_404": stats["not_found_404"],
        "server_errors_5xx": stats["server_errors_5xx"],
        "total_bytes": stats["total_bytes"],
        "unique_ips": stats["unique_ips"],
        "most_requested_pages": stats["_paths"].most_common(top),
        "top_ips": stats["_ips"].most_common(top),
        "top_user_agents": stats["_agents"].most_common(top),
    }


def format_report(report: dict) -> str:
    lines = [
        "Log analysis summary",
        f"  total requests:    {report['total_requests']}",
        f"  malformed lines:   {report['malformed_lines']}",
        f"  unique client IPs: {report['unique_ips']}",
        f"  bytes served:      {report['total_bytes']:,}",
        f"  404 Not Found:     {report['not_found_404']}",
        f"  5xx server errors: {report['server_errors_5xx']}",
        "  status codes:      " + ", ".join(
            f"{code}={count}"
            for code, count in report["status_counts"].items()),
        "  most requested pages:",
    ]
    lines += [f"    {count:>6}  {path}"
              for path, count in report["most_requested_pages"]] or ["    -"]
    lines.append("  top client IPs:")
    lines += [f"    {count:>6}  {ip}"
              for ip, count in report["top_ips"]] or ["    -"]
    lines.append("  top user agents:")
    lines += [f"    {count:>6}  {agent[:80]}"
              for agent, count in report["top_user_agents"]] or ["    -"]
    return "\n".join(lines)


def open_log(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return path.open(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("logfile", help="Access log to analyse (.log or .gz)")
    parser.add_argument("--top", type=int, default=5,
                        help="How many top pages/IPs/agents to show")
    parser.add_argument("--json", action="store_true",
                        help="Emit machine-readable JSON")
    args = parser.parse_args(argv)

    try:
        with open_log(Path(args.logfile)) as fh:
            report = build_report(analyze(fh), top=args.top)
    except OSError as exc:
        print(f"error: cannot read {args.logfile}: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2) if args.json
          else format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
