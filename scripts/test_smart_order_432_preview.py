#!/usr/bin/env python3
"""A07: real canvas edge/padding checks against an isolated source snapshot.

Example (use an existing Chrome; no browser installation or live HTTP):
  python scripts/test_smart_order_432_preview.py --root D:/candidate --output D:/control/A07 \
      --browser-executable "C:/Program Files/Google/Chrome/Application/chrome.exe"

The two neutral PNG fixtures and four actual browser screenshots are written
under --output. The JSON contains selected measurements/hashes, never raw
FMProState, local storage, customer data, or the prepared order text.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
from urllib.parse import urlsplit
import zlib


BORDER = (255, 0, 255)
FIT = "Целиком с полями"
CROP = "По формату с обрезкой"
COPIES = [2, 3]
FIXTURES = (
    {"key": "landscape", "name": "FM_TEST_NE_PRINT_A07_LANDSCAPE.png",
     "width": 1600, "height": 900, "center": (35, 160, 70), "canvas": (300, 200)},
    {"key": "portrait", "name": "FM_TEST_NE_PRINT_A07_PORTRAIT.png",
     "width": 900, "height": 1600, "center": (30, 90, 210), "canvas": (200, 300)},
)
SOURCES = ("assets/smart-order/ui.js", "assets/smart-order/model.js",
           "assets/smart-order/index.html", "assets/smart-order/smart.css",
           "assets/mug-product.js", "scripts/test_smart_order_432.py",
           "scripts/test_smart_order_432_preview.py")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_identity(root):
    try:
        def git(*args):
            return subprocess.check_output(["git", "-C", str(root), *args], text=True,
                                           stderr=subprocess.DEVNULL, timeout=5).strip()
        commit = git("rev-parse", "HEAD")
        if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
            raise ValueError("Invalid source commit")
        dirty = bool(git("status", "--porcelain"))
        return {"commit": commit, "working_tree_dirty": dirty, "working_tree_clean": not dirty}
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        return {"commit": None, "working_tree_dirty": None, "working_tree_clean": None,
                "git_metadata_error": type(error).__name__}


def bordered_png(width, height, center, border=40):
    """RGB PNG with an exact 40 px magenta frame and a solid, distinct centre."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    edge = bytes(BORDER) * width
    middle = bytes(BORDER) * border + bytes(center) * (width - 2 * border) + bytes(BORDER) * border
    scanlines = b"".join(b"\0" + (edge if y < border or y >= height - border else middle)
                         for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(scanlines)) + chunk(b"IEND", b""))


CANVAS_METRICS = """() => {
  const c=document.querySelector('#crop-preview'),ctx=c.getContext('2d');
  const w=c.width,h=c.height,d=ctx.getImageData(0,0,w,h).data;
  const sample=(x,y)=>Array.from(d.slice((y*w+x)*4,(y*w+x)*4+4));
  let white=0,magenta=0,left=w,top=h,right=-1,bottom=-1;
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const i=(y*w+x)*4,isWhite=d[i]>=250&&d[i+1]>=250&&d[i+2]>=250&&d[i+3]>=250;
    if(isWhite)white++;else{left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y)}
    if(d[i]>=245&&d[i+1]<=10&&d[i+2]>=245&&d[i+3]>=250)magenta++;
  }
  if(right<0||bottom<0)throw Error('Canvas is blank');
  const cx=Math.floor(w/2),cy=Math.floor(h/2),bx=Math.floor((left+right)/2),by=Math.floor((top+bottom)/2);
  return {width:w,height:h,center:sample(cx,cy),white_pixels:white,magenta_pixels:magenta,
    white_fraction:white/(w*h),padding:{left,top,right:w-1-right,bottom:h-1-bottom},
    edge_samples:{left:sample(2,cy),right:sample(w-3,cy),top:sample(cx,2),bottom:sample(cx,h-3)},
    border_samples:{left:sample(left+3,by),right:sample(right-3,by),top:sample(bx,top+3),bottom:sample(bx,bottom-3)}};
}"""

