"""Targeted 4.3.3 UI regressions on intercepted official-origin source.

Use an existing browser. All HTTP is intercepted; no API writes, delivery,
external messaging or printer. Orders/drafts are created only through the UI.
The 100 MiB case uses neutral PNG bytes padded to the documented file limit.
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from test_smart_order_431 import ROOT, SMART
from test_smart_order_432 import Audit, FILE_BYTES, SMALL_PNG, existing_browser, payload
from test_smart_order_432_sw import old_source

OLD = "831a0cc16ae3611349d44f9b54ffed87d3bc38d3"
KEY = "fotomag.smart.pro.42"
PENDING = KEY + ".mug"
NOTE = "FM_TEST_PRIVATE_433_DO_NOT_PRINT"
NAMES = ["FM_TEST_NE_PRINT_433_" + str(n) + ".png" for n in range(4)]


def stored(page):
    raw = page.evaluate("key => sessionStorage.getItem(key)", KEY)
    assert raw
    all_storage = page.evaluate("() => JSON.stringify(sessionStorage)")
    assert NOTE not in all_storage and all(name not in all_storage for name in NAMES)
    return json.loads(raw)


def reload_source(audit, page, root):
    audit.root = root
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("() => Boolean(window.FMProState)")
    expect(page.locator('[data-action="clearBroken"]')).to_have_count(0)


def add_files(page, names, buffers):
    assert len(names) == len(buffers)
    count = page.locator(".filecard").count() + len(names)
    page.locator("#pro-files").set_input_files([payload(name, body) for name, body in zip(names, buffers)])
    expect(page.locator(".filecard")).to_have_count(count)
    expect(page.locator('[data-action="params"]')).to_be_enabled()


def roundtrip(audit, candidate, old):
    audit.root = old
    with audit.session() as (_, page):
        audit.open(page)
        page.locator('[data-service="photos"]').click()
        add_files(page, NAMES, FILE_BYTES)
        audit.click(page, "params")
        page.locator('[data-config="copies"]').fill("5")
        page.locator('[data-config="copies"]').press("Tab")
        page.locator('[data-config="notes"]').fill(NOTE)
        page.locator('[data-config="notes"]').press("Tab")
        audit.click(page, "saveRow")
        audit.click(page, "new")
        page.locator('[data-service="mugs"]').click()
        audit.click(page, "params")
        page.locator("#mug-search").fill("classic")
        page.locator("#mug-search").press("Tab")
        page.locator('[data-set="sku"][data-value="classic"]').click()
        audit.click(page, "saveRow")
        audit.click(page, "new")
        page.locator('[data-service="id"]').click()
        add_files(page, [NAMES[0]], [FILE_BYTES[0]])
        audit.click(page, "params")
        page.locator('[data-set="idFormat"][data-value="4x6"]').click()
        audit.click(page, "saveRow")
        before = stored(page)["rows"]
        assert len(before) == 3 and audit.state(page)["total"]["known"] == 1800

        reload_source(audit, page, candidate)
        assert stored(page)["rows"] == before
        assert audit.state(page)["total"]["known"] == 1800
        # A newly created non-mug row must also be readable by the real old UI.
        audit.click(page, "new")
        page.locator('[data-service="photos"]').click()
        add_files(page, [NAMES[1]], [FILE_BYTES[1]])
        audit.click(page, "params")
        page.locator('[data-config="copies"]').fill("2")
        page.locator('[data-config="copies"]').press("Tab")
        audit.click(page, "saveRow")
        expected = stored(page)["rows"]
        assert expected[-1]["cfg"]["sku"] == "10335"
        assert audit.state(page)["total"]["known"] == 1870
        for root in (old, candidate):
            reload_source(audit, page, root)
            assert stored(page)["rows"] == expected
            expect(page.locator(".cartline")).to_have_count(4)
            assert audit.state(page)["total"]["known"] == 1870
        audit.shot(page, "433-full-cart-roundtrip")

        # Fully selected active mug: preserve the exact SKU and quantity too.
        audit.click(page, "new")
        page.locator('[data-service="mugs"]').click()
        audit.click(page, "params")
        page.locator("#mug-search").fill("21371")
        page.locator('[data-set="sku"][data-value="21371"]').click()
        page.locator('[data-config="copies"]').fill("3")
        page.locator('[data-config="copies"]').press("Tab")
        active = stored(page)["active"]
        for root in (old, candidate):
            reload_source(audit, page, root)
            assert stored(page)["active"] == active
            audit.click(page, "params")
            expect(page.locator('[data-config="copies"]')).to_have_value("3")
            expect(page.locator(".mugchosen")).to_contain_text("21371")


def pending_mug(audit, candidate, old):
    for mode in ("old-render", "old-save-and-clear"):
        audit.root = candidate
        with audit.session() as (_, page):
            audit.open(page)
            page.locator('[data-service="mugs"]').click()
            audit.click(page, "params")
            page.locator('[data-config="copies"]').fill("3")
            page.locator('[data-config="copies"]').press("Tab")
            page.locator('[data-config="notes"]').fill(NOTE)
            page.locator('[data-config="notes"]').press("Tab")
            assert stored(page)["mugPending"] is True
            assert "active" not in stored(page)
            reload_source(audit, page, candidate)
            assert audit.state(page)["cfg"]["sku"] == ""
            assert audit.state(page)["cfg"]["copies"] == 3
            audit.click(page, "params")
            expect(page.locator('[data-action="saveRow"]')).to_be_disabled()
            expect(page.locator('[data-config="notes"]')).to_have_value("")

            reload_source(audit, page, old)
            assert stored(page).get("mugPending") is None
            assert stored(page)["rows"] == []
            assert page.evaluate("key => sessionStorage.getItem(key) !== null", PENDING)
            if mode == "old-save-and-clear":
                # The old UI writes a new active draft, then explicitly discards
                # it using its ordinary Cart → Add service route.
                page.locator('[data-service="photos"]').click()
                audit.click(page, "params")
                page.locator('[data-config="copies"]').fill("9")
                page.locator('[data-config="copies"]').press("Tab")
                assert stored(page)["active"]["cfg"]["copies"] == 9
                audit.click(page, "back")
                audit.click(page, "back")
                # The old service screen has both a main and a footer Cart.
                assert audit.state(page)["step"] == 0
                page.locator('#pro-footer [data-action="cart"]').click()
                audit.click(page, "new")
                assert stored(page) == {"version": 2, "rows": []}
            reload_source(audit, page, candidate)
            assert audit.state(page)["active"] is False
            assert audit.state(page)["cart"] == []
            expect(page.locator("#pro-main")).to_contain_text("Незавершённый выбор кружки задайте заново")
            assert page.evaluate("key => sessionStorage.getItem(key)", PENDING) is None
            audit.shot(page, "433-pending-mug-" + mode)


def documents(audit, candidate):
    audit.root = candidate
    with audit.session() as (_, page):
        audit.open(page)
        page.locator('[data-service="documents"]').click()
        add_files(page, [NAMES[0]], [FILE_BYTES[0]])
        audit.click(page, "params")
        field = page.locator('[data-config="pages"]')
        expect(page.locator("#pro-pages-help")).to_be_visible()
        assert "pro-pages-help" in field.get_attribute("aria-describedby").split()
        for value in ("", "Все", " все ", "1, 3 – 5"):
            field.fill(value)
            field.press("Tab")
            expect(field).to_have_attribute("aria-invalid", "false")
            assert audit.state(page)["cfg"]["pages"] == ("1,3-5" if "1" in value else "")
        field.fill("6-2")
        field.press("Tab")
        expect(field).to_have_attribute("aria-invalid", "true")
        audit.click(page, "saveRow")
        assert audit.state(page)["cart"] == []
        field.fill("Все")
        field.press("Tab")
        page.locator('[data-config="lam"]').fill("2")
        page.locator('[data-config="lam"]').press("Tab")
        expect(page.locator("#pro-quote-slot")).to_contain_text("300 ₽")
        page.locator('[data-set="docFormat"][data-value="A3"]').click()
        expect(page.locator('[data-config="lam"]').locator("..")).to_contain_text("Ламинация A3")
        expect(page.locator('[data-config="lam"]')).to_have_value("2")
        expect(page.locator("#pro-quote-slot")).to_contain_text("цену уточним")
        audit.shot(page, "433-documents-a3-lamination-pages")
        audit.click(page, "saveRow")
        audit.click(page, "review")
        text = page.locator("#pro-order-text").input_value()
        assert "Все страницы" in text and "Ламинация 2 лист. A3 — цену уточним" in text


def quota(audit, candidate):
    audit.root = candidate
    size = 25 * 1024 * 1024
    padded = SMALL_PNG + b"\x00" * (size - len(SMALL_PNG))
    # Playwright caps a batch of in-memory payloads at 50 MiB. Local paths use
    # the native input without that RPC buffer cap: keep all four real 25 MiB
    # files in one selection, not smaller fixtures or fabricated size metadata.
    with tempfile.TemporaryDirectory(prefix="fm433-quota-") as folder, audit.session() as (_, page):
        paths = [Path(folder) / name for name in NAMES]
        for file in paths:
            file.write_bytes(padded)
            assert file.stat().st_size == size
        assert sum(file.stat().st_size for file in paths) == 100 * 1024 * 1024
        page.set_default_timeout(30000)
        audit.open(page)
        page.locator('[data-service="photos"]').click()
        page.locator("#pro-files").set_input_files(paths)
        expect(page.locator(".filecard")).to_have_count(4, timeout=30000)
        expect(page.locator('[data-action="params"]')).to_be_enabled(timeout=30000)
        expect(page.locator(".filecard .fileinfo small")).to_have_text(["25600 КиБ"] * 4)
        audit.click(page, "params")
        audit.click(page, "saveRow")
        audit.click(page, "edit")
        assert audit.state(page)["step"] == 2
        expect(page.locator(".filecard")).to_have_count(4)
        page.locator('[data-action="removeFile"][data-index="3"]').click()
        expect(page.locator(".filecard")).to_have_count(3)
        assert audit.state(page)["cart"][0]["actualFiles"] == 4, "Unsaved removal changed the saved cart"
        audit.click(page, "editFiles")
        assert audit.state(page)["step"] == 1
        expect(page.locator("#pro-files")).to_be_visible()
        replacement = Path(folder) / "FM_TEST_NE_PRINT_REPLACEMENT_433.png"
        replacement.write_bytes(padded)
        assert replacement.stat().st_size == size
        page.locator("#pro-files").set_input_files(replacement)
        expect(page.locator(".filecard")).to_have_count(4, timeout=30000)
        expect(page.locator('[data-action="params"]')).to_be_enabled(timeout=30000)
        expect(page.locator(".filecard .fileinfo small")).to_have_text(["25600 КиБ"] * 4)
        assert audit.state(page)["actualFiles"] == 4
        audit.click(page, "params")
        audit.click(page, "saveRow")
        assert audit.state(page)["cart"][0]["actualFiles"] == 4
        audit.click(page, "review")
        text = page.locator("#pro-order-text").input_value()
        assert "FM_TEST_NE_PRINT_REPLACEMENT_433.png" in text and NAMES[3] not in text
        audit.shot(page, "433-quota-replaced-at-100-mib")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--old-ref", default=OLD)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser-executable", type=Path)
    args = parser.parse_args()
    candidate = args.root.resolve()
    output = args.output.resolve() if args.output else Path(tempfile.mkdtemp(prefix="fm433-ui-"))
    if output.is_relative_to(candidate):
        raise SystemExit("Keep evidence outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    report = {"status": "INCOMPLETE", "scope": __doc__}
    started, audit = time.monotonic(), None
    try:
        with old_source(candidate, None, args.old_ref) as (old, commit), sync_playwright() as pw:
            report["old_commit"] = commit
            report["candidate_commit"] = subprocess.check_output(["git", "-C", str(candidate), "rev-parse", "HEAD"], text=True).strip()
            report["source_sha256"] = {name: hashlib.sha256((candidate / name).read_bytes()).hexdigest()
                                       for name in ("assets/smart-order/model.js", "assets/smart-order/ui.js", "assets/smart-order/smart.css")}
            browser = pw.chromium.launch(executable_path=existing_browser(pw, args.browser_executable), headless=True,
                args=["--disable-background-networking", "--host-resolver-rules=MAP screamble123h.github.io ~NOTFOUND, MAP fotomag-izhevsk.dynv6.net ~NOTFOUND"])
            try:
                audit = Audit(browser, candidate, output)
                audit.check("433-old-new-old-new-cart", lambda: roundtrip(audit, candidate, old))
                audit.check("433-pending-mug-fail-closed", lambda: pending_mug(audit, candidate, old))
                audit.check("433-documents-lamination-pages", lambda: documents(audit, candidate))
                audit.check("433-quota-real-100-mib", lambda: quota(audit, candidate))
                assert not audit.errors and not audit.blocked, (audit.errors, audit.blocked)
                assert all(r["method"] in ("GET", "HEAD") for r in audit.requests)
                report["status"] = "PASS"
            finally:
                browser.close()
    except Exception as error:
        report["status"] = "FAIL" if audit else "BLOCKED"
        report["failure"] = str(error)
        raise
    finally:
        report["seconds"] = round(time.monotonic() - started, 3)
        if audit:
            report.update({"checks": audit.rows, "javascript_errors": audit.errors, "blocked_requests": audit.blocked,
                           "request_count": len(audit.requests), "screenshots": audit.screenshots})
        destination = output / "SMART433_BROWSER.json"
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"status": report["status"], "report": str(destination)}))


if __name__ == "__main__":
    main()
