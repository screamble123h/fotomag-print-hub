#!/usr/bin/env python3
"""Static-first page performance budget; complements real tests on RU mobile networks.
November 2026 reliability release: readable controls and restored order context.
Initial assets stay under 111 kB. The extra 3 kB funds the desktop/mobile action-first
hero without remote fonts or media. Upload and preview code load only on demand.
"""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit
import sys

ROOT = Path(__file__).resolve().parents[1]
BUDGETS = {
    "index.html": 45_000,
    "assets/app-shell.css": 35_000,
    "assets/home-v5.css": 8_400,
    "assets/app-shell.js": 17_000,
    "assets/direct-upload.js": 25_000,
    "assets/upload-preview.js": 6_500,
    "assets/upload-preview.css": 1_200,
    "assets/fotomag_logo_official.svg": 10_000,
}

class InitialCode(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "script":
            url = fields.get("src")
        elif tag == "link" and fields.get("rel") == "stylesheet":
            url = fields.get("href")
        else:
            return
        if url:
            parts = urlsplit(url)
            name = parts.path
            if parts.netloc or parts.scheme or not name.startswith("assets/") or ".." in Path(name).parts:
                raise ValueError("Unexpected initial asset URL")
            self.paths.add(name)


errors = []
html = (ROOT / "index.html").read_text(encoding="utf-8")
imports = InitialCode()
imports.feed(html)
LAZY = {"assets/direct-upload.js", "assets/upload-preview.js", "assets/upload-preview.css"}
initial = (set(BUDGETS) - LAZY) | imports.paths
initial_total = sum((ROOT / name).stat().st_size for name in initial)
total = sum((ROOT / name).stat().st_size for name in initial | LAZY)
for name, limit in BUDGETS.items():
    size = (ROOT / name).stat().st_size
    if size > limit:
        errors.append(f"{name}: {size} exceeds {limit} bytes")
art=ROOT/'assets/home-approved.webp'
icons=ROOT/'assets/fm.svg'
if not art.is_file() or not icons.is_file() or art.stat().st_size+icons.stat().st_size>35_000:
    errors.append('Approved homepage image atlas exceeds 35kB or is missing')
if initial_total > 111_000:
    errors.append(f"Initial page assets total {initial_total} exceeds 111000 bytes")
if total > 140_000:
    errors.append(f"All app assets total {total} exceeds 140000 bytes")
# Smart Order remains a separate route; its new illustrations must not inflate
# the landing page or turn category artwork into a full catalog preload.
smart = ROOT / 'assets/smart-order'
smart_code = sum(p.stat().st_size for p in smart.iterdir() if p.suffix in {'.js','.css','.html'})
art_names = ['photos','id','documents','mugs','gifts','restore','scan','other']
smart_art = [smart / ('service-'+name+'.webp') for name in art_names]
if smart_code > 95_000:
    errors.append(f'Smart Order client code {smart_code} exceeds 95000 bytes')
if not all(p.is_file() for p in smart_art) or sum(p.stat().st_size for p in smart_art if p.exists()) > 200_000:
    errors.append('Eight distinct Smart Order illustrations must fit 200000 bytes')
ui = (smart/'ui.js').read_text(encoding='utf-8')
if 'loading="lazy"' not in ui or 'serviceillustration' not in ui:
    errors.append('Smart Order category images must remain lazy')
css = (ROOT / "assets/app-shell.css").read_text(encoding="utf-8")
if 'src="assets/FotoMag_FACADE_APPROVED_web.webp"' not in html or 'loading="lazy"' not in html:
    errors.append("Store photo must remain lazy")
if "@import" in css or "https://" in css:
    errors.append("Remote styles or fonts not permitted")
if "font-display:swap" not in css:
    errors.append("Font must not block first paint")
if "https://" in (ROOT / "assets/direct-upload.js").read_text(encoding="utf-8"):
    # Browser API is a data/config value, never a hard-coded third-party URL.
    # Only the protocol check (https:) is expected in source.
    errors.append("Upload script contains an unexpected hardcoded https:// URL")
if errors:
    print("FAIL FotoMag initial-load budget:")
    for error in errors:
        print(" -", error)
    sys.exit(1)
if any(f'src="{name}' in html or f'href="{name}' in html for name in LAZY):
    errors.append("Lazy upload and preview assets must not be loaded on the landing page")
if errors:
    print("FAIL FotoMag initial-load budget:", *errors, sep="\n - ")
    sys.exit(1)
print(f"PASS FotoMag budget: {initial_total} initial bytes; {total} total app bytes "
      "(uncompressed, excludes lazy media and fonts); network latency not tested.")
