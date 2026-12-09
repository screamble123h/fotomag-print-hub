"""Wi-Fi 4.3.4 acceptance with real UI and intercepted official-origin HTTP.

Run only in the project's browser CI or a permitted developer environment.
No live orders, network changes, installed helper, message or physical device.
Clipboard success uses the real browser API; rejection/absence are explicit
test doubles. QR bytes are compared with the previously decoded 4.3.3 asset.
"""
import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit, unquote

from playwright.sync_api import expect, sync_playwright
from test_responsive import assert_no_horizontal_overflow, assert_sheet_layout
from test_smart_order_431 import LAN, PUBLIC, ROOT, SMART, WIDTHS
from test_smart_order_432 import Audit, existing_browser

KEY = "fotomag.smart.pro.42"
SUCCESS = "Пароль скопирован. Откройте настройки Wi-Fi, выберите AGFA и вставьте пароль"
FAILURE = "Не удалось скопировать. Откройте настройки Wi-Fi, выберите AGFA и введите пароль 00001111."
# Published ACCEPTANCE.md records both this exact asset and its decoded payload.
QR_SHA256 = "63e26b1c860f3811d79765b88e01b9d9889d41112f7e1996e8dfe24a4aaeb9bb"
QR_PAYLOAD = "WIFI:T:WPA;S:AGFA;P:00001111;;"


def saved(page):
    return page.evaluate("key => sessionStorage.getItem(key)", KEY)


def grant_clipboard(context):
    context.grant_permissions(["clipboard-read", "clipboard-write"], origin=urlsplit(PUBLIC).scheme + "://" + urlsplit(PUBLIC).netloc)


def focus_visible(control):
    expect(control).to_be_focused()
    assert control.evaluate("e => e.matches(':focus-visible') && getComputedStyle(e).outlineStyle !== 'none' && parseFloat(getComputedStyle(e).outlineWidth) >= 2"), "No visible keyboard focus"


def open_wifi(page):
    trigger = page.locator(".fm-head-actions .fm-wifi")
    trigger.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#sheet-title")).to_have_text("Бесплатный Wi‑Fi")
    expect(page.locator("#sheet-close")).to_be_focused()
    return trigger