BLOB_HASHES = """async () => {
  const violations=[],handler=e=>{if(String(e.blockedURI).startsWith('blob'))violations.push(e.effectiveDirective)};
  document.addEventListener('securitypolicyviolation',handler);
  try{
    const images=[...document.querySelectorAll('.filecard .thumb img')],results=[];
    for(let i=0;i<images.length;i++){
      const im=images[i],result={index:i,width:im.naturalWidth,height:im.naturalHeight};
      if(!im.src.startsWith('blob:'))throw Error('Expected a local source blob thumbnail');
      try{
        const response=await fetch(im.src);if(!response.ok)throw Error('Local blob unavailable');
        const bytes=await response.arrayBuffer();
        result.sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
        result.bytes=bytes.byteLength;result.status='hashed';
      }catch(error){result.status='unavailable';result.error_type=error.name}
      results.push(result);
    }
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    return {results,csp_directives:[...new Set(violations)]};
  }finally{document.removeEventListener('securitypolicyviolation',handler)}
}"""


def near(actual, expected, tolerance=8):
    return len(actual) == 4 and actual[3] >= 250 and all(abs(a - b) <= tolerance for a, b in zip(actual[:3], expected))


def verify_pixels(stats, fixture, mode):
    assert [stats["width"], stats["height"]] == list(fixture["canvas"]), "Wrong print orientation or dimensions"
    assert near(stats["center"], fixture["center"]), "The selected source image is not in the canvas"
    assert stats["magenta_pixels"] > 100, "The source border is missing"
    pad = stats["padding"]
    padded = ("top", "bottom") if fixture["key"] == "landscape" else ("left", "right")
    full = ("left", "right") if fixture["key"] == "landscape" else ("top", "bottom")
    if mode == "fit":
        assert 0.10 < stats["white_fraction"] < 0.20, "Fit should retain visible white padding"
        assert all(14 <= pad[side] <= 18 for side in padded), "Fit padding is on the wrong axis or has the wrong size"
        assert all(pad[side] == 0 for side in full), "Fit incorrectly pads both axes"
        assert all(near(value, BORDER) for value in stats["border_samples"].values()), "Fit cropped a source edge"
        assert all(near(stats["edge_samples"][side], (255, 255, 255)) for side in padded), "Fit padding is not white"
    else:
        assert stats["white_fraction"] < 0.001 and all(value == 0 for value in pad.values()), "Crop left white padding"
        assert all(near(stats["edge_samples"][side], BORDER) for side in padded), "Crop lost the retained source edges"
        assert all(near(stats["edge_samples"][side], fixture["center"]) for side in full), "Crop failed to remove overflowing border edges"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Existing isolated FotoMag source checkout")
    parser.add_argument("--output", required=True, type=Path, help="Private evidence directory outside that checkout")
    parser.add_argument("--browser-executable", type=Path, help="Existing approved Chrome/Chromium executable")
    args = parser.parse_args(argv)
    root, output = args.root.resolve(), args.output.resolve()
    if output == root or output.is_relative_to(root):
        parser.error("--output must be outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    report = {"check": "A07-preview-edges", "status": "FAIL", "cases": [],
              **source_identity(root),
              "scope": "Local source routes and neutral fixtures only; no live HTTP/API, customer files, messages or printing.",
              "source_sha256": {name: digest((root / name).read_bytes()) for name in SOURCES},
              "probe_sha256": digest(Path(__file__).read_bytes()), "fixtures": []}
    bodies = []
    for fixture in FIXTURES:
        body = bordered_png(fixture["width"], fixture["height"], fixture["center"])
        bodies.append(body)
        (output / fixture["name"]).write_bytes(body)
        report["fixtures"].append({"file": fixture["name"], "width": fixture["width"], "height": fixture["height"],
                                   "border_px": 40, "border_rgb": list(BORDER), "center_rgb": list(fixture["center"]),
                                   "bytes": len(body), "sha256": digest(body)})
    browser = context = None
    audit = None
    try:
        sys.path.insert(0, str(root / "scripts"))
        suite = importlib.import_module("test_smart_order_432")
        assert Path(suite.__file__).resolve() == root / "scripts/test_smart_order_432.py", "Wrong source harness imported"
        with suite.sync_playwright() as playwright:
            executable = suite.existing_browser(playwright, args.browser_executable)
            browser = playwright.chromium.launch(executable_path=executable, headless=True, args=[
                "--disable-background-networking",
                "--host-resolver-rules=MAP screamble123h.github.io ~NOTFOUND, MAP fotomag-izhevsk.dynv6.net ~NOTFOUND",
            ])
            report["browser_version"] = browser.version
            audit = suite.Audit(browser, root, output)
            context = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
            context.set_default_timeout(8000)
            context.set_default_navigation_timeout(15000)

            def serve(route):
                # blob: reads stay inside this browser; every HTTP(S) request
                # is fulfilled from the existing checked-out source harness.
                if route.request.url.startswith("blob:"):
                    route.continue_()
                else:
                    audit.serve(route)

            context.route("**/*", serve)
            page = context.new_page()
            page.on("pageerror", lambda error: audit.errors.append(str(error)))
            context.on("dialog", lambda dialog: dialog.accept() if dialog.type == "beforeunload" else dialog.dismiss())
            audit.open(page, suite.SMART + suite.fragment("photos", {"copies": 2}))
            page.locator("#pro-files").set_input_files([suite.payload(f["name"], data) for f, data in zip(FIXTURES, bodies)])
            page.wait_for_function("() => FMProState.read().actualFiles===2 && document.querySelector('#pro-main').getAttribute('aria-busy')==='false'")
            audit.click(page, "params")
            page.locator('[data-config="individual"]').check()
            for index, count in enumerate(COPIES):
                field = page.locator(f'[data-file-copies="{index}"]')
                field.fill(str(count))
                field.press("Tab")
            baseline = audit.state(page)
            assert baseline["copies"] == COPIES and baseline["cfg"]["framing"] == FIT
            audit.click(page, "saveRow")
            baseline_cart = audit.state(page)["cart"]
            assert len(baseline_cart) == 1 and baseline_cart[0]["actualFiles"] == 2
            audit.click(page, "review")
            before_order = page.locator("#pro-order-text").input_value()
            audit.click(page, "back")
            page.wait_for_function("() => FMProState.read().step===3")
            audit.click(page, "edit")
            page.wait_for_function("() => FMProState.read().step===2")
            page.wait_for_function("() => [...document.querySelectorAll('.filecard .thumb img')].every(i=>i.complete&&i.naturalWidth>0)")
            before_blobs = page.evaluate(BLOB_HASHES)

            for index, fixture in enumerate(FIXTURES):
                page.locator(f'[data-action="previewFile"][data-index="{index}"]').click()
                for mode, framing in (("fit", FIT), ("crop", CROP)):
                    page.locator(f'[data-set="framing"][data-value="{framing}"]').click()
                    page.wait_for_function("""({rgb,width,height}) => {
                      const c=document.querySelector('#crop-preview');if(!c||c.width!==width||c.height!==height)return false;
                      const p=c.getContext('2d').getImageData(Math.floor(c.width/2),Math.floor(c.height/2),1,1).data;
                      return rgb.every((v,i)=>Math.abs(v-p[i])<=3)&&p[3]===255;
                    }""", arg={"rgb": list(fixture["center"]), "width": fixture["canvas"][0], "height": fixture["canvas"][1]})
                    suite.expect(page.locator("#preview-file-label")).to_contain_text(fixture["name"])
                    suite.expect(page.locator(f'[data-action="previewFile"][data-index="{index}"]')).to_have_attribute("aria-pressed", "true")
                    stats = page.evaluate(CANVAS_METRICS)
                    current = audit.state(page)
                    expected_cfg = dict(baseline["cfg"], framing=framing)
                    assert current["cfg"] == expected_cfg and current["copies"] == COPIES, "Preview changed parameters or copies"
                    assert current["actualFiles"] == 2 and current["cart"] == baseline_cart, "Preview changed sources or saved order"
                    shot = f"A07-{fixture['key']}-{mode}.png"
                    page.locator('section[aria-labelledby="preview-title"]').screenshot(path=str(output / shot), type="png")
                    case = {"fixture": fixture["key"], "mode": mode, "screenshot": shot, "pixels": stats}
                    report["cases"].append(case)
                    verify_pixels(stats, fixture, mode)
                    case["status"] = "PASS"

            after_blobs = page.evaluate(BLOB_HASHES)
            assert len(before_blobs["results"]) == len(after_blobs["results"]) == 2, "Source thumbnail count changed"
            for before, after, fixture, body in zip(before_blobs["results"], after_blobs["results"], FIXTURES, bodies):
                assert [before["width"], before["height"]] == [fixture["width"], fixture["height"]]
                assert [after["width"], after["height"]] == [fixture["width"], fixture["height"]]
                assert before["status"] == after["status"], "Blob availability changed during preview"
                if before["status"] == "hashed":
                    assert before["sha256"] == after["sha256"] == digest(body), "Original blob bytes changed"
                    assert before["bytes"] == after["bytes"] == len(body)
                else:
                    assert "connect-src" in before_blobs["csp_directives"] and "connect-src" in after_blobs["csp_directives"], "Blob read failed without a confirmed CSP block"
            report["source_blob_sha256"] = {"before": before_blobs, "after": after_blobs,
                "status": "PASS" if all(r["status"] == "hashed" for r in before_blobs["results"]) else "SKIPPED_CSP",
                "policy_unchanged": True}
            page.locator(f'[data-set="framing"][data-value="{FIT}"]').click()
            assert audit.state(page)["cfg"] == baseline["cfg"] and audit.state(page)["copies"] == COPIES
            audit.click(page, "saveRow")
            assert audit.state(page)["cart"] == baseline_cart, "Saving preview edit changed the existing order"
            audit.click(page, "review")
            after_order = page.locator("#pro-order-text").input_value()
            assert after_order == before_order, "Prepared order changed after restoring its original framing"
            assert len(report["cases"]) == 4 and all(case["status"] == "PASS" for case in report["cases"])
            assert not audit.errors, "Source page errors: " + "; ".join(audit.errors)
            assert not audit.blocked, "The isolated source router blocked an unexpected request"
            assert all(request["method"] in ("GET", "HEAD") and "/api/" not in urlsplit(request["url"]).path for request in audit.requests), "Unexpected API or mutation request"
            report["invariants"] = {"parameters_preserved": True, "individual_copies": COPIES,
                "source_count": 2, "saved_rows": 1, "saved_order_unchanged": True,
                "order_text_sha256": digest(before_order.encode("utf-8")), "raw_order_text_saved": False}
            report["local_http_requests"] = len(audit.requests)
            report["status"] = "PASS"
            context.close()
            context = None
            browser.close()
            browser = None
    except Exception as error:
        report["error"] = {"type": type(error).__name__, "message": str(error)[:1200]}
    finally:
        # Context/browser normally close above; Playwright also tears them down
        # on an exception. Do not write failure snapshots of product state.
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        report["source_sha256_after"] = {name: digest((root / name).read_bytes()) for name in SOURCES}
        report["source_identity_after"] = source_identity(root)
        if report["source_sha256_after"] != report["source_sha256"]:
            report["status"] = "FAIL"
            report["source_changed_during_check"] = True
        if (report["commit"] is None or report["source_identity_after"]["commit"] != report["commit"]
                or report["source_identity_after"]["working_tree_dirty"] != report["working_tree_dirty"]):
            report["status"] = "FAIL"
            report["source_identity_unverified_or_changed"] = True
        (output / "A07_PREVIEW_EDGES.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "check": report["check"], "cases": len(report["cases"]),
                      "report": str(output / "A07_PREVIEW_EDGES.json")}, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
