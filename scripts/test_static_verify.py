"""Offline tests of the real static graph, public checker and network guards."""
import contextlib
import io
import inspect
import json
from pathlib import Path
import ssl
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request

import static_verify as verify
import http_deadline
import lan_release
from static_test_support import Snapshot


def inventory(contents):
    return {name: {"size": len(body), "sha256": verify.sha256(body)} for name, body in contents.items()}


class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="fotomag-static-graph-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.snapshot = Snapshot(cls.temp.name)

    def setUp(self):
        self.snapshot.requests.clear()
        self.snapshot.missing.clear()
        self.snapshot.overrides.clear()

    def test_healthy_public_inventory_and_nested_versioned_dependencies(self):
        result = verify.verify_public(self.snapshot.expectation, fetch=self.snapshot.fetch)
        self.assertGreaterEqual(result["resources"], len(self.snapshot.public))
        self.assertLess(result["resources"], 300)
        for filename in ("index.html", "receive.html", "base.css", "model.js", "ui.js", "receive.js"):
            self.assertTrue(any("/assets/smart-order/" + filename in url for url in self.snapshot.requests), filename)
        self.assertTrue(any("/assets/smart-order/model.js?v=" in url for url in self.snapshot.requests))
        self.assertTrue(any("/assets/print-options.js?v=" in url for url in self.snapshot.requests))
        self.assertFalse(any("/api/" in url or "manifest.json" in url or "Caddyfile" in url for url in self.snapshot.requests))

    def test_fixture_is_canonical_without_relaxing_runtime_path_guards(self):
        self.assertEqual(self.snapshot.root, self.snapshot.root.resolve())
        listing = self.snapshot.root / "scripts/public_release_files.txt"
        self.assertEqual(verify.checked_local(listing), listing)
        with patch.object(verify.os.path, "realpath", return_value=str(listing.parent / "redirected.txt")):
            with self.assertRaisesRegex(verify.StaticConfigError, "not_regular"):
                verify.checked_local(listing)
        with patch.object(Path, "lstat", return_value=SimpleNamespace(st_file_attributes=0x400)):
            with self.assertRaisesRegex(verify.StaticConfigError, "not_regular"):
                verify.checked_local(listing)

    def test_every_critical_smart_resource_404_fails_actual_public_checker(self):
        critical = set().union(*(verify.smart_roots(page, self.snapshot.expectation["public"])
                                for page in verify.SMART_REQUIRED))
        for name in sorted(critical):
            with self.subTest(name=name):
                self.snapshot.missing = {name}
                with self.assertRaises(HTTPError):
                    verify.verify_public(self.snapshot.expectation, fetch=self.snapshot.fetch)

    def test_old_html_or_dependency_bytes_fail_even_at_unversioned_url(self):
        for name in (verify.SMART_INDEX, verify.SMART_RECEIVE, "assets/smart-order/model.js", "assets/smart-order/base.css"):
            with self.subTest(name=name):
                original = self.snapshot.public[name]
                self.snapshot.overrides = {name: original[:-1] + bytes([original[-1] ^ 1])}
                with self.assertRaisesRegex(verify.StaticError, "byte_hash_mismatch"):
                    verify.verify_public(self.snapshot.expectation, fetch=self.snapshot.fetch)

    def test_private_built_manifest_and_public_cli_share_exact_expectation(self):
        manifest = self.snapshot.root.parent / "manifest.json"
        payload = {"schema": 1, "source_commit": "b" * 40,
                   **{flavor: {name: {"bytes": info["size"], "sha256": info["sha256"]}
                               for name, info in self.snapshot.expectation[flavor].items()}
                      for flavor in ("public", "lan")}}
        manifest.write_text(json.dumps(payload), encoding="utf-8")
        loaded = verify.load_manifest(manifest, "b" * 40)
        self.assertEqual(loaded, self.snapshot.expectation)
        with self.assertRaisesRegex(verify.StaticConfigError, "commit_mismatch"):
            verify.load_manifest(manifest, "c" * 40)
        output = io.StringIO()
        with patch.object(verify, "fetch_https", side_effect=self.snapshot.fetch), contextlib.redirect_stdout(output):
            self.assertEqual(verify.main(["--manifest", str(manifest), "--commit", "b" * 40]), 0)
        self.assertEqual(json.loads(output.getvalue())["status"], "verified")
        self.assertNotIn(str(manifest), output.getvalue())