def wifi_layout(audit, width):
    with audit.session(width=width) as (context, page):
        grant_clipboard(context)
        page.goto(PUBLIC, wait_until="domcontentloaded")
        # A real previously selected service option must survive another panel.
        page.locator("#quick-id-photo").click()
        page.locator('[data-format="4x6"]').click()
        page.locator("#sheet-close").click()
        trigger = open_wifi(page)
        copy, hint, order = (page.locator(selector) for selector in ("#wifi-connect", "#wifi-connect-help", "#wifi-order"))
        expect(page.locator("#wifi-open-settings")).to_be_hidden()
        expect(copy).to_have_text("Скопировать пароль AGFA")
        expect(hint).to_have_attribute("role", "status")
        expect(hint).to_have_attribute("aria-live", "polite")
        expect(hint).to_have_attribute("aria-atomic", "true")
        expect(hint).to_be_empty()
        expect(page.locator(".wifi-creds")).to_contain_text("AGFA")
        expect(page.locator(".wifi-creds")).to_contain_text("00001111")
        expect(page.locator(".wifi-qr")).to_have_attribute("src", "assets/wifi-agfa.svg")
        expect(page.locator(".wifi-qr-label")).to_contain_text("С другого телефона наведите камеру на QR-код и подтвердите подключение")
        expect(order).to_have_text("Вернуться к заказу")
        expect(order).to_have_attribute("href", "assets/smart-order/index.html")
        assert order.get_attribute("data-action") is None, "Return must not invoke legacy automatic LAN opening"
        assert_no_horizontal_overflow(page)
        qr = page.locator(".wifi-qr")
        qr.scroll_into_view_if_needed()
        assert qr.evaluate("e => e.complete && e.naturalWidth > 0 && e.getBoundingClientRect().width >= 180"), "QR missing or too small"
        if width in (390, 768):
            audit.shot(page, f"434-wifi-{width}-qr")

        # Native dialog sequence: close -> copy -> return; Escape restores opener.
        page.locator("#sheet-close").focus()
        page.keyboard.press("Tab")
        focus_visible(copy)
        page.keyboard.press("Enter")
        expect(hint).to_have_text(SUCCESS)
        assert page.evaluate("() => navigator.clipboard.readText()") == "00001111"
        assert len(context.pages) == 1, "Copying must not navigate or open AGFA"
        assert "Вы подключены" not in page.locator(".wifi-panel").inner_text()
        page.keyboard.press("Tab")
        focus_visible(order)
        assert_sheet_layout(page, "#wifi-connect", "#wifi-order")
        if width in (390, 768):
            hint.scroll_into_view_if_needed()
            audit.shot(page, f"434-wifi-{width}-copied")
            before = page.locator(".wifi-same-phone").evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
            page.evaluate("document.documentElement.style.fontSize = '200%'")
            after = page.locator(".wifi-same-phone").evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
            assert after >= before * 1.95, ("Wi-Fi instructions did not enlarge", before, after)
            assert_sheet_layout(page, "#wifi-connect", "#wifi-order")
            page.evaluate("document.documentElement.style.fontSize = ''")

        page.keyboard.press("Escape")
        expect(page.locator("#sheet")).not_to_be_visible()
        expect(trigger).to_be_focused()
        page.locator("#quick-id-photo").click()
        expect(page.locator('[data-format="4x6"]')).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#id-format-summary")).to_contain_text("4×6")
        audit.screen_checks.append({"width": width, "keyboard": "PASS", "overflow": False,
                                    "text_200_percent_checked": width in (390, 768)})


def android_settings_handoff(audit):
    # Emulated UA checks the link and in-page fallback only; the physical
    # Android OS must separately prove that the browser resolves the activity.
    with audit.session(width=390) as (context, page):
        page.add_init_script("Object.defineProperty(navigator,'userAgent',{get:()=> 'Mozilla/5.0 (Linux; Android 16) Chrome/145.0 Mobile Safari/537.36'})")
        grant_clipboard(context)
        page.goto(PUBLIC, wait_until="domcontentloaded")
        page.locator("#quick-id-photo").click()
        page.locator('[data-format="4x6"]').click()
        page.locator("#sheet-close").click()
        open_wifi(page)
        launch=page.locator("#wifi-open-settings")
        expect(launch).to_be_visible()
        expect(launch).to_have_text("Подключиться к Wi-Fi")
        href=launch.get_attribute("href")
        assert href.startswith("intent:#Intent;action=android.settings.WIFI_SETTINGS;category=android.intent.category.BROWSABLE;"), href
        assert unquote(href.split("S.browser_fallback_url=",1)[1].split(";end",1)[0]) == PUBLIC + "#wifi-help"
        assert_sheet_layout(page, "#wifi-open-settings", "#wifi-connect", "#wifi-order")
        page.locator("#wifi-connect").click()
        expect(page.locator("#wifi-connect-help")).to_have_text(SUCCESS)
        assert page.evaluate("navigator.clipboard.readText()") == "00001111"
        # Model only the same-document browser fallback; not a native launch.
        page.evaluate("window.__fmWifiDocument = true; location.hash = '#wifi-help'")
        expect(page.locator("#sheet")).to_be_visible()
        assert page.evaluate("window.__fmWifiDocument") is True
        expect(page.locator("#wifi-open-settings")).to_be_visible()
        assert "Вы подключены" not in page.locator(".wifi-panel").inner_text()
        page.locator("#sheet-close").click()
        page.locator("#quick-id-photo").click()
        expect(page.locator('[data-format="4x6"]')).to_have_attribute("aria-pressed","true")


