"""Tests for the four Problem 2 automation scripts."""

import sys
import tarfile
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import backup  # noqa: E402
import health_checker  # noqa: E402
import log_analyzer  # noqa: E402
import system_health  # noqa: E402

SAMPLE_LOG = """\
192.168.1.10 - - [31/Dec/2026:02:00:01 +0530] "GET / HTTP/1.1" 200 1234 "-" "Mozilla/5.0"
192.168.1.10 - - [31/Dec/2026:02:00:02 +0530] "GET /wisdom HTTP/1.1" 200 512 "-" "curl/8.0"
10.0.0.5 - - [31/Dec/2026:02:00:03 +0530] "GET /missing HTTP/1.1" 404 128 "-" "Mozilla/5.0"
10.0.0.5 - - [31/Dec/2026:02:00:04 +0530] "GET /also-missing HTTP/1.1" 404 128 "-" "Mozilla/5.0"
172.16.0.9 - - [31/Dec/2026:02:00:05 +0530] "GET / HTTP/1.1" 500 64 "-" "curl/8.0"
this line is not a log line at all
192.168.1.10 - - [31/Dec/2026:02:00:06 +0530] "GET /search?q=cow HTTP/1.1" 200 900 "-" "Mozilla/5.0"
"""


class TestLogAnalyzer(unittest.TestCase):
    def setUp(self):
        self.report = log_analyzer.build_report(
            log_analyzer.analyze(SAMPLE_LOG.splitlines()), top=10)

    def test_counts(self):
        self.assertEqual(self.report["total_requests"], 6)
        self.assertEqual(self.report["malformed_lines"], 1)
        self.assertEqual(self.report["not_found_404"], 2)
        self.assertEqual(self.report["server_errors_5xx"], 1)
        self.assertEqual(self.report["unique_ips"], 3)

    def test_top_pages_and_ips(self):
        self.assertEqual(self.report["most_requested_pages"][0], ("/", 2))
        self.assertEqual(self.report["top_ips"][0], ("192.168.1.10", 3))
        # query string stripped before aggregation
        paths = dict(self.report["most_requested_pages"])
        self.assertIn("/search", paths)

    def test_parse_line_rejects_garbage(self):
        self.assertIsNone(log_analyzer.parse_line("not a log line"))
        entry = log_analyzer.parse_line(SAMPLE_LOG.splitlines()[0])
        self.assertEqual(entry["status"], 200)
        self.assertEqual(entry["ip"], "192.168.1.10")


class TestBackup(unittest.TestCase):
    def test_backup_create_verify_and_prune(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "data"
            (source / "sub").mkdir(parents=True)
            (source / "a.txt").write_text("hello wisecow")
            (source / "sub" / "b.txt").write_text("nested file")
            dest = root / "backups"

            report = backup.run_backup(source, dest, keep=1)
            self.assertTrue(report["success"], report)
            archive = Path(report["archive"])
            self.assertTrue(archive.exists())
            self.assertEqual(backup.sha256_of(archive), report["sha256"])
            with tarfile.open(archive, "r:gz") as tar:
                names = tar.getnames()
            self.assertIn("data/a.txt", names)
            self.assertIn("data/sub/b.txt", names)

    def test_backup_missing_source_reports_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = backup.run_backup(Path(tmp) / "nope", Path(tmp) / "out")
            self.assertFalse(report["success"])
            self.assertIn("error", report)


class _OkHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        body = b'{"status": "ok"}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # keep test output clean
        pass


class TestHealthChecker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _OkHandler)
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}/healthz"
        threading.Thread(target=cls.server.serve_forever,
                         daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_healthy_endpoint(self):
        result = health_checker.check(self.url, retries=0,
                                      expect_text='"ok"')
        self.assertTrue(result.healthy)
        self.assertEqual(result.status, 200)

    def test_unreachable_endpoint_is_down(self):
        result = health_checker.check("http://127.0.0.1:1/healthz",
                                      timeout=1, retries=1, backoff=0.01)
        self.assertFalse(result.healthy)
        self.assertEqual(result.attempts, 2)

    def test_wrong_expected_text_is_down(self):
        result = health_checker.check(self.url, retries=0,
                                      expect_text="not-present")
        self.assertFalse(result.healthy)


class TestSystemHealth(unittest.TestCase):
    def test_threshold_alerts(self):
        metrics = {
            "cpu_percent": 95.0,
            "memory": {"percent": 50.0},
            "disk": {"percent": 91.0, "path": "/"},
        }
        alerts = system_health.check_thresholds(metrics, 90, 90, 90)
        self.assertEqual(len(alerts), 2)
        self.assertTrue(any("CPU" in a for a in alerts))
        self.assertTrue(any("Disk" in a for a in alerts))

    def test_healthy_metrics_no_alerts(self):
        metrics = {
            "cpu_percent": 10.0,
            "memory": {"percent": 40.0},
            "disk": {"percent": 55.0, "path": "/"},
        }
        self.assertEqual(
            system_health.check_thresholds(metrics, 90, 90, 90), [])

    def test_collect_returns_expected_shape(self):
        metrics = system_health.collect("/")
        self.assertIn("disk", metrics)
        self.assertGreater(metrics["disk"]["total_gb"], 0)


if __name__ == "__main__":
    unittest.main()
