#!/usr/bin/env python3
"""
Wisecow - a tiny "cow wisdom" web server.

Serves a short piece of wisdom inside an ASCII-art cow speech bubble over
HTTP.  This is an original, dependency-free reimplementation written for the
AccuKnox DevOps Trainee assignment: it uses only the Python standard library,
so the container image stays small and there is no supply chain to audit.

Endpoints
---------
GET /         HTML page with the wisdom rendered in a <pre> cowsay bubble.
GET /wisdom   Plain-text cowsay output (handy for curl / terminal demos).
GET /healthz  Liveness probe  -> 200 {"status": "ok"}
GET /readyz   Readiness probe -> 200 {"status": "ready"}

Configuration (environment)
---------------------------
PORT   Port to listen on            (default: 4499, the Wisecow port)
HOST   Interface to bind            (default: 0.0.0.0)
"""

from __future__ import annotations

import html
import json
import logging
import os
import random
import signal
import sys
import textwrap
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

# ---------------------------------------------------------------------------
# Wisdom quotes.
#
# Short, original one-liners written for this project in the spirit of the
# classic `fortune` program, with a DevOps flavour.  No third-party fortune
# database is bundled, which keeps licensing trivial.
# ---------------------------------------------------------------------------
WISDOM: list[str] = [
    "Automate the boring parts, then automate the automation checks.",
    "A backup you have never restored is just a rumour.",
    "Moo-ve fast, but roll back faster.",
    "If it is not in version control, it does not exist.",
    "Observability is just asking the system how it feels, politely.",
    "The best alert is the one that never fires because you fixed the cause.",
    "Small containers, small blast radius.",
    "TLS everywhere: even cows deserve privacy.",
    "Idempotency means saying it twice changes nothing. Idempotency means saying it twice changes nothing.",
    "Never deploy on Friday unless your rollback is boring.",
    "Health checks are promises; keep them cheap and honest.",
    "Logs are letters from your past self. Write them clearly.",
    "Least privilege: give the cow a field, not the whole farm.",
    "Measure first, optimise second, celebrate third.",
    "A green pipeline is a love language.",
    "Configuration is code that forgot to be tested.",
    "Graceful shutdown is good manners for servers.",
    "Reproducible builds make 'works on my machine' retire early.",
    "Every manual step is a future incident wearing a disguise.",
    "Pin your versions; surprise is for birthday parties.",
    "The network is reliable, said no on-call engineer ever.",
    "Document the runbook before you need the runbook.",
    "Cattle, not pets - and that includes this cow.",
    "Security is a feature, not a phase.",
    "When in doubt, add a readiness probe and breathe.",
    "Uptime is earned one boring, correct deploy at a time.",
]

COW = r"""
        \   ^__^
         \  (oo)\_______
            (__)\       )\/\
                ||----w |
                ||     ||
""".rstrip("\n")

logger = logging.getLogger("wisecow")


def render_cowsay(message: str, width: int = 42) -> str:
    """Render *message* inside a classic cowsay speech bubble.

    The bubble width adapts to the longest wrapped line so short quotes get
    a snug bubble and long ones wrap neatly.
    """
    lines = textwrap.wrap(message, width=width) or [""]
    inner = max(len(line) for line in lines)
    border = " " + "_" * (inner + 2)
    bottom = " " + "-" * (inner + 2)

    if len(lines) == 1:
        body = [f"< {lines[0].ljust(inner)} >"]
    else:
        body = [f"/ {lines[0].ljust(inner)} \\"]
        body += [f"| {line.ljust(inner)} |" for line in lines[1:-1]]
        body.append(f"\\ {lines[-1].ljust(inner)} /")

    return "\n".join([border, *body, bottom, COW])


def pick_wisdom(rng: random.Random | None = None) -> str:
    """Return one wisdom quote (injectable RNG keeps tests deterministic)."""
    return (rng or random).choice(WISDOM)


def render_html(message: str) -> bytes:
    """Render the landing page.  The quote is HTML-escaped before embedding."""
    art = html.escape(render_cowsay(message))
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Wisecow - cow wisdom server</title>
  <style>
    body {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
           background: #0f172a; color: #e2e8f0; margin: 0;
           min-height: 100vh; display: grid; place-items: center; }}
    main {{ text-align: center; padding: 2rem; }}
    h1 {{ font-size: 1.4rem; letter-spacing: .05em; }}
    pre {{ display: inline-block; text-align: left; background: #1e293b;
          padding: 1.5rem 2rem; border-radius: 12px; line-height: 1.35;
          box-shadow: 0 10px 30px rgba(0,0,0,.35); overflow-x: auto; }}
    footer {{ color: #94a3b8; font-size: .85rem; margin-top: 1rem; }}
    a {{ color: #7dd3fc; }}
  </style>
</head>
<body>
  <main>
    <h1>&#128004; Wisecow</h1>
    <pre>{art}</pre>
    <footer>Refresh for more wisdom &middot;
      <a href="/wisdom">plain text</a> &middot;
      <a href="/healthz">health</a></footer>
  </main>
</body>
</html>
"""
    return page.encode("utf-8")


class WisecowHandler(BaseHTTPRequestHandler):
    """HTTP request handler.  One instance per connection, run in a thread."""

    server_version = "Wisecow/1.0"
    # BaseHTTPRequestHandler's default protocol is HTTP/1.0, which closes the
    # connection after every response.  HTTP/1.1 + explicit Content-Length
    # gives keep-alive, which matters behind an ingress / load balancer.
    protocol_version = "HTTP/1.1"

    # -- helpers ---------------------------------------------------------
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        # Sensible hardening headers; TLS itself is terminated at the
        # ingress (see k8s/ingress.yaml), HSTS is set there as well.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"),
                   "application/json")

    # -- routing ---------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, render_html(pick_wisdom()),
                       "text/html; charset=utf-8")
        elif path == "/wisdom":
            text = render_cowsay(pick_wisdom()) + "\n"
            self._send(200, text.encode("utf-8"),
                       "text/plain; charset=utf-8")
        elif path == "/healthz":
            self._send_json(200, {"status": "ok", "service": "wisecow"})
        elif path == "/readyz":
            # The process is stateless and has no downstream dependencies,
            # so "ready" == "able to accept traffic".  Keeping the two
            # probes separate still lets Kubernetes drain us cleanly.
            self._send_json(200, {"status": "ready", "service": "wisecow"})
        else:
            self._send_json(404, {"error": "not found", "path": path})

    # HEAD is used by some load-balancer health checks.
    do_HEAD = do_GET

    def log_message(self, fmt: str, *args) -> None:  # noqa: A002
        """Route access logs through the structured logger."""
        logger.info("%s - %s", self.address_string(), fmt % args)


def make_server(host: str, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), WisecowHandler)
    server.daemon_threads = True  # don't block shutdown on idle keep-alives
    return server


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stdout,
    )
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "4499"))

    server = make_server(host, port)
    logger.info("wisecow listening on %s:%d", host, port)

    # Graceful shutdown: Kubernetes sends SIGTERM and waits
    # terminationGracePeriodSeconds before SIGKILL.  Handling SIGTERM lets
    # in-flight requests finish instead of being cut off mid-response.
    def _shutdown(signum, _frame):
        logger.info("received signal %s, shutting down gracefully", signum)
        # shutdown() must run from a different thread than serve_forever().
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
        logger.info("wisecow stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
