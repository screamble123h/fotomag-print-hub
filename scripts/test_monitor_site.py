"""Offline tests of deployed-page HTTP and monitor bookkeeping."""
import contextlib
import builtins
import datetime as dt
import io
import json
from email.message import Message
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.parse import urlsplit

import monitor_site as monitor
from release_assets import asset_url
import static_verify as static
from static_test_support import Snapshot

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
        data = data.replace(b"connect-src 'none'", b"connect-src 'self'")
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
        self.directory = Path(temp.name).resolve()
        self.snapshot = Snapshot(self.directory)
        self.args = ["--log-dir", str(self.directory)]
        self.clock = dt.datetime(2026, 11, 28, 14, tzinfo=dt.timezone.utc)
        for context in (patch.object(monitor, "local_clock", return_value=(self.clock, "test")),
                        patch.object(monitor, "ROOT", self.snapshot.root),
                        patch.object(monitor, "read_url", side_effect=self.snapshot.monitor_read),
                        contextlib.redirect_stdout(io.StringIO())):
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)

    def latest(self):
        return json.loads((self.directory / "latest.json").read_text(encoding="utf-8"))

    def test_explicit_manifest_runs_without_importing_deployment_tools(self):
        payload = {"schema": 1, "source_commit": self.snapshot.expectation["commit"],
                   "public": self.snapshot.expectation["public"], "lan": self.snapshot.expectation["lan"]}
        manifest = self.directory / "reviewed-manifest.json"
        manifest.write_text(json.dumps(payload))
        original_import = builtins.__import__
        def guarded_import(name, *args, **kwargs):
            if name == "lan_release":
                raise AssertionError("Manifest-backed monitoring must not import deployment tools")
            return original_import(name, *args, **kwargs)
        with patch.object(builtins, "__import__", side_effect=guarded_import):
            self.assertEqual(monitor.main([*self.args, "--release-manifest", str(manifest)]), 0)
        self.assertEqual(self.latest()["expected_commit"], payload["source_commit"])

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
            return self.snapshot.monitor_read(url, *args)
        with patch.object(monitor, "read_url", side_effect=fetch):
            self.assertEqual(monitor.main([*self.args, "--lan", monitor.LAN_HEALTH]), 1)
        checks = {row["name"]: row["status"] for row in self.latest()["checks"]}
        self.assertEqual(checks["lan_receiver_health"], "healthy")
        self.assertEqual(checks["lan_order_page"], "unhealthy")

    def test_existing_command_adds_separate_public_and_lan_smart_checks(self):
        args = [*self.args, "--lan", monitor.LAN_HEALTH, "--receiver-status", monitor.RECEIVER_STATUS]
        with patch.object(monitor, "check_receiver", return_value={"age_seconds": 4}):
            self.assertEqual(monitor.main(args), 0)
        checks = {row["name"]: row["status"] for row in self.latest()["checks"]}
        self.assertEqual(len(checks), 10)
        self.assertTrue(all(status == "healthy" for status in checks.values()))
        for name in ("public_smart_order", "public_smart_confirmation", "lan_smart_order", "lan_smart_confirmation"):
            self.assertIn(name, checks)
        self.assertEqual(self.latest()["timezone"], "Europe/Samara")
        self.assertEqual([url for url in self.snapshot.requests if "/api/" in url], [monitor.LAN_HEALTH])
        self.assertLess(len(self.snapshot.requests), 160)
        self.assertFalse(any("/assets/mugs/" in url for url in self.snapshot.requests))

    def test_all_smart_404_are_separately_unhealthy_with_healthy_lan_health(self):
        self.snapshot.missing = {name for name in self.snapshot.public if name.startswith("assets/smart-order/")}
        self.assertEqual(monitor.main([*self.args, "--lan", monitor.LAN_HEALTH]), 1)
        checks = {row["name"]: row["status"] for row in self.latest()["checks"]}
        for name in ("public_smart_order", "public_smart_confirmation", "lan_smart_order", "lan_smart_confirmation"):
            self.assertEqual(checks[name], "unhealthy")
        for name in ("public_index", "public_mugs", "public_souvenirs", "lan_order_page", "lan_receiver_health"):
            self.assertEqual(checks[name], "healthy")

    def test_changed_expected_deployment_is_not_skipped_in_same_hour(self):
        self.assertEqual(monitor.main(self.args), 0)
        first = self.latest()
        name = "assets/smart-order/service-other.webp"
        original = (self.snapshot.root / name).read_bytes()
        (self.snapshot.root / name).write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        self.assertEqual(monitor.main(self.args), 1)
        self.assertNotEqual(first["config_key"], self.latest()["config_key"])
        self.assertEqual(len(next(self.directory.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()), 2)

    def test_explicit_private_manifest_is_supported_without_requesting_it(self):
        manifest = self.directory / "private-build-manifest.json"
        manifest.write_text(json.dumps({"schema": 1, "source_commit": "b" * 40,
                                        "public": self.snapshot.expectation["public"],
                                        "lan": self.snapshot.expectation["lan"]}), encoding="utf-8")
        with patch.object(monitor, "ROOT", self.directory / "unused-checkout"):
            self.assertEqual(monitor.main([*self.args, "--release-manifest", str(manifest)]), 0)
        self.assertFalse(any("manifest.json" in url for url in self.snapshot.requests))


class SmartPageMonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="fotomag-smart-monitor-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.snapshot = Snapshot(cls.temp.name)

    def setUp(self):
        self.snapshot.requests.clear()
        self.snapshot.missing.clear()
        self.snapshot.overrides.clear()
        context = patch.object(monitor, "read_url", side_effect=self.snapshot.monitor_read)
        context.start()
        self.addCleanup(context.stop)

    def test_each_critical_smart_dependency_404_fails_both_scopes(self):
        for base, flavor in ((static.PUBLIC_BASE, "public"), (static.LAN_BASE, "lan")):
            files = self.snapshot.expectation[flavor]
            for page in static.SMART_REQUIRED:
                for name in static.smart_roots(page, files):
                    with self.subTest(base=base, page=page, missing=name):
                        self.snapshot.missing = {(base, name)}
                        result = monitor.run_check("smart", flavor, lambda: monitor.check_smart_page(page, files, base))
                        self.assertEqual(result["status"], "unhealthy")
                        self.assertEqual(result["reason"], "http_error_404")

    def test_old_smart_html_or_dependency_cannot_report_healthy(self):
        for base, flavor in ((static.PUBLIC_BASE, "public"), (static.LAN_BASE, "lan")):
            files = self.snapshot.expectation[flavor]
            for page, name in ((static.SMART_INDEX, static.SMART_INDEX),
                               (static.SMART_RECEIVE, static.SMART_RECEIVE),
                               (static.SMART_INDEX, "assets/smart-order/ui.js"),
                               (static.SMART_RECEIVE, "assets/smart-order/receive.js")):
                with self.subTest(base=base, page=page, old=name):
                    body = self.snapshot.public[name]
                    self.snapshot.overrides = {(base, name): body[:-1] + bytes([body[-1] ^ 1])}
                    result = monitor.run_check("smart", flavor, lambda: monitor.check_smart_page(page, files, base))
                    self.assertEqual(result["status"], "unhealthy")
                    self.assertIn("byte_hash_mismatch", result["reason"])

    def test_missing_versioned_endpoint_fails_when_bare_resource_is_healthy(self):
        files = self.snapshot.expectation["public"]
        name = "assets/smart-order/model.js"
        self.snapshot.missing = {static.PUBLIC_BASE + name + "?v=" + files[name]["sha256"][:16]}
        result = monitor.run_check("smart", "public", lambda: monitor.check_smart_page(static.SMART_INDEX, files))
        self.assertEqual(result["status"], "unhealthy")
        self.assertEqual(result["reason"], "http_error_404")

    def test_unapproved_origins_and_non_static_api_paths_are_rejected(self):
        for url in ("https://example.invalid/index.html", static.LAN_BASE + "api/orders",
                    static.PUBLIC_BASE + "../other-project/file.js", static.PUBLIC_BASE + "assets/%2e%2e/file.js"):
            with self.subTest(url=url):
                self.assertFalse(monitor.approved_url(url, {url}))
        self.assertTrue(monitor.approved_url(monitor.LAN_HEALTH, {monitor.LAN_HEALTH}))

    def test_reviewed_production_manifest_still_checks_both_old_smart_pages(self):
        # Old profile metadata intentionally has no entry/helper/category art.
        # A first-page 404 must be unhealthy, not an incompatible-manifest error
        # or a skipped check. All other fixture pages remain healthy.
        payload = {"schema": 1, "source_commit": static.SMART_43_COMMIT}
        for flavor in ("public", "lan"):
            payload[flavor] = {name: dict(info) for name, info in self.snapshot.expectation[flavor].items()
                               if name not in static.SMART_POST_43 and not name.startswith("assets/smart-order/service-")}
            payload[flavor].update({name: dict(info) for name, info in static.SMART_43_PAGES.items()})
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory).resolve() / "production-manifest.json"
            manifest.write_text(json.dumps(payload))
            self.snapshot.missing = set(static.SMART_43_PAGES)
            output = io.StringIO()
            with contextlib.redirect_stdout(output), patch.object(monitor, "ROOT", self.snapshot.root), \
                    patch.object(monitor, "check_receiver", return_value={"age_seconds": 0}):
                result = monitor.main(["--log-dir", str(manifest.parent), "--release-manifest", str(manifest),
                                       "--lan", monitor.LAN_HEALTH, "--receiver-status", monitor.RECEIVER_STATUS])
            record = json.loads(output.getvalue())
            self.assertEqual(result, 1)
            self.assertEqual(record["expected_commit"], static.SMART_43_COMMIT)
            failures = [row for row in record["checks"] if row["status"] != "healthy"]
            self.assertEqual({row["name"] for row in failures}, {"public_smart_order", "public_smart_confirmation",
                                                                 "lan_smart_order", "lan_smart_confirmation"})
            self.assertTrue(all(row["reason"] == "http_error_404" for row in failures))
            self.assertEqual(len(record["checks"]), 10)