class DependencySafetyTests(unittest.TestCase):
    def graph(self, html, extra=None, **options):
        contents = {"assets/pages/index.html": html, **(extra or {})}
        files = inventory(contents)
        calls = []
        def fetch(url, limit, timeout):
            calls.append(url)
            return contents[url[len(verify.PUBLIC_BASE):].split("?")[0]]
        return lambda: verify.verify_graph(verify.PUBLIC_BASE, files, ["assets/pages/index.html"], fetch=fetch, **options), calls

    def test_relative_modules_css_imports_and_fetch_use_correct_context(self):
        contents = {
            "assets/pages/index.html": b'<script src="js/main.js"></script><link rel="stylesheet" href="css/main.css">',
            "assets/pages/js/main.js": b"import './child.js'; fetch('../catalog.json'); new URL('./child.js', import.meta.url);",
            "assets/pages/js/child.js": b"// neutral module",
            "assets/catalog.json": b"{}",
            "assets/pages/css/main.css": b'@import "nested.css"; body {background:url("../../../assets/icon.svg#x")}',
            "assets/pages/css/nested.css": b"body {}",
            "assets/icon.svg": b"<svg/>"}
        action, calls = self.graph(contents.pop("assets/pages/index.html"), contents)
        self.assertEqual(action()["resources"], 7)
        self.assertEqual(len(calls), len(set(calls)))

    def test_external_encoded_traversal_private_and_unknown_refs_never_requested(self):
        references = ("https://example.invalid/assets/file.js", "//example.invalid/file.js",
                      "https://user@" + verify.PUBLIC_BASE.removeprefix("https://") + "assets/file.js",
                      "../../../private.js", "%2e%2e/private.js", "..\\private.js",
                      "/other-project/file.js", "../../bundle-manifest.json", "../../api/health",
                      "missing.js", "../file.js?key=secret", "../file.js?v=0000000000000000")
        for reference in references:
            action, calls = self.graph(('<script src="' + reference + '"></script>').encode(), {"assets/file.js": b"ok"})
            with self.subTest(reference=reference), self.assertRaises(verify.StaticError):
                action()
            self.assertEqual(calls, [verify.PUBLIC_BASE + "assets/pages/index.html"])

    def test_stale_version_fails_when_expected_html_itself_matches(self):
        action, calls = self.graph(b'<script src="../file.js?v=0000000000000000"></script>', {"assets/file.js": b"ok"})
        with self.assertRaisesRegex(verify.StaticError, "version_mismatch"):
            action()
        self.assertEqual(len(calls), 1)

    def test_request_byte_and_absolute_deadline_budgets_fail_closed(self):
        for budget, reason in ((verify.Budget(max_requests=1), "request_limit"),
                               (verify.Budget(max_bytes=1), "byte_limit")):
            action, _ = self.graph(b'<script src="../file.js"></script>', {"assets/file.js": b"ok"}, budget=budget)
            with self.subTest(reason=reason), self.assertRaisesRegex(verify.StaticError, reason):
                action()
        budget = verify.Budget()
        budget.deadline = 0
        action, calls = self.graph(b"<html></html>", budget=budget)
        with self.assertRaisesRegex(verify.StaticError, "deadline"):
            action()
        self.assertEqual(calls, [])

    def test_catalog_images_and_arbitrary_program_strings_are_not_followed(self):
        action, calls = self.graph(b'<script src="../file.js"></script>', {
            "assets/file.js": b"const sample='https://example.invalid/private.js'; fetch('../catalog.json');",
            "assets/catalog.json": b'{"items":[{"image":"assets/mugs/does-not-exist.webp"}]}',
        })
        self.assertEqual(action()["resources"], 3)
        self.assertFalse(any("mugs/" in url for url in calls))


