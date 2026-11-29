"""Offline tests of deployed-page HTTP and monitor bookkeeping."""
import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit

import monitor_site as monitor
from release_assets import asset_url

ROOT = Path(__file__).resolve().parents[1]


def local_response(url, limit, allowed, expected):
    assert monitor.approved_url(url, allowed)
    suffix = urlsplit(url).path.removeprefix("/fotomag-print-hub/").lstrip("/")
    if suffix == "api/health":
        return b'{"accepting_uploads":true}', 200
    data = (ROOT / (suffix or "index.html")).read_bytes()
    if url.startswith(monitor.LAN_HEALTH.split("api/")[0]) and not suffix:
        data = data.replace(b'<meta content="" name="fotomag-upload-api"', b'<meta content="' +
                            monitor.LAN_HEALTH[:-len("/api/health")].encode() + b'" name="fotomag-upload-api"')
    assert len(data) <= limit
    return data, 200


class PublicPageMonitorTests(unittest.TestCase):
    def test_current_pages_keep_monitor_contract(self):
        for name, suffix, ids, script in monitor.PAGES:
            with self.subTest(page=name), patch.object(monitor, "read_url", side_effect=local_response):
                self.assertGreater(monitor.check_page(suffix, ids, script)["resources"], 1)

    def test_missing_or_wrong_script_is_still_unhealthy(self):
        _, suffix, ids, script = monitor.PAGES[0]
        actual = asset_url(ROOT, script)
        body = (ROOT / "index.html").read_text(encoding="utf-8")
        for wrong in ("", "https://example.invalid/" + script, script + "?wrong=1128b"):
            with self.subTest(script=wrong), patch.object(monitor, "read_url", return_value=(body.replace(actual, wrong).encode(), 200)):
                with self.assertRaisesRegex(monitor.CheckFailure, "required_asset_reference_missing"):
                    monitor.check_page(suffix, ids, script)

    def test_missing_required_remote_content_fails_after_good_html(self):
        for path in ("assets/direct-upload.js", "assets/upload-preview.js", "assets/upload-preview.css",
                     "assets/home-v5.css", "assets/mug-catalog.json"):
            def fetch(url, *args):
                if urlsplit(url).path.endswith(path):
                    raise HTTPError(url, 404, "Not found", {}, None)
                return local_response(url, *args)

            _, suffix, ids, script = monitor.PAGES[2 if path.endswith("json") else 0]
            with self.subTest(path=path), patch.object(monitor, "read_url", side_effect=fetch):
                with self.assertRaisesRegex(monitor.CheckFailure, "http_error_404"):
                    monitor.check_page(suffix, ids, script)

    def test_remote_bytes_must_match_versioned_resource(self):
        def fetch(url, *args):
            if urlsplit(url).path.endswith("home-v5.css"):
                return b"wrong bytes", 200
            return local_response(url, *args)
        _, suffix, ids, script = monitor.PAGES[0]
        with patch.object(monitor, "read_url", side_effect=fetch):
            with self.assertRaisesRegex(monitor.CheckFailure, "version_mismatch"):
                monitor.check_page(suffix, ids, script)

    def test_missing_helper_reference_or_worker_fails_with_healthy_html(self):
        _, suffix, ids, script = monitor.PAGES[0]
        fake = b"// neutral client script"
        version = monitor.hashlib.sha256(fake).hexdigest()[:16]
        raw = (ROOT / "index.html").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as directory:
            local_root = Path(directory)
            (local_root / "assets").mkdir()
            for path in monitor.AUX_SCRIPTS:
                (local_root / path).write_bytes(fake)
            for missing in (*monitor.AUX_SCRIPTS, "sw.js", "all_helper_references"):
                with self.subTest(missing=missing):
                    # Strip any helper markup already shipped; inject deterministic neutral links.
                    markup = monitor.re.sub(r'<script[^>]*src="assets/(?:order-session|client-tools|print-options)\.js[^"]*"[^>]*></script>', "", raw)
                    for path in monitor.AUX_SCRIPTS:
                        if missing != "all_helper_references":
                            markup += f'<script src="{path}?v={version}"></script>'
                    def fetch(url, *args):
                        if url == monitor.PUBLIC_BASE:
                            return markup.encode(), 200
                        path = urlsplit(url).path.removeprefix("/fotomag-print-hub/")
                        if path == missing:
                            raise HTTPError(url, 404, "Not found", {}, None)
                        if path in (*monitor.AUX_SCRIPTS, "sw.js"):
                            return fake, 200
                        return local_response(url, *args)
                    with patch.object(monitor, "ROOT", local_root), patch.object(monitor, "read_url", side_effect=fetch):
                        with self.assertRaises(monitor.CheckFailure):
                            monitor.check_page(suffix, ids, script)


class HourlyLogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.args = ["--log-dir", str(self.directory)]
        self.clock = dt.datetime(2026, 11, 28, 14, tzinfo=dt.timezone.utc)
        for context in (patch.object(monitor, "local_clock", return_value=(self.clock, "test")),
                        patch.object(monitor, "read_url", side_effect=local_response),
                        contextlib.redirect_stdout(io.StringIO())):
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)

    def latest(self):
        return json.loads((self.directory / "latest.json").read_text(encoding="utf-8"))

    def test_full_after_public_only_same_hour_runs_requested_checks(self):
        self.assertEqual(monitor.main(self.args), 0)
        first = self.latest()
        with patch.object(monitor, "check_receiver", return_value={"age_seconds": 4}) as receiver:
            full = [*self.args, "--lan", monitor.LAN_HEALTH, "--receiver-status", monitor.RECEIVER_STATUS]
            self.assertEqual(monitor.main(full), 0)
            self.assertNotEqual(first["config_key"], self.latest()["config_key"])
            self.assertIn("lan_order_page", [c["name"] for c in self.latest()["checks"]])
            self.assertEqual(monitor.main(full), 0)
            receiver.assert_called_once()

    def test_failure_to_publish_latest_repaired_from_journal_on_repeat(self):
        self.assertEqual(monitor.main(self.args), 0)
        def fail_lan(*args):
            raise monitor.CheckFailure("controlled_lan_failure")
        full = [*self.args, "--lan", monitor.LAN_HEALTH]
        with patch.object(monitor, "check_lan", side_effect=fail_lan), patch.object(monitor.os, "replace", side_effect=PermissionError):
            self.assertEqual(monitor.main(full), 2)
        self.assertFalse((self.directory / "latest.json").exists())
        with patch.object(monitor, "check_lan") as lan:
            self.assertEqual(monitor.main(full), 1)
            lan.assert_not_called()
        self.assertEqual(self.latest()["overall"], "unhealthy")
        self.assertEqual(self.latest()["checked_at"], self.clock.isoformat(timespec="seconds"))
        self.assertEqual(len(next(self.directory.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()), 2)

    def test_lan_html_404_despite_good_health(self):
        def fetch(url, *args):
            if url == monitor.LAN_HEALTH[:-len("api/health")]:
                raise HTTPError(url, 404, "Not found", {}, None)
            return local_response(url, *args)
        with patch.object(monitor, "read_url", side_effect=fetch):
            self.assertEqual(monitor.main([*self.args, "--lan", monitor.LAN_HEALTH]), 1)
        checks = {row["name"]: row["status"] for row in self.latest()["checks"]}
        self.assertEqual(checks["lan_receiver_health"], "healthy")
        self.assertEqual(checks["lan_order_page"], "unhealthy")


if __name__ == "__main__":
    unittest.main()