class TransientRecheckTests(unittest.TestCase):
    def setUp(self):
        token = monitor.RUN_BUDGET.set(static.Budget(max_requests=160, max_bytes=8 * 1024 * 1024, seconds=90))
        retry_token = monitor.RECHECKS_LEFT.set(2)
        self.addCleanup(monitor.RUN_BUDGET.reset, token)
        self.addCleanup(monitor.RECHECKS_LEFT.reset, retry_token)
        self.url = monitor.PUBLIC_BASE

    def test_timeout_recovers_and_preserves_original_failure(self):
        from unittest.mock import Mock
        action = Mock(side_effect=[monitor.CheckFailure("assets/mug-catalog.json:request_deadline_exceeded"),
                                   {"reason": "verified", "http_status": 200}])
        row = monitor.run_check("page", "public_site", action, self.url)
        self.assertEqual(row["status"], "healthy")
        self.assertEqual(row["attempts"], 2)
        self.assertTrue(row["first_reason"].endswith("request_deadline_exceeded"))
        self.assertEqual(action.call_count, 2)

    def test_persistent_failure_remains_unhealthy(self):
        from unittest.mock import Mock
        action = Mock(side_effect=monitor.CheckFailure("http_error_503"))
        row = monitor.run_check("page", "public_site", action, self.url)
        self.assertEqual(row["status"], "unhealthy")
        self.assertEqual(row["attempts"], 2)
        self.assertEqual(action.call_count, 2)

    def test_integrity_access_and_tls_failures_never_retried(self):
        from unittest.mock import Mock
        for reason in ("asset_byte_hash_mismatch:index.html", "http_error_403", "http_error_404",
                       "tls_verification_or_handshake_failed", "receiver_status_stale",
                       "verification_deadline_exceeded", "verification_request_limit"):
            with self.subTest(reason=reason):
                action = Mock(side_effect=monitor.CheckFailure(reason))
                self.assertEqual(monitor.run_check("page", "public_site", action, self.url)["status"], "unhealthy")
                action.assert_called_once()

    def test_budget_and_global_retry_cap(self):
        from unittest.mock import Mock
        for n in range(3):
            action = Mock(side_effect=monitor.CheckFailure("network_timeout"))
            monitor.run_check("page", "public_site", action, self.url)
            self.assertEqual(action.call_count, 2 if n < 2 else 1)
        monitor.RECHECKS_LEFT.set(2)
        with patch.object(monitor.RUN_BUDGET.get(), "remaining_seconds", return_value=2):
            action = Mock(side_effect=monitor.CheckFailure("network_timeout"))
            monitor.run_check("page", "public_site", action, self.url)
            action.assert_called_once()

    def test_local_status_never_retried(self):
        from unittest.mock import Mock
        action = Mock(side_effect=monitor.CheckFailure("network_timeout"))
        monitor.run_check("receiver", "local_status_file", action)
        action.assert_called_once()


