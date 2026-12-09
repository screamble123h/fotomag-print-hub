"""A content edit must invalidate both its direct URL and its parent script."""
from pathlib import Path
import shutil
import tempfile
import unittest

from consent_revision import check_consent
from release_assets import PAGES, ROOT, asset_url, update


class ReleaseArtifactTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        shutil.copytree(ROOT / "assets", self.root / "assets")
        for name in (*PAGES, "site.webmanifest", "sw.js"):
            if (ROOT / name).exists():
                shutil.copyfile(ROOT / name, self.root / name)

    def test_stale_nested_script_requires_new_html_resource_url(self):
        self.assertEqual(update(self.root), [])
        upload = self.root / "assets/direct-upload.js"
        upload.write_bytes(upload.read_bytes() + b"\n// neutral revision\n")
        self.assertIn("index.html", update(self.root))
        old = asset_url(self.root, "assets/app-shell.js")
        changes = update(self.root, write=True)
        self.assertIn("assets/app-shell.js", changes)
        self.assertNotEqual(old, asset_url(self.root, "assets/app-shell.js"))
        self.assertEqual(update(self.root), [])

    def test_worker_only_edit_invalidates_shell(self):
        worker = self.root / "sw.js"
        before = worker.read_bytes()
        worker.write_bytes(before + b"\n// neutral worker change\n")
        self.assertIn("sw.js", update(self.root))
        self.assertEqual(update(self.root, write=True), ["sw.js"])
        self.assertEqual(update(self.root), [])

    def test_public_form_matches_actual_policy_revision(self):
        check_consent(self.root)
        policy = self.root / "privacy.html"
        original = policy.read_bytes()
        policy.write_bytes(original.replace(b'data-consent-version="', b'data-consent-version="invalid-'))
        with self.assertRaisesRegex(ValueError, "consent revision"):
            check_consent(self.root)


if __name__ == "__main__":
    unittest.main()
