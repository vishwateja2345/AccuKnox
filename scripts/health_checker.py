#!/usr/bin/env python3
"""
Problem 2.4 - Application health checker.

Checks whether a web application is up by issuing an HTTP request and
verifying the status code (and optionally a substring of the body).
Supports retries with backoff, a watch mode for continuous monitoring,
and multiple URLs.  This is the same idea as a Kubernetes readiness probe,
usable from cron / CI / a laptop.

Exit codes: 0 = all targets healthy, 2 = at least one target down,
            1 = usage error.

Examples:
    python3 scripts/health_checker.py http://localhost:4499/healthz
    python3 scripts/health_checker.py https://example.com --expect-text ok
    python3 scripts/health_checker.py http://a/health http://b/health \\
        --retries 3 --timeout 5
    python3 scripts/health_checker.py http://localhost:4499 --watch 30
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

logger = logging.getLogger("health_checker")


@dataclass
class HealthResult:
    url: str
    healthy: bool
    status: int | None
    latency_ms: float | None
    attempts: int
    detail: str

    def line(self) -> str:
        state = "UP  " if self.healthy else "DOWN"
        latency = f"{self.latency_ms:.0f}ms" if self.latency_ms else "-"
        return (f"[{state}] {self.url}  status={self.status}  "
                f"latency={latency}  attempts={self.attempts}  {self.detail}")


def check_once(url: str, timeout: float, expect_status: int,
               expect_text: str | None) -> tuple[bool, int | None, str]:
    """Single probe.  Returns (healthy, http_status, detail)."""
    request = urllib.request.Request(
        url, headers={"User-Agent": "wisecow-health-checker/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            body = response.read(65536).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        # A 4xx/5xx still proves the server is reachable - report the code.
        return exc.code == expect_status, exc.code, f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, None, f"unreachable: {exc.reason if hasattr(exc, 'reason') else exc}"

    if status != expect_status:
        return False, status, f"expected HTTP {expect_status}"
    if expect_text and expect_text not in body:
        return False, status, f"body missing expected text {expect_text!r}"
    return True, status, "ok"


def check(url: str, timeout: float = 5.0, retries: int = 0,
          expect_status: int = 200, expect_text: str | None = None,
          backoff: float = 1.0) -> HealthResult:
    """Probe *url*, retrying transient failures with exponential backoff."""
    attempts = 0
    healthy, status, detail = False, None, "not attempted"
    started = time.monotonic()
    while attempts <= retries:
        attempts += 1
        attempt_start = time.monotonic()
        healthy, status, detail = check_once(
            url, timeout, expect_status, expect_text)
        latency_ms = (time.monotonic() - attempt_start) * 1000
        if healthy:
            return HealthResult(url, True, status, latency_ms,
                                attempts, detail)
        if attempts <= retries:
            delay = backoff * (2 ** (attempts - 1))
            logger.warning("%s attempt %d failed (%s), retrying in %.1fs",
                           url, attempts, detail, delay)
            time.sleep(delay)
    _ = started  # total wall time is implicit in attempts/latency
    return HealthResult(url, False, status, latency_ms, attempts, detail)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("urls", nargs="+", help="URL(s) to check")
    parser.add_argument("--timeout", type=float, default=5.0,
                        help="Per-request timeout seconds (default 5)")
    parser.add_argument("--retries", type=int, default=2,
                        help="Retries per URL before declaring DOWN")
    parser.add_argument("--expect-status", type=int, default=200,
                        help="Expected HTTP status (default 200)")
    parser.add_argument("--expect-text",
                        help="Substring that must appear in the body")
    parser.add_argument("--watch", type=int, metavar="SECONDS",
                        help="Repeat checks every N seconds (Ctrl+C stops)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stderr)

    while True:
        results = [check(url, timeout=args.timeout, retries=args.retries,
                         expect_status=args.expect_status,
                         expect_text=args.expect_text)
                   for url in args.urls]
        for result in results:
            print(result.line(), flush=True)
        all_healthy = all(r.healthy for r in results)
        if not args.watch:
            return 0 if all_healthy else 2
        try:
            time.sleep(args.watch)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