def clipboard_fallback(audit):
    with audit.session() as (context, page):
        grant_clipboard(context)
        page.goto(PUBLIC + "#wifi", wait_until="domcontentloaded")
        button, hint = page.locator("#wifi-connect"), page.locator("#wifi-connect-help")
        button.click()
        expect(hint).to_have_text(SUCCESS)
        # Rejection after a successful copy must replace the old success state.
        page.evaluate("""() => {
          window.__wifi434Clipboard = navigator.clipboard;
          Object.defineProperty(navigator, 'clipboard', {configurable:true,
            value:{writeText:() => Promise.reject(new DOMException('Denied by test', 'NotAllowedError'))}});
        }""")
        button.click()
        expect(hint).to_have_text(FAILURE)
        expect(hint).not_to_contain_text("Пароль скопирован")
        expect(page.locator(".wifi-creds")).to_contain_text("00001111")
        hint.scroll_into_view_if_needed()
        audit.shot(page, "434-wifi-clipboard-denied")
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable:true, value:undefined})")
        button.click()
        expect(hint).to_have_text(FAILURE)
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable:true, value:window.__wifi434Clipboard})")
        button.click()
        expect(hint).to_have_text(SUCCESS)
        assert page.evaluate("navigator.clipboard.readText()") == "00001111"
        assert len(context.pages) == 1


