#!/usr/bin/env python3
"""Exact, read-only HTTPS checks against a private FotoMag build inventory.

The inventory is read locally; no manifest, configuration or order API is
requested from a server. Only the two fixed site origins and reviewed static
paths are eligible. HTML resources, CSS URLs/imports and literal JavaScript
loads are followed within that inventory. Catalog image records and arbitrary
program strings are deliberately not treated as executable dependencies.

After an approved public deployment:
  python scripts/static_verify.py --manifest /private/build/manifest.json --commit <SHA>
"""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
import hashlib
from html.parser import HTMLParser
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import ssl
import time
from urllib.parse import urlsplit

from http_deadline import DeadlineExceeded, within_deadline

PUBLIC_BASE = "https://screamble123h.github.io/fotomag-print-hub/"
LAN_BASE = "https://fotomag-izhevsk.dynv6.net:8443/"
BASES = {PUBLIC_BASE, LAN_BASE}
ROOT_FILES = {".nojekyll", "index.html", "privacy.html", "mugs.html", "souvenirs.html", "site.webmanifest", "sw.js"}
EXTENSIONS = {".html", ".css", ".js", ".json", ".webmanifest", ".svg", ".png", ".jpg", ".jpeg",
              ".webp", ".gif", ".avif", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".txt"}
VERSION = re.compile(r"v=(?:[0-9a-f]{16}|1128b)\Z")
SMART_INDEX = "assets/smart-order/index.html"
SMART_RECEIVE = "assets/smart-order/receive.html"
SMART_REQUIRED = {
    SMART_INDEX: ("assets/smart-order/base.css", "assets/smart-order/smart.css",
                  "assets/smart-order/prices.js", "assets/smart-order/bridge.js",
                  "assets/smart-order/model.js", "assets/smart-order/transfer.js",
                  "assets/smart-order/entry.js", "assets/smart-order/ui.js",
                  "assets/mug-product.js", "assets/mug-catalog.json", "souvenirs.html"),
    SMART_RECEIVE: ("assets/smart-order/base.css", "assets/smart-order/smart.css",
                    "assets/smart-order/prices.js", "assets/smart-order/bridge.js",
                    "assets/smart-order/transfer.js", "assets/smart-order/receive.js",
                    "assets/print-options.js", "assets/order-session.js"),
}
SMART_IDS = {
    SMART_INDEX: {"pro-main", "pro-footer"},
    SMART_RECEIVE: {"receive-message", "receive-summary", "receive-fields", "receive-accept", "receive-reset", "receive-existing"},
}
# The still-published 4.3 release predates entry.js, the shared mug helper and
# category artwork. Only its exact reviewed manifest may select that schema;
# absent files in a newer manifest must never silently select a weaker check.
SMART_43_COMMIT = "831a0cc16ae3611349d44f9b54ffed87d3bc38d3"
SMART_43_PAGES = {
    SMART_INDEX: {"size": 1400, "sha256": "d1b8f0f0c8369520b6b46dcd21ab286f3ca690ac885a9dfdbc21d8438481deb1"},
    SMART_RECEIVE: {"size": 2454, "sha256": "a3da0f71f43a50f95a6c04e142b43a0ac4aade3d9bf65c2d8d41e11aa107c590"},
}
SMART_POST_43 = {"assets/smart-order/entry.js", "assets/mug-product.js"}


class StaticError(Exception):
    """A short, non-sensitive static verification error."""


class StaticConfigError(StaticError):
    """The local expectation or requested scope is invalid."""


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def static_name(name):
    if (not isinstance(name, str) or len(name) > 240 or not re.fullmatch(r"[A-Za-z0-9_./-]+", name)
            or any(part in ("", ".", "..") or part.startswith(".") for part in name.split("/"))):
        if name != ".nojekyll":
            raise StaticConfigError("unsafe_static_path")
    if name not in ROOT_FILES and not name.startswith("assets/"):
        raise StaticConfigError("static_path_outside_scope")
    if name != ".nojekyll" and PurePosixPath(name).suffix.lower() not in EXTENSIONS:
        raise StaticConfigError("unexpected_static_type")
    if (re.search(r"(?:^|[/._-])(?:secret|credential|token|private[-_]?key)(?:[/._-]|$)", name, re.I)
            or re.search(r"(?:^|/)(?:private|tests?|fixtures?|preview)(?:/|$)", name, re.I)):
        raise StaticConfigError("private_path_not_static")
    return name


