"""UI acceptance of the audit fixes using existing isolated browser fixtures.

All HTTP is served from candidate/archived source at the reviewed origins.
No live receiver, external message, upload or production browser is used.
"""
import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from test_smart_order_431 import ROOT, PUBLIC
from test_smart_order_432 import Audit, existing_browser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser-executable", type=Path)
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    assert not output.is_relative_to(root), "Evidence must stay outside the checkout"
    output.mkdir(parents=True, exist_ok=True)
    report = {"status": "INCOMPLETE", "checks": [], "scope": "Real UI, isolated HTTP; no live orders or messages"}
    report["commit"] = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    report["working_tree_dirty"] = bool(subprocess.check_output(["git", "-C", str(root), "status", "--porcelain"], text=True).strip())
    paths = ["index.html", "assets/direct-upload.js", "assets/mugs.js", "assets/smart-order/model.js", "assets/smart-order/ui.js"]
    report["source_sha256"] = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in paths}
    started = time.monotonic()
    audit = None

    def done(name, **details):
        report["checks"].append({"id": name, "status": "PASS", **details})
        print("PASS " + name, flush=True)

    def shot(page, name):
        page.screenshot(path=str(output / (name + ".jpg")), type="jpeg", quality=86)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=existing_browser(pw, args.browser_executable),
                                         headless=True, args=["--disable-background-networking"])
            audit = Audit(browser, root, output)

            with audit.session() as (context, page):
                page.goto(PUBLIC + "#send-files", wait_until="domcontentloaded")
                expect(page.locator("#upload-kind")).to_be_attached()
                page.locator('[data-upload-choice="photos"]').click()
                page.locator("#print-photos-format").select_option("15x21")
                page.locator("#print-photos-paper").select_option("matte")
                page.locator("#print-photos-framing").select_option("crop")
                page.locator("#print-photos-copies").fill("7")
                page.locator("#upload-comment").fill("FM_TEST: пожелание для повторного ввода")
                page.locator("#upload-recheck").click()
                assert len(context.pages) == 1, "The first action must only show the warning"
                expect(page.locator("#upload-local-box")).to_be_visible()
                settings = page.locator("#upload-local-settings").input_value()
                assert all(x in settings for x in ("15×21", "Матовая", "7", "FM_TEST: пожелание"))
                expect(page.locator("#upload-recheck")).to_contain_text("заново")
                page.locator("#upload-local-box").scroll_into_view_if_needed()
                shot(page, "433-agfa-warning-before-opening")
                with page.expect_popup() as opened:
                    page.locator("#upload-recheck").click()
                target = opened.value
                target.wait_for_load_state("domcontentloaded")
                expect(target.locator("#upload-kind")).to_have_value("photos")
                assert parse_qs(urlsplit(target.url).query) == {"kind": ["photos"]}
                expect(target.locator("#print-photos-format")).to_have_value("")
                expect(target.locator("#upload-comment")).to_have_value("")
                expect(target.locator("#upload-consent")).not_to_be_checked()
                expect(page.locator("#print-photos-copies")).to_have_value("7")
                expect(page.locator("#upload-comment")).to_have_value("FM_TEST: пожелание для повторного ввода")
                done("legacy-agfa-explicit-handoff", first_click_opens_tab=False, source_preserved=True,
                     parameters_require_manual_entry=True, pii_in_url=False)

            with audit.session() as (_, page):
                page.goto(PUBLIC + "mugs.html?sku=classic", wait_until="domcontentloaded")
                expect(page.locator("#stepLabel")).to_have_text("ШАГ 3 ИЗ 4")
                page.locator("#forwardBtn").click()
                page.locator('[data-channel="mail"]').click()
                page.locator("#quantity").fill("1000")
                page.locator("#comment").click()
                expect(page.locator("#quantity")).to_have_value("1000")
                expect(page.locator("#quantity")).to_have_attribute("aria-invalid", "true")
                expect(page.locator("[data-copy]")).to_be_disabled()
                expect(page.locator("#forwardBtn")).to_be_disabled()
                page.reload()
                expect(page.locator("#quantity")).to_have_value("1000")
                expect(page.locator("#quantityError")).to_be_visible()
                page.locator("#quantity").scroll_into_view_if_needed()
                shot(page, "433-quantity-kept-invalid")
                page.locator("#quantity").fill("2")
                expect(page.locator("#quantity")).to_have_attribute("aria-invalid", "false")
                expect(page.locator("[data-copy]")).to_be_enabled()
                expect(page.locator("#requestText")).to_have_value(re.compile("Количество: 2 шт"))
                done("mug-invalid-quantity-persists", raw_invalid="1000", reload_kept_invalid=True)

            with audit.session() as (_, page):
                page.goto(PUBLIC + "#help", wait_until="domcontentloaded")
                body = page.locator("#sheet-body")
                expect(body).to_be_visible()
                for item in body.locator("summary").all():
                    item.click()
                text = body.inner_text()
                assert "нет онлайн-оплаты и собственной корзины" not in text
                assert "Прикрепить исходное фото здесь" not in text
                assert "Smart Order" in text and "AGFA" in text
                body.locator("summary").first.scroll_into_view_if_needed()
                shot(page, "433-current-faq")
                done("faq-current-actions")

            assert not audit.errors, audit.errors
            assert not audit.blocked, audit.blocked
            assert all(r["method"] in ("GET", "HEAD") for r in audit.requests)
            report["status"] = "PASS"
            browser.close()
    except Exception as exc:
        report["status"] = "FAIL"
        report["failure"] = str(exc)
        raise
    finally:
        report["seconds"] = round(time.monotonic() - started, 3)
        if audit:
            report["js_errors"] = audit.errors
            report["blocked_requests"] = audit.blocked
            report["requests"] = len(audit.requests)
        (output / "AUDIT433_BROWSER.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": report["status"], "report": str(output / "AUDIT433_BROWSER.json")}))


if __name__ == "__main__":
    main()