def cart_return_and_handoff(audit):
    with audit.session() as (context, page):
        grant_clipboard(context)
        audit.open(page)
        page.locator('[data-service="photos"]').click()
        audit.add_file(page, name="FM_TEST_NE_PRINT_434.png")
        audit.click(page, "params")
        page.locator('[data-set="format"][data-value="15x21"]').click()
        page.locator('[data-set="paper"][data-value="Матовая"]').click()
        page.locator('[data-config="copies"]').fill("7")
        page.locator('[data-config="copies"]').press("Tab")
        audit.click(page, "saveRow")
        before = saved(page)
        assert before and len(json.loads(before)["rows"]) == 1
        page.get_by_role("link", name="На главную", exact=False).click()
        expect(page.locator(".fm-wifi")).to_be_visible()
        assert saved(page) == before
        trigger = open_wifi(page)
        page.locator("#wifi-connect").click()
        expect(page.locator("#wifi-connect-help")).to_have_text(SUCCESS)
        assert saved(page) == before
        page.keyboard.press("Escape")
        expect(trigger).to_be_focused()
        assert saved(page) == before, "Closing Wi-Fi modified the cart"
        open_wifi(page)
        page.locator("#wifi-order").click()
        expect(page).to_have_url(SMART)
        page.wait_for_function("() => Boolean(window.FMProState)")
        state = audit.state(page)
        assert not state["draftBroken"] and state["pendingEntry"] is None
        assert state["step"] == 3 and len(state["cart"]) == 1
        assert saved(page) == before
        row = state["cart"][0]
        assert row["service"] == "photos" and row["fileCount"] == 1 and row["actualFiles"] == 0
        assert (row["cfg"]["format"], row["cfg"]["paper"], row["cfg"]["copies"]) == ("15x21", "Матовая", 7)
        expect(page.locator(".cartline")).to_contain_text("выбрать заново")
        expect(page.locator("#pro-main")).to_contain_text("Файлы и пожелания укажите заново")
        audit.shot(page, "434-returned-cart-parameters-retained")

        # Ordinary navigation intentionally loses in-memory file bytes. Restore
        # them through UI before testing the existing guarded delivery route.
        page.locator('[data-action="edit"]').click()
        audit.add_file(page, name="FM_TEST_NE_PRINT_434.png")
        audit.click(page, "params")
        expect(page.locator('[data-config="copies"]')).to_have_value("7")
        audit.click(page, "saveRow")
        audit.click(page, "review")
        assert len(context.pages) == 1
        expect(page.locator("#pro-main")).to_contain_text("После перехода выберите файлы заново")
        expect(page.locator("#pro-order-text")).to_have_value(re.compile("15×21.*Матовая", re.S))
        audit.click(page, "send")
        assert len(context.pages) == 1, "Selecting delivery must not automatically open AGFA"
        expect(page.locator("#pro-main")).to_contain_text("Вложения выберите заново")
        audit.click(page, "copy")
        copied = page.evaluate("navigator.clipboard.readText()")
        assert "15×21" in copied and "Матовая" in copied and "7" in copied
        with page.expect_popup() as opened:
            audit.click(page, "transfer")
        target = opened.value
        expect(target).to_have_url(LAN + "assets/smart-order/receive.html")
        expect(target.locator("#receive-summary")).to_be_visible()
        expect(target.locator("#receive-fields")).to_contain_text("15×21")
        expect(target.locator("#receive-fields")).to_contain_text("Матовая")
        expect(target.locator("#receive-accept")).to_be_enabled()
        assert target.evaluate("sessionStorage.getItem('fotomag.order.v1')") is None, "Import must wait for explicit confirmation"
        target.locator("#receive-accept").click()
        expect(target.locator("#print-photos-copies")).to_have_value("7")
        expect(target.locator("#print-photos-format")).to_have_value("15x21")
        expect(target.locator("#upload-consent")).not_to_be_checked()
        assert audit.state(page)["cart"][0]["actualFiles"] == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser-executable", type=Path)
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    assert not output.is_relative_to(root), "Evidence must remain outside source/public inventory"
    output.mkdir(parents=True, exist_ok=True)
    paths = ("index.html", "assets/app-shell.js", "assets/client-tools.js", "assets/app-shell.css", "assets/wifi-agfa.svg",
             "assets/smart-order/ui.js", "assets/smart-order/transfer.js")
    report = {"status": "INCOMPLETE", "scope": "Browser UI with isolated HTTP; no live orders or Wi-Fi changes",
              "physical_android": "NOT_TESTED", "physical_iphone": "NOT_TESTED",
              "commit": subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip(),
              "working_tree_dirty": bool(subprocess.check_output(["git", "-C", str(root), "status", "--porcelain"], text=True).strip()),
              "source_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in paths}}
    started, audit = time.monotonic(), None
    try:
        assert report["source_sha256"]["assets/wifi-agfa.svg"] == QR_SHA256, "Approved Wi-Fi QR bytes changed; re-decode before acceptance"
        report["qr"] = {"status": "PASS", "method": "Exact SHA-256 match to previously decoded 4.3.3 QR", "payload": QR_PAYLOAD}
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=existing_browser(pw, args.browser_executable),
                                         headless=True, args=["--disable-background-networking"])
            audit = Audit(browser, root, output)
            for width in WIDTHS:
                audit.check(f"434-wifi-layout-keyboard-copy-{width}", lambda width=width: wifi_layout(audit, width))
            audit.check("434-android-intent-and-same-document-fallback", lambda: android_settings_handoff(audit))
            audit.check("434-clipboard-rejection-absence-recovery", lambda: clipboard_fallback(audit))
            audit.check("434-cart-return-and-explicit-agfa-confirmation", lambda: cart_return_and_handoff(audit))
            assert not audit.errors, audit.errors
            assert not audit.blocked, audit.blocked
            assert all(r["method"] in ("GET", "HEAD") for r in audit.requests)
            report["status"] = "PASS"
            browser.close()
    except Exception as exc:
        report.update(status="FAIL", failure=str(exc))
        raise
    finally:
        report["seconds"] = round(time.monotonic() - started, 3)
        if audit:
            report.update(checks=audit.rows, screenshots=audit.screenshot_checks, layouts=audit.screen_checks,
                          js_errors=audit.errors, blocked_requests=audit.blocked, request_count=len(audit.requests))
        path = output / "WIFI434_BROWSER.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": report["status"], "report": str(path)}))


if __name__ == "__main__":
    main()