def normalize_inventory(files):
    if not isinstance(files, dict) or not 1 <= len(files) <= 300:
        raise StaticConfigError("invalid_inventory_count")
    normalized = {}
    for name, info in files.items():
        static_name(name)
        if not isinstance(info, dict):
            raise StaticConfigError("invalid_inventory_entry")
        size = info.get("size", info.get("bytes"))
        digest = info.get("sha256")
        if (type(size) is not int or not 0 <= size <= 32 * 1024 * 1024
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise StaticConfigError("invalid_inventory_size_or_hash")
        normalized[name] = {"size": size, "sha256": digest}
    if sum(info["size"] for info in normalized.values()) > 100 * 1024 * 1024:
        raise StaticConfigError("inventory_byte_limit")
    return normalized


def fingerprint(files):
    return sha256(json.dumps(normalize_inventory(files), sort_keys=True, separators=(",", ":")).encode())


def checked_local(path):
    path = Path(path)
    if (os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.realpath(path))
            or not path.is_file() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400):
        raise StaticConfigError("expected_local_file_not_regular")
    return path


def load_manifest(filename, commit=None):
    path = checked_local(filename)
    if path.stat().st_size > 1024 * 1024:
        raise StaticConfigError("manifest_metadata_limit")
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise StaticConfigError("manifest_metadata_limit")
    try:
        payload = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise StaticConfigError("invalid_local_manifest_json") from exc
    if not isinstance(payload, dict) or payload.get("schema") != 1:
        raise StaticConfigError("invalid_local_manifest_schema")
    source = payload.get("source_commit", payload.get("commit"))
    if not isinstance(source, str) or not re.fullmatch(r"[0-9a-f]{40}", source) or (commit and source != commit):
        raise StaticConfigError("expected_commit_mismatch")
    if "public" in payload and "lan" in payload:
        public, lan = normalize_inventory(payload["public"]), normalize_inventory(payload["lan"])
    elif isinstance(payload.get("files"), dict):
        # Existing private LAN prepared.json also records original public bytes.
        lan = normalize_inventory(payload["files"])
        public = normalize_inventory({name: {"size": info.get("source_size"), "sha256": info.get("source_sha256")}
                                      for name, info in payload["files"].items()})
    else:
        raise StaticConfigError("manifest_has_no_static_inventories")
    if set(public) - {".nojekyll"} != set(lan) or any(public[n] != lan[n] for n in lan if n != "index.html"):
        raise StaticConfigError("inconsistent_public_lan_inventory")
    return {"commit": source, "public": public, "lan": lan}


def source_expectations(root, lan_transform):
    """Keep the existing monitor command usable with its reviewed checkout."""
    root = Path(root)
    listing = checked_local(root / "scripts/public_release_files.txt")
    if listing.stat().st_size > 64 * 1024:
        raise StaticConfigError("inventory_list_limit")
    names = listing.read_text(encoding="utf-8").splitlines()
    if names != sorted(set(names)) or not ROOT_FILES.issubset(names) or len(names) > 300:
        raise StaticConfigError("invalid_source_inventory")
    public, lan, total = {}, {}, 0
    for name in names:
        static_name(name)
        path = checked_local(root / name)
        if path.stat().st_size > 32 * 1024 * 1024:
            raise StaticConfigError("source_file_limit")
        with path.open("rb") as stream:
            content = stream.read(32 * 1024 * 1024 + 1)
        total += len(content)
        if len(content) > 32 * 1024 * 1024 or total > 100 * 1024 * 1024:
            raise StaticConfigError("source_inventory_byte_limit")
        public[name] = {"size": len(content), "sha256": sha256(content)}
        if name != ".nojekyll":
            transformed = lan_transform(content) if name == "index.html" else content
            lan[name] = {"size": len(transformed), "sha256": sha256(transformed)}
    return {"commit": None, "public": normalize_inventory(public), "lan": normalize_inventory(lan)}