class MonitorHTTPGuards(unittest.TestCase):
    def response(self, url, *, body=b"ok", length=None, final=None):
        response = MagicMock()
        response.__enter__.return_value = response
        response.url, response.status = final or url, 200
        response.headers = Message()
        response.headers["Content-Type"] = "text/html"
        if length is not None:
            response.headers["Content-Length"] = length
        response.read1.side_effect = [body, b""]
        opener = MagicMock()
        opener.open.return_value = response
        return opener, response

    def test_actual_reader_bounds_declared_and_streamed_response_bodies(self):
        url = monitor.PUBLIC_BASE + "index.html"
        for body, length in ((b"ok", "999"), (b"too large", None), (b"ok", "invalid")):
            opener, _ = self.response(url, body=body, length=length)
            with self.subTest(length=length), patch.object(monitor, "build_opener", return_value=opener):
                with self.assertRaisesRegex(monitor.CheckFailure, "body_limit"):
                    monitor.read_url(url, 2, {url}, "text/html")

    def test_reader_uses_same_strict_mime_policy_as_release_verifiers(self):
        cases = (("assets/app.js", "application/javascript", True), ("assets/app.js", "image/png", False),
                 ("assets/app.css", "text/plain", False), ("assets/data.json", "text/html", False),
                 ("assets/a.woff2", "application/octet-stream", True), ("assets/a.png", "text/plain", False),
                 ("index.html", None, False))
        for name, content_type, accepted in cases:
            url = monitor.PUBLIC_BASE + name
            opener, response = self.response(url)
            del response.headers["Content-Type"]
            if content_type is not None:
                response.headers["Content-Type"] = content_type
            with self.subTest(name=name, mime=content_type), patch.object(monitor, "build_opener", return_value=opener):
                if accepted:
                    self.assertEqual(monitor.read_url(url, 2, {url}, static.mime_type(name)), (b"ok", 200))
                else:
                    with self.assertRaisesRegex(monitor.CheckFailure, "unexpected_content_type"):
                        monitor.read_url(url, 2, {url}, static.mime_type(name))
                    response.read1.assert_not_called()

    def test_redirect_and_final_url_cannot_escape_exact_static_allowlist(self):
        url = monitor.PUBLIC_BASE + "index.html"
        for target in ("https://example.invalid/", static.LAN_BASE + "api/orders", monitor.PUBLIC_BASE + "mugs.html"):
            handler = monitor.RestrictedRedirect({url})
            with self.subTest(target=target), self.assertRaisesRegex(monitor.CheckFailure, "redirect_not_allowlisted"):
                handler.redirect_request(None, None, 302, "found", {}, target)
            opener, _ = self.response(url, final=target)
            with patch.object(monitor, "build_opener", return_value=opener):
                with self.assertRaisesRegex(monitor.CheckFailure, "final_url_not_allowlisted"):
                    monitor.read_url(url, 2, {url}, "text/html")

    def test_run_request_budget_prevents_another_http_call(self):
        url = monitor.PUBLIC_BASE + "index.html"
        opener, _ = self.response(url)
        token = monitor.RUN_BUDGET.set(static.Budget(max_requests=1))
        try:
            with patch.object(monitor, "build_opener", return_value=opener):
                self.assertEqual(monitor.read_url(url, 2, {url}, "text/html"), (b"ok", 200))
                with self.assertRaisesRegex(monitor.CheckFailure, "request_limit"):
                    monitor.read_url(url, 2, {url}, "text/html")
            opener.open.assert_called_once()
        finally:
            monitor.RUN_BUDGET.reset(token)

    def test_allowed_redirects_also_consume_request_budget(self):
        root, page = monitor.PUBLIC_BASE, monitor.PUBLIC_BASE + "index.html"
        budget = static.Budget(max_requests=2)
        budget.start_request()
        token = monitor.RUN_BUDGET.set(budget)
        try:
            handler = monitor.RestrictedRedirect({root, page}, time.monotonic() + 10)
            request = monitor.Request(root)
            request.timeout = 10
            following = handler.redirect_request(request, None, 302, "found", {}, page)
            self.assertEqual(following.full_url, page)
            self.assertEqual(budget.requests, 2)
            with self.assertRaisesRegex(monitor.CheckFailure, "request_limit"):
                handler.redirect_request(following, None, 302, "found", {}, root)
        finally:
            monitor.RUN_BUDGET.reset(token)

    def test_blocked_header_read_is_bounded_before_open_returns(self):
        # Windows certificate-store initialization is setup, not the simulated
        # header stall. Keep a real strict context but construct it beforehand.
        context = monitor.ssl.create_default_context()
        self.assertEqual(context.verify_mode, monitor.ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        url = monitor.PUBLIC_BASE + "index.html"
        opener, response = self.response(url)
        entered, unblock, finished = threading.Event(), threading.Event(), threading.Event()
        def slow_open(*args, **kwargs):
            entered.set()
            try:
                unblock.wait(1)
                return response
            finally:
                finished.set()
        opener.open.side_effect = slow_open
        token = monitor.REQUEST_TIMEOUT.set(0.05)
        try:
            with patch.object(monitor.ssl, "create_default_context", return_value=context), \
                    patch.object(monitor, "build_opener", return_value=opener):
                started = time.monotonic()
                try:
                    with self.assertRaisesRegex(monitor.CheckFailure, "deadline"):
                        monitor.read_url(url, 2, {url}, "text/html")
                    self.assertTrue(entered.is_set(), "The fixture must reach the blocked-header phase")
                    self.assertLess(time.monotonic() - started, 0.5)
                finally:
                    unblock.set()
                    if entered.is_set():
                        self.assertTrue(finished.wait(1))
        finally:
            monitor.REQUEST_TIMEOUT.reset(token)


if __name__ == "__main__":
    unittest.main()
