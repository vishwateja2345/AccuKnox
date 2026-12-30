"""Tests for the Wisecow server (stdlib unittest - no pip installs needed).

Run from the repo root:  python3 -m unittest discover -s tests -v
"""

import json
import random
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import wisecow  # noqa: E402


class TestRenderCowsay(unittest.TestCase):
    def test_single_line_bubble(self):
        art = wisecow.render_cowsay("Moo.")
        self.assertIn("< Moo. >", art)
        self.assertIn("(oo)", art)  # the cow is present

    def test_long_message_wraps(self):
        art = wisecow.render_cowsay("word " * 40)
        lines = art.splitlines()
        # bubble (border + wrapped lines + border) + 5 cow lines
        self.assertGreater(len(lines), 8)
        self.assertTrue(lines[1].startswith("/ "))
        self.assertTrue(any(line.startswith("\\ ") for line in lines))

    def test_pick_wisdom_is_deterministic_with_seed(self):
        a = wisecow.pick_wisdom(random.Random(42))
        b = wisecow.pick_wisdom(random.Random(42))
        self.assertEqual(a, b)
        self.assertIn(a, wisecow.WISDOM)

    def test_html_escapes_message(self):
        page = wisecow.render_html("<script>alert(1)</script>").decode()
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;", page)


class TestHttpEndpoints(unittest.TestCase):
    """Spin the real server on an ephemeral port and probe it over HTTP."""

    @classmethod
    def setUpClass(cls):
        cls.server = wisecow.make_server("127.0.0.1", 0)  # port 0 = free port
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}", timeout=5) as resp:
            return resp.status, resp.headers, resp.read().decode()

    def test_root_serves_html_cow(self):
        status, headers, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("(oo)", body)

    def test_wisdom_plain_text(self):
        status, headers, body = self._get("/wisdom")
        self.assertEqual(status, 200)
        self.assertIn("text/plain", headers["Content-Type"])
        self.assertIn("||----w", body)

    def test_healthz_and_readyz(self):
        for path, expected in (("/healthz", "ok"), ("/readyz", "ready")):
            status, _, body = self._get(path)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["status"], expected)

    def test_unknown_path_is_404_json(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/nope")
        self.assertEqual(ctx.exception.code, 404)

    def test_security_headers_present(self):
        _, headers, _ = self._get("/healthz")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["X-Frame-Options"], "DENY")


if __name__ == "__main__":
    unittest.main()
