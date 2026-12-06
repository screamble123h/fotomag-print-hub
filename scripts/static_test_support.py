"""Neutral in-memory HTTP fixtures; never contact a production origin."""
from pathlib import Path
import shutil
from urllib.error import HTTPError
from urllib.parse import urlsplit

from lan_release import lan_index
from release_assets import update
import static_verify as static

ROOT = Path(__file__).resolve().parents[1]


class Snapshot:
    def __init__(self, directory):
        # Windows TEMP may use an 8.3 user-directory alias. Canonicalize only
        # this neutral fixture root; production path/reparse guards stay strict.
        self.root = Path(directory).resolve() / "candidate"
        self.root.mkdir()
        names = (ROOT / "scripts/public_release_files.txt").read_text(encoding="utf-8").splitlines()
        for name in [*names, "scripts/public_release_files.txt"]:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        # Parallel source edits may temporarily precede the final cache stamp.
        # Only this isolated fixture copy is stamped; source bytes are untouched.
        update(self.root, write=True)
        self.expectation = static.source_expectations(self.root, lan_index)
        self.expectation["commit"] = "b" * 40
        self.public = {name: (self.root / name).read_bytes() for name in self.expectation["public"]}
        self.lan = {name: lan_index(body) if name == "index.html" else body
                    for name, body in self.public.items() if name != ".nojekyll"}
        self.requests = []
        self.missing = set()
        self.overrides = {}

    def fetch(self, url, limit, timeout=10):
        base = next((base for base in static.BASES if url.startswith(base)), None)
        assert base is not None, "Unexpected fixture origin"
        name = urlsplit(url[len(base):]).path or "index.html"
        self.requests.append(url)
        assert timeout > 0
        if name == "api/health":
            assert base == static.LAN_BASE
            return b'{"accepting_uploads":true}'
        assert name in self.expectation["public"], "Unexpected non-static request"
        if name in self.missing or (base, name) in self.missing or url in self.missing:
            raise HTTPError(url, 404, "controlled missing static file", {}, None)
        body = self.overrides.get((base, name), self.overrides.get(name))
        if body is None:
            body = (self.public if base == static.PUBLIC_BASE else self.lan)[name]
        return body

    def monitor_read(self, url, limit, allowed, expected_type):
        assert url in allowed
        return self.fetch(url, limit), 200

    def lan_read(self, path, limit, timeout=15):
        body = self.fetch(static.LAN_BASE.rstrip("/") + path, limit, timeout)
        return body, len(body)