@dataclass
class Budget:
    max_requests: int = 450
    max_bytes: int = 8 * 1024 * 1024
    seconds: float = 120
    requests: int = 0
    used: int = 0

    def __post_init__(self):
        self.deadline = time.monotonic() + self.seconds

    def remaining_seconds(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise StaticError("verification_deadline_exceeded")
        return remaining

    def start_request(self):
        timeout = min(10.0, self.remaining_seconds())
        if self.requests >= self.max_requests:
            raise StaticError("verification_request_limit")
        self.requests += 1
        return timeout

    def consume(self, size):
        self.used += size
        if self.used > self.max_bytes:
            raise StaticError("verification_byte_limit")
        self.remaining_seconds()


def resolve_reference(base, source, reference, files):
    """Resolve normal nested ../ references, but never escape the site prefix."""
    if base not in BASES:
        raise StaticConfigError("site_origin_not_allowlisted")
    if (not isinstance(reference, str) or not reference or len(reference) > 512
            or any(ord(c) < 32 for c in reference) or "\\" in reference or "%" in reference):
        raise StaticError("unsafe_dependency_reference")
    try:
        parsed, allowed = urlsplit(reference), urlsplit(base)
        if parsed.username or parsed.password or (parsed.query and not VERSION.fullmatch(parsed.query)):
            raise StaticError("dependency_query_or_credentials_not_allowlisted")
        if parsed.scheme or parsed.netloc:
            if parsed.scheme != "https" or parsed.netloc != allowed.netloc:
                raise StaticError("dependency_origin_not_allowlisted")
        if parsed.path.startswith("/"):
            if not parsed.path.startswith(allowed.path):
                raise StaticError("dependency_outside_site_prefix")
            parts, incoming = [], parsed.path[len(allowed.path):].split("/")
        else:
            parts, incoming = source.split("/")[:-1], parsed.path.split("/")
        for part in incoming:
            if part in ("", "."):
                continue
            if part == "..":
                if not parts:
                    raise StaticError("dependency_traversal_outside_site")
                parts.pop()
            else:
                parts.append(part)
        name = "/".join(parts) or "index.html"
        static_name(name)
        if name not in files:
            raise StaticError("dependency_missing_from_inventory:" + name)
        if parsed.query and parsed.query != "v=1128b" and parsed.query != "v=" + files[name]["sha256"][:16]:
            raise StaticError("asset_content_version_mismatch:" + name)
        return base + name + ("?" + parsed.query if parsed.query else ""), name
    except ValueError as exc:
        raise StaticError("malformed_dependency_url") from exc


class ResourceHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.add(values["id"])
        if tag == "base":
            raise StaticError("html_base_not_supported")
        if tag in {"script", "img", "source", "iframe", "audio", "video"} and values.get("src"):
            self.refs.append(values["src"])
        if tag == "link" and set(values.get("rel", "").lower().split()) & {
                "stylesheet", "preload", "modulepreload", "manifest", "icon", "apple-touch-icon"} and values.get("href"):
            self.refs.append(values["href"])
        if tag == "use" and (values.get("href") or values.get("xlink:href")):
            self.refs.append(values.get("href", values.get("xlink:href")))
        if values.get("poster"):
            self.refs.append(values["poster"])
        if tag in {"img", "source"} and values.get("srcset"):
            self.refs.extend(item.strip().split()[0] for item in values["srcset"].split(",") if item.strip())


LITERAL = r'''(?P<q>["'])(?P<ref>[^"'\r\n]+)(?P=q)'''
JS_DOCUMENT_LOAD = re.compile(r"\b(?:fetch|loadUploadScript|serviceWorker\s*\.\s*register)\s*\(\s*" + LITERAL)
JS_ASSIGNMENT = re.compile(r"\.\s*(?:src|href)\s*=\s*" + LITERAL)
JS_IMPORT = re.compile(r"(?:\bimport\s*(?:\(\s*|)|\bfrom\s+)" + LITERAL)
JS_MODULE_URL = re.compile(r"\bnew\s+URL\(\s*" + LITERAL + r"\s*,\s*import\.meta\.url\s*\)")
CSS_URL = re.compile(r'''url\(\s*(?:["']([^"']+)["']|([^\s)'";]+))\s*\)''', re.I)
CSS_IMPORT = re.compile(r'''@import\s+["']([^"']+)["']''', re.I)


def dependencies(name, content, document):
    suffix = PurePosixPath(name).suffix
    if suffix not in {".html", ".css", ".js", ".webmanifest"}:
        return []
    try:
        text = content.decode("utf-8")
    except UnicodeError as exc:
        raise StaticError("invalid_static_utf8:" + name) from exc
    refs = []
    if suffix == ".html":
        page = ResourceHTML()
        page.feed(text)
        if name in SMART_IDS and not SMART_IDS[name].issubset(page.ids):
            raise StaticError("critical_controls_missing:" + name)
        refs.extend((ref, name, name) for ref in page.refs)
    elif suffix == ".css":
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        refs.extend((m.group(1) or m.group(2), name, document) for m in CSS_URL.finditer(text))
        refs.extend((m.group(1), name, document) for m in CSS_IMPORT.finditer(text))
    elif suffix == ".js" and document is not None:
        refs.extend((m["ref"], document, document) for m in JS_DOCUMENT_LOAD.finditer(text))
        # Resource assignments only; navigation, mail links and program strings
        # are not graph edges. Computed assets remain explicit reviewed roots.
        for match in JS_ASSIGNMENT.finditer(text):
            ref = match["ref"]
            if PurePosixPath(urlsplit(ref).path).suffix.lower() in EXTENSIONS - {".html"}:
                refs.append((ref, document, document))
        refs.extend((m["ref"], name, document) for m in JS_IMPORT.finditer(text))
        refs.extend((m["ref"], name, document) for m in JS_MODULE_URL.finditer(text))
    elif suffix == ".webmanifest":
        try:
            payload = json.loads(text)
            refs.extend((icon["src"], name, document) for icon in payload.get("icons", []))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise StaticError("invalid_webmanifest_resources") from exc
    return [(ref, source, context) for ref, source, context in refs
            if not ref.startswith(("#", "data:", "blob:"))]


def mime_type(name):
    return {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json",
            ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml", ".webp": "image/webp",
            ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".woff2": "font/woff2",
            ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf", ".txt": "text/plain",
            ".gif": "image/gif", ".avif": "image/avif", ".ico": "image/vnd.microsoft.icon"}.get(
                PurePosixPath(name).suffix.lower(), "application/octet-stream")


def mime_matches(expected, header):
    """The same explicit MIME policy for the monitor and both release readers.

    Binary fallback is allowed for fonts, never for executable JS/CSS/HTML.
    The only extensionless static inventory entry is the empty .nojekyll marker.
    """
    if not isinstance(header, str):
        return False
    actual = header.split(";", 1)[0].strip().lower()
    alternatives = {
        "text/javascript": {"application/javascript"},
        "application/manifest+json": {"application/json"},
        "font/woff2": {"application/font-woff2", "application/octet-stream"},
        "font/woff": {"application/font-woff", "application/octet-stream"},
        "font/ttf": {"application/x-font-ttf", "application/octet-stream"},
        "font/otf": {"application/x-font-opentype", "application/octet-stream"},
        "image/vnd.microsoft.icon": {"image/x-icon"},
        "application/octet-stream": {"text/plain"},
    }
    return actual == expected or actual in alternatives.get(expected, set())


def fetch_https(url, limit, timeout=10):
    """One GET with verified TLS, no redirects, an absolute read deadline."""
    try:
        return within_deadline(lambda deadline: _fetch_https(url, limit, timeout, deadline), min(15, timeout))
    except DeadlineExceeded as error:
        raise StaticError("request_deadline_exceeded") from error


def _fetch_https(url, limit, timeout, guard):
    base = next((entry for entry in BASES if url.startswith(entry)), None)
    if base is None:
        raise StaticConfigError("request_origin_not_allowlisted")
    parsed = urlsplit(url)
    relative = parsed.path[len(urlsplit(base).path):] or "index.html"
    static_name(relative)
    if parsed.fragment or parsed.username or parsed.password or (parsed.query and not VERSION.fullmatch(parsed.query)):
        raise StaticConfigError("request_url_not_allowlisted")
    deadline = guard.until
    connection = guard.connection(parsed.hostname, parsed.port, timeout=min(15, timeout), context=ssl.create_default_context())
    try:
        connection.request("GET", parsed.path + ("?" + parsed.query if parsed.query else ""),
                           headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache", "User-Agent": "FotoMagStaticVerify/4.3.3"})
        response = connection.getresponse()
        if response.status != 200:
            raise StaticError("http_status_" + str(response.status))
        if not mime_matches(mime_type(relative), response.getheader("Content-Type")):
            raise StaticError("unexpected_content_type:" + relative)
        if response.getheader("Content-Encoding", "identity").lower() != "identity":
            raise StaticError("unexpected_content_encoding")
        length = response.getheader("Content-Length")
        if length is not None and (not length.isdigit() or int(length) > limit):
            raise StaticError("body_limit_exceeded")
        content = bytearray()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise StaticError("request_deadline_exceeded")
            sock = connection.sock or getattr(getattr(getattr(response, "fp", None), "raw", None), "_sock", None)
            if sock is not None:
                sock.settimeout(remaining)
            chunk = response.read1(min(64 * 1024, limit - len(content) + 1))
            if not chunk:
                break
            content.extend(chunk)
            if len(content) > limit:
                raise StaticError("body_limit_exceeded")
        if time.monotonic() > deadline:
            raise StaticError("request_deadline_exceeded")
        return bytes(content)
    finally:
        connection.close()


def smart_roots(page, files, *, commit=None):
    if page not in SMART_REQUIRED:
        raise StaticConfigError("unknown_smart_page")
    legacy = commit == SMART_43_COMMIT
    if legacy and any(files.get(name, {}).get("sha256") != info["sha256"]
                      or files.get(name, {}).get("size", files.get(name, {}).get("bytes")) != info["size"]
                      for name, info in SMART_43_PAGES.items()):
        raise StaticConfigError("legacy_smart_manifest_mismatch")
    roots = [page, *(name for name in SMART_REQUIRED[page] if not legacy or name not in SMART_POST_43)]
    if page == SMART_INDEX and not legacy:
        # Service illustrations are constructed from an allowlisted category;
        # only these eight category files, not all catalog photos, are checked.
        roots.extend("assets/smart-order/service-" + kind + ".webp"
                     for kind in ("photos", "id", "documents", "mugs", "gifts", "scan", "restore", "other"))
    for name in roots:
        if name not in files:
            raise StaticConfigError("critical_resource_missing_from_inventory:" + name)
    return roots


def verify_graph(base, files, roots, *, fetch=None, budget=None, check_root_alias=False, checked=None):
    """Fetch only expected static bytes; return compact evidence and route hashes."""
    if base not in BASES:
        raise StaticConfigError("site_origin_not_allowlisted")
    files = normalize_inventory(files)
    fetch = fetch or fetch_https
    budget = budget or Budget()
    checked = checked if checked is not None else []
    queue, bodies, parsed = deque(), {}, set()
    for name in roots:
        static_name(name)
        if name not in files:
            raise StaticConfigError("critical_resource_missing_from_inventory:" + name)
        queue.append((base + name, name, name if name.endswith(".html") else None))
    if check_root_alias:
        if "index.html" not in files:
            raise StaticConfigError("critical_resource_missing_from_inventory:index.html")
        queue.append((base, "index.html", "index.html"))
    while queue:
        url, name, document = queue.popleft()
        if (url, document) in parsed:
            continue
        if len(parsed) >= budget.max_requests * 4:
            raise StaticError("dependency_graph_limit")
        parsed.add((url, document))
        if url not in bodies:
            timeout = budget.start_request()
            expected = files[name]
            limit = min(expected["size"], budget.max_bytes - budget.used)
            if limit < 0:
                raise StaticError("verification_byte_limit")
            body = fetch(url, limit, timeout)
            if not isinstance(body, bytes):
                raise StaticError("invalid_fetch_result")
            budget.consume(len(body))
            if len(body) != expected["size"] or sha256(body) != expected["sha256"]:
                raise StaticError("asset_byte_hash_mismatch:" + name)
            bodies[url] = body
            checked.append({"path": url[len(base) - 1:], "size": len(body), "sha256": expected["sha256"]})
        for reference, source, context in dependencies(name, bodies[url], document):
            child_url, child = resolve_reference(base, source, reference, files)
            queue.append((child_url, child, child if child.endswith(".html") else context))
    return {"resources": len(bodies), "bytes": sum(len(body) for body in bodies.values()),
            "inventory_sha256": fingerprint(files), "checked": checked}


def verify_public(expectation, *, fetch=None):
    files = expectation["public"]
    if not (ROOT_FILES - {".nojekyll"}).issubset(files):
        raise StaticConfigError("required_public_pages_missing_from_inventory")
    for page in SMART_REQUIRED:
        smart_roots(page, files, commit=expectation["commit"])
    result = verify_graph(PUBLIC_BASE, files, sorted(files), fetch=fetch, check_root_alias=True)
    return {"status": "verified", "commit": expectation["commit"], **result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path, help="Private local manifest from build_public_bundle.py")
    parser.add_argument("--commit", required=True, help="Exact expected reviewed source commit")
    args = parser.parse_args(argv)
    try:
        if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
            raise StaticConfigError("invalid_expected_commit")
        result = verify_public(load_manifest(args.manifest, args.commit))
        result.pop("checked")
        print(json.dumps(result, sort_keys=True))
        return 0
    except (StaticError, OSError, http.client.HTTPException) as exc:
        reason = str(exc) if isinstance(exc, StaticError) else type(exc).__name__
        print(json.dumps({"status": "failed", "reason": reason[:180]}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