class HTTPSGuardTests(unittest.TestCase):
    def connection(self, status=200, headers=None, chunks=None):
        response = Mock()
        response.status = status
        response.getheader.side_effect = lambda name, default=None: (headers or {}).get(name, default)
        response.read1.side_effect = list(chunks or [b"ok", b""])
        connection = Mock()
        connection.getresponse.return_value = response
        return connection

    def test_real_https_handler_arguments_match_current_python_connection(self):
        handler = http_deadline.DeadlineHTTPSHandler(http_deadline.Deadline(1), context=ssl.create_default_context())
        request = Request(verify.PUBLIC_BASE + "index.html")
        def open_without_network(factory, incoming, **kwargs):
            self.assertTrue(callable(factory))
            self.assertIs(incoming, request)
            inspect.signature(http_deadline.http.client.HTTPSConnection).bind("example.invalid", timeout=1, **kwargs)
            self.assertEqual(kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(kwargs["context"].check_hostname)
            return "controlled-response"
        with patch.object(handler, "do_open", side_effect=open_without_network):
            self.assertEqual(handler.https_open(request), "controlled-response")

    def test_actual_fetcher_rejects_redirects_compression_and_oversized_bodies(self):
        cases = ((302, {"Location": "https://example.invalid/"}, None, "http_status_302"),
                 (200, {"Content-Encoding": "gzip"}, None, "encoding"),
                 (200, {"Content-Length": "100"}, None, "body_limit"),
                 (200, {"Content-Length": "not-a-size"}, None, "body_limit"),
                 (200, {}, [b"over-limit", b""], "body_limit"))
        for status, headers, chunks, reason in cases:
            connection = self.connection(status, headers, chunks)
            with self.subTest(reason=reason), patch.object(verify.http.client, "HTTPSConnection", return_value=connection):
                with self.assertRaisesRegex(verify.StaticError, reason):
                    verify.fetch_https(verify.PUBLIC_BASE + "assets/file.js", 2)
            connection.request.assert_called_once()
            self.assertEqual(connection.request.call_args.args[0], "GET")
            connection.close.assert_called_once()

    def test_actual_fetcher_verifies_tls(self):
        connection = self.connection()
        with patch.object(verify.http.client, "HTTPSConnection", return_value=connection) as factory:
            self.assertEqual(verify.fetch_https(verify.PUBLIC_BASE + "index.html", 2), b"ok")
        self.assertEqual(factory.call_args.kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(factory.call_args.kwargs["context"].check_hostname)

    def test_public_and_lan_header_reads_obey_total_deadline(self):
        # Loading the Windows trust store can exceed 50 ms. Complete that real,
        # strictly verified TLS setup before timing the blocked-header phase.
        context = ssl.create_default_context()
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        for action, error_type in (
                (lambda: verify.fetch_https(verify.PUBLIC_BASE + "index.html", 2, timeout=0.05), verify.StaticError),
                (lambda: lan_release.get_https("/index.html", 2, timeout=0.05), lan_release.ReleaseError)):
            entered, unblock, finished = threading.Event(), threading.Event(), threading.Event()
            connection = self.connection()
            response = connection.getresponse.return_value
            def slow_headers():
                entered.set()
                try:
                    unblock.wait(1)
                    return response
                finally:
                    finished.set()
            connection.getresponse.side_effect = slow_headers
            with patch.object(verify.ssl, "create_default_context", return_value=context), \
                    patch.object(verify.http.client, "HTTPSConnection", return_value=connection):
                start = time.monotonic()
                try:
                    with self.assertRaisesRegex(error_type, "deadline"):
                        action()
                    self.assertTrue(entered.is_set(), "The fixture must reach the blocked-header phase")
                    self.assertLess(time.monotonic() - start, 0.5)
                    connection.sock.shutdown.assert_called()
                finally:
                    unblock.set()
                    if entered.is_set():
                        self.assertTrue(finished.wait(1))

    def test_delayed_connection_cannot_send_after_cancellation(self):
        unblock, finished = threading.Event(), threading.Event()
        connection = self.connection()
        connection.timeout = 1
        def slow_connect():
            unblock.wait(1)
        connection.connect.side_effect = slow_connect
        sent = connection.send
        def request(guard):
            try:
                current = guard.connection("example.invalid", timeout=1)
                current.connect()
                current.send(b"GET / HTTP/1.1\r\n\r\n")
            finally:
                finished.set()
        try:
            with patch.object(http_deadline.http.client, "HTTPSConnection", return_value=connection):
                with self.assertRaises(http_deadline.DeadlineExceeded):
                    http_deadline.within_deadline(request, 0.05)
                unblock.set()
                self.assertTrue(finished.wait(1))
            sent.assert_not_called()
        finally:
            unblock.set()

    def test_disallowed_origin_api_and_encoded_path_never_open_connection(self):
        for url in ("http://screamble123h.github.io/fotomag-print-hub/index.html",
                    "https://example.invalid/index.html", verify.PUBLIC_BASE + "api/orders",
                    verify.PUBLIC_BASE + "assets/%2e%2e/private.js", verify.PUBLIC_BASE + "../index.html"):
            with self.subTest(url=url), patch.object(verify.http.client, "HTTPSConnection") as connection:
                with self.assertRaises(verify.StaticError):
                    verify.fetch_https(url, 2)
                connection.assert_not_called()


if __name__ == "__main__":
    unittest.main()
