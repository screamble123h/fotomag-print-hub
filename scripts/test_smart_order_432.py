"""Focused Smart Order 4.3.2 browser regressions, using the 4.3.1 harness.

All HTTP is fulfilled from checked-out source. No live receiver, delivery,
external message, customer file or printer is involved. Evidence stays outside
the repository. The separate 432 SW test exercises a real loopback worker.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from test_smart_order_431 import (
    Audit as BaseAudit, LOW_PNG, PDF, PNG, PUBLIC, ROOT, SMART, WIDTHS,
    fragment, neutral_png,
)

FILE_NAMES = tuple("FM_TEST_NE_PRINT_432_" + name + ".png" for name in "ABCD")
FILE_COLORS = ((237, 211, 60), (40, 160, 90), (190, 60, 110), (50, 110, 210))
FILE_BYTES = tuple(neutral_png(600, 900, color) for color in FILE_COLORS)
SMALL_PNG = neutral_png(16, 24)


def payload(name, buffer=PNG, mime="image/png"):
    return {"name": name, "mimeType": mime, "buffer": buffer}


def existing_browser(playwright, explicit=None):
    """Use an already installed executable; this script never installs one."""
    candidates = [explicit] if explicit else [shutil.which(x) for x in ("google-chrome", "chromium", "chrome")]
    if not explicit and os.name == "nt":
        candidates += [Path(os.environ[key]) / "Google/Chrome/Application/chrome.exe"
                       for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if os.environ.get(key)]
    if not explicit:
        candidates.append(playwright.chromium.executable_path)
    found = next((str(x) for x in candidates if x and Path(x).is_file()), None)
    if not found:
        raise RuntimeError("No existing Chrome/Chromium executable; use --browser-executable. No installation attempted.")
    return found


class Audit(BaseAudit):
    @contextmanager
    def session(self, width=390, height=844):
        context = self.browser.new_context(viewport={"width": width, "height": height}, service_workers="block")
        context.set_default_timeout(7000)
        context.set_default_navigation_timeout(15000)
        context.route("**/*", self.serve)
        context.on("page", lambda p: p.on("pageerror", lambda error: self.errors.append(str(error))))
        def dialog_handler(dialog):
            if dialog.type == "beforeunload":
                dialog.accept()  # Intentional reload/leave is part of these tests.
            else:
                self.errors.append("Unexpected browser dialog: " + dialog.type)
                dialog.dismiss()
        context.on("dialog", dialog_handler)
        page = context.new_page()
        try:
            yield context, page
        except Exception:
            try:
                filename = "432-failure-" + str(self.current_check) + ".jpg"
                page.screenshot(path=str(self.output / filename), type="jpeg", quality=82, timeout=4000)
                self.screenshots.append(filename)
                self.screenshot_checks.append({"file": filename, "check": self.current_check, "viewport": page.viewport_size})
                self.measurements.append({"check": self.current_check, "failure_state": self.state(page)})
            except Exception:
                pass
            raise
        finally:
            context.close()

    def check(self, name, fn):
        start = time.monotonic()
        self.current_check = name
        try:
            fn()
        except Exception as error:
            self.rows.append({"id": name, "status": "FAIL", "seconds": round(time.monotonic() - start, 3),
                              "error": str(error)})
            raise
        self.rows.append({"id": name, "status": "PASS", "seconds": round(time.monotonic() - start, 3)})
        print("PASS " + name, flush=True)

    def add_many(self, page, names=FILE_NAMES, buffers=FILE_BYTES):
        count = self.state(page)["actualFiles"] + len(names)
        page.locator("#pro-files").set_input_files([payload(name, body) for name, body in zip(names, buffers)])
        page.wait_for_function("n => FMProState.read().actualFiles === n && document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'", arg=count)
        expect(page.locator(".filecard")).to_have_count(count)

    def full_shot(self, page, name):
        # Reuse the settled-font/image capture, then retain the complete page
        # for long order evidence. This does not change the product's layout.
        self.shot(page, name)
        page.screenshot(path=str(self.output / (name + ".jpg")), type="jpeg", quality=82, full_page=True)
        self.screenshot_checks[-1]["full_page"] = True

    def reachable(self, page, locator, label, allow_disabled=False):
        """Measure the actual target and hit-test it after normal scrolling."""
        expect(locator).to_be_visible()
        if not allow_disabled:
            expect(locator).to_be_enabled()
        locator.scroll_into_view_if_needed()
        geometry = locator.evaluate("""e => {
          const r=e.getBoundingClientRect(), x=r.left+r.width/2, y=r.top+r.height/2;
          const hit=document.elementFromPoint(x,y);
          return {left:r.left,top:r.top,right:r.right,bottom:r.bottom,width:r.width,height:r.height,
            viewportWidth:innerWidth,viewportHeight:innerHeight,unobscured:hit===e||e.contains(hit)};
        }""")
        assert geometry["width"] >= 24 and geometry["height"] >= 24, (label, "small target", geometry)
        assert geometry["left"] >= -1 and geometry["right"] <= geometry["viewportWidth"] + 1, (label, geometry)
        assert geometry["top"] >= -1 and geometry["bottom"] <= geometry["viewportHeight"] + 1, (label, geometry)
        assert geometry["unobscured"], (label, "target covered by another element", geometry)
        if not allow_disabled:
            locator.click(trial=True)
        self.measurements.append({"check": self.current_check, "target": label, "geometry": geometry})
        return geometry

    def pointer_once(self, page, locator, label):
        # No locator.click retries: a blur-driven rerender must not eat down/up.
        box = self.reachable(page, locator, label)
        page.mouse.click((box["left"] + box["right"]) / 2, (box["top"] + box["bottom"]) / 2)

    def layout(self, page, name, width):
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1"), (name, width, "horizontal overflow")
        action = page.locator("#pro-footer button").first
        if action.count():
            self.reachable(page, action, name + " primary action", allow_disabled=action.is_disabled())
        else:
            self.reachable(page, page.locator('[data-action="copy"]'), name + " copy action")
        # A disabled primary action before selecting a mug is intentional; the
        # model picker must still be operable at every configured viewport.
        search = page.locator("#mug-search")
        if search.count():
            self.reachable(page, search, name + " search")
        self.screen_checks.append({"screen": name, "width": width, "height": page.viewport_size["height"],
                                   "check": self.current_check, "status": "PASS", "hit_tested": True})
        if width == 390:
            self.shot(page, name)

    def assert_invalid(self, page, field, raw, key):
        expect(field).to_have_value(raw)
        expect(field).to_have_attribute("aria-invalid", "true")
        error_id = "pro-error-" + key
        described = (field.get_attribute("aria-describedby") or "").split()
        assert error_id in described, (key, "inline error is not associated with input", described)
        error = page.locator("#" + error_id)
        expect(error).to_be_visible()
        assert error.inner_text().strip(), (key, "empty inline error")
        assert self.state(page)["step"] == 2

    @staticmethod
    def assert_valid(page, field, key):
        assert field.get_attribute("aria-invalid") in (None, "false")
        error = page.locator("#pro-error-" + key)
        assert not error.count() or not error.is_visible() or not error.inner_text().strip()

    def save_must_be_blocked(self, page):
        before = self.state(page)["cart"]
        action = page.locator('[data-action="saveRow"]')
        if not action.is_disabled():
            self.pointer_once(page, action, "invalid form save attempt")
        assert self.state(page)["step"] == 2, "Invalid input advanced to cart"
        assert self.state(page)["cart"] == before, "Invalid input changed the saved cart"

    @staticmethod
    def assert_tab_advanced(page, field):
        field.press("Tab")
        assert not field.evaluate("e => e === document.activeElement"), "Tab stayed in edited input"
        assert page.evaluate("() => document.activeElement?.tagName !== 'BODY'"), "Tab focus fell to BODY"

    def native_history(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("id", {"idFormat": "4x6"}))
            self.add_file(page, "FM_TEST_NE_PRINT_ID_432.png")
            self.click(page, "params")
            page.go_back(wait_until="domcontentloaded")
            page.wait_for_function("() => window.FMProState?.read().step === 1")
            state = self.state(page)
            assert state["service"] == "id" and state["cfg"]["idFormat"] == "4x6"
            assert state["fileCount"] == state["actualFiles"] == 1
            expect(page.locator(".filecard")).to_contain_text("FM_TEST_NE_PRINT_ID_432.png")
            page.go_forward(wait_until="domcontentloaded")
            page.wait_for_function("() => window.FMProState?.read().step === 2")
            state = self.state(page)
            assert state["cfg"]["idFormat"] == "4x6" and state["actualFiles"] == 1
            expect(page.locator('[data-set="idFormat"][data-value="4x6"]')).to_have_attribute("aria-pressed", "true")
            self.shot(page, "432-history-forward-live-file")
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function("() => Boolean(window.FMProState)")
            state = self.state(page)
            assert state["step"] == 1 and state["cfg"]["idFormat"] == "4x6"
            assert state["fileCount"] == 1 and state["actualFiles"] == 0
            expect(page.locator("#pro-main")).to_contain_text("заново")
            assert "FM_TEST_NE_PRINT_ID_432.png" not in page.evaluate("() => JSON.stringify(sessionStorage)")

    def global_count_validation(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_file(page)
            self.click(page, "params")
            field = page.locator('[data-config="copies"]')
            for raw in ("0", "1000", "1.5", ""):
                field.fill(raw)
                field.press("Tab")
                self.assert_invalid(page, field, raw, "copies")
                self.save_must_be_blocked(page)
                self.assert_invalid(page, field, raw, "copies")
                # An unrelated option rerender must not silently restore 1.
                page.locator('[data-set="paper"][data-value="Матовая"]').click()
                self.assert_invalid(page, field, raw, "copies")
                assert self.state(page)["cfg"]["copies"] == 1
            self.shot(page, "432-global-count-inline-error")
            field.fill("2")
            self.assert_tab_advanced(page, field)
            self.assert_valid(page, field, "copies")
            assert self.state(page)["cfg"]["copies"] == 2
            field.fill("3")
            self.pointer_once(page, page.locator('[data-action="saveRow"]'), "first click after correcting global count")
            page.wait_for_function("() => FMProState.read().step === 3", timeout=5000)
            assert self.state(page)["cart"][0]["cfg"]["copies"] == 3
            assert self.state(page)["total"]["known"] == 105

    def history_exit_modal(self):
        with self.session() as (_, page):
            self.open(page)
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            page.locator("#mug-search").fill("21371")
            page.locator('[data-set="sku"][data-value="21371"]').click()
            opener = page.locator('[data-action="zoomMug"]')
            opener.focus()
            opener.press("Enter")
            expect(page.locator("#pro-mug-zoom")).to_be_visible()
            page.go_back(wait_until="domcontentloaded")
            expect(page.locator("#pro-mug-zoom")).to_have_count(0)
            expect(opener).to_be_focused()
            page.go_forward(wait_until="domcontentloaded")
            expect(page.locator("#pro-mug-zoom")).to_be_visible()
            expect(page.locator("#pro-mug-zoom img")).to_have_attribute("src", re.compile(r"/21371\.webp$"))
            page.keyboard.press("Escape")
            expect(page.locator("#pro-mug-zoom")).to_have_count(0)
            expect(opener).to_be_focused()
        with self.session() as (_, page):
            page.goto(PUBLIC, wait_until="domcontentloaded")
            page.locator("#quick-id-photo").click()
            page.locator("#id-extras summary").click()
            page.locator('[data-format="4x6"]').click()
            page.locator('#sheet-body a[href*="assets/smart-order/index.html"]').click()
            page.wait_for_function("() => Boolean(window.FMProState)")
            self.add_file(page, "FM_TEST_NE_PRINT_EXIT_432.png")
            self.click(page, "params")
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function("() => Boolean(window.FMProState)")
            assert self.state(page)["fileCount"] == 1 and self.state(page)["actualFiles"] == 0
            # One old in-document view may precede the entry after reload;
            # two native Back operations must leave the wizard for the main page.
            for _ in range(2):
                page.go_back(wait_until="domcontentloaded")
                if urlsplit(page.url).path == urlsplit(PUBLIC).path:
                    break
            else:
                raise AssertionError("Reloaded wizard trapped native Back instead of returning to the main page")
            expect(page.locator("#pro-main")).to_have_count(0)
            page.go_forward(wait_until="domcontentloaded")
            page.wait_for_function("() => Boolean(window.FMProState)")
            state = self.state(page)
            assert state["service"] == "id" and state["cfg"]["idFormat"] == "4x6"
            assert state["step"] == 1 and state["fileCount"] == 1 and state["actualFiles"] == 0
            expect(page.locator(".filecard")).to_have_count(0)
            expect(page.locator("#pro-main")).to_contain_text("заново")

    def individual_count_validation(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_many(page, FILE_NAMES[:2], FILE_BYTES[:2])
            self.click(page, "params")
            page.locator('[data-config="individual"]').check()
            field = page.locator('[data-file-copies="0"]')
            for raw in ("0", "1000", "1.5", ""):
                field.fill(raw)
                field.press("Tab")
                self.assert_invalid(page, field, raw, "file-0")
                self.save_must_be_blocked(page)
                self.assert_invalid(page, field, raw, "file-0")
                assert self.state(page)["copies"] == [1, 1]
            field.fill("3")
            self.assert_tab_advanced(page, field)
            self.assert_valid(page, field, "file-0")
            assert self.state(page)["copies"] == [3, 1]
            field.fill("4")
            self.pointer_once(page, page.locator('[data-action="saveRow"]'), "first click after correcting individual count")
            page.wait_for_function("() => FMProState.read().step === 3", timeout=5000)
            assert self.state(page)["cart"][0]["fileCopies"] == [4, 1]
            assert self.state(page)["total"]["known"] == 175

    def document_pages_validation(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("documents"))
            self.add_file(page, "FM_TEST_NE_PRINT_432.pdf", PDF, "application/pdf")
            self.click(page, "params")
            field = page.locator('[data-config="pages"]')
            for raw in ("0", "3-1", "1,,3", "1.5"):
                field.fill(raw)
                field.press("Tab")
                self.assert_invalid(page, field, raw, "pages")
                self.save_must_be_blocked(page)
                self.assert_invalid(page, field, raw, "pages")
            field.fill("")  # Empty means all pages and is valid.
            self.assert_tab_advanced(page, field)
            self.assert_valid(page, field, "pages")
            field.fill("1,3-5")
            self.pointer_once(page, page.locator('[data-action="saveRow"]'), "first click after correcting pages")
            page.wait_for_function("() => FMProState.read().step === 3", timeout=5000)
            assert self.state(page)["cart"][0]["cfg"]["pages"] == "1,3-5"
            self.click(page, "review")
            expect(page.locator("#pro-order-text")).to_have_value(re.compile("Страницы 1,3-5"))

    def entry_new_tab(self):
        with self.session() as (context, page):
            page.goto(PUBLIC, wait_until="domcontentloaded")
            page.locator("#quick-id-photo").click()
            page.locator("#id-extras summary").click()
            page.locator('[data-format="4x6"]').click()
            link = page.locator('#sheet-body a[href*="assets/smart-order/index.html"]')
            # Open the actual rendered link in a separate tab. Some Chromium
            # versions issue the initial native middle-click request before
            # Playwright attaches routing; DNS is blocked so it cannot silently
            # mix production HTML with candidate assets. This tests tab/entry
            # semantics, not a physical mouse or operating-system gesture.
            destination = link.evaluate("a => a.href")
            source_url = page.url
            other = context.new_page()
            other.goto(destination, wait_until="domcontentloaded")
            other.wait_for_function("() => Boolean(window.FMProState)")
            state = self.state(other)
            assert state["service"] == "id" and state["cfg"]["idFormat"] == "4x6" and state["step"] == 1
            assert state["actualFiles"] == 0 and state["cart"] == []
            assert urlsplit(other.url).fragment == ""
            assert page.url == source_url, "Source tab navigated instead of opening a new tab"

    def mugs_search_and_edit(self):
        catalog = json.loads((self.root / "assets/mug-catalog.json").read_text(encoding="utf-8"))["items"]
        normalize = lambda value: str(value).casefold().replace("ё", "е")
        with self.session() as (context, page):
            self.open(page)
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            standalone = context.new_page()
            standalone.goto(PUBLIC + "mugs.html", wait_until="domcontentloaded")
            expect(standalone.locator("#searchInput")).to_be_visible()
            for query, expected_count in (("зелёный", 16), ("зеленый", 16), ("Stackable 21371", 1)):
                tokens = normalize(query).split()
                expected = {str(x["sku"]) if x["sku"] is not None else "classic" for x in catalog
                            if all(token in normalize(" ".join(str(x.get(k, "")) for k in ("sku", "name", "series", "color"))) for token in tokens)}
                assert len(expected) == expected_count, (query, "fixture expectation changed", expected)
                standalone.locator("#searchInput").fill(query)
                total = 0
                for _ in range(18):
                    total += sum(int(re.search(r"Вариантов: (\d+)", text).group(1))
                                 for text in standalone.locator(".tile-caption").all_text_contents() if "Вариантов:" in text)
                    next_page = standalone.locator('[data-page="series"][data-delta="1"]')
                    if not next_page.count() or next_page.is_disabled():
                        break
                    next_page.click()
                else:
                    raise AssertionError("Standalone catalog pagination did not terminate")
                assert total == expected_count, (query, "standalone search count", total)
                page.locator("#mug-search").fill(query)
                expect(page.locator("#mug-count")).to_contain_text("из " + str(expected_count) + " ")
                for _ in range(12):
                    more = page.locator('[data-action="showMoreMugs"]')
                    if not more.count() or not more.is_visible():
                        break
                    more.click()
                visible = set(page.locator('[data-set="sku"]').evaluate_all("els => els.map(e=>e.dataset.value)"))
                assert visible == expected, (query, visible, expected)
                if query == "Stackable 21371":
                    self.full_shot(page, "432-mugs-stackable-21371-search")
            page.locator("#mug-search").fill("classic")
            page.locator('[data-set="sku"][data-value="classic"]').click()
            page.locator('[data-config="copies"]').fill("2")
            page.locator('[data-config="copies"]').press("Tab")
            self.click(page, "saveRow")
            original_id = self.state(page)["cart"][0]["id"]
            assert self.state(page)["total"]["known"] == 1300
            self.click(page, "edit")
            page.locator("#mug-search").fill("Stackable 21371")
            page.locator('[data-set="sku"][data-value="21371"]').click()
            expect(page.locator(".mugchosen")).to_contain_text("21371")
            self.full_shot(page, "432-mugs-stackable-21371-selected-metadata")
            self.click(page, "saveRow")
            state = self.state(page)
            assert len(state["cart"]) == 1 and state["cart"][0]["id"] == original_id
            assert state["cart"][0]["cfg"]["sku"] == "21371" and state["cart"][0]["cfg"]["copies"] == 2
            assert state["total"]["known"] == 1700 and not state["total"]["unknown"]
            self.click(page, "review")
            text = page.locator("#pro-order-text").input_value()
            assert "21371" in text and "2 шт." in text and "1700 ₽" in text

    def continuous_cart_and_restore(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos", {"copies": 5}))
            self.add_many(page)
            self.click(page, "params")
            self.click(page, "saveRow")
            assert self.state(page)["total"]["known"] == 700
            self.click(page, "new")
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            page.locator('[data-set="sku"][data-value="classic"]').click()
            self.click(page, "saveRow")
            assert self.state(page)["total"]["known"] == 1350
            self.click(page, "new")
            page.locator('[data-service="id"]').click()
            self.add_file(page, "FM_TEST_NE_PRINT_ID_432.png")
            self.click(page, "params")
            page.locator('[data-set="idFormat"][data-value="4x6"]').click()
            self.click(page, "saveRow")
            state = self.state(page)
            assert [r["service"] for r in state["cart"]] == ["photos", "mugs", "id"]
            assert [r["fileCount"] for r in state["cart"]] == [4, 0, 1]
            assert state["total"]["known"] == 1800 and not state["total"]["unknown"]
            self.full_shot(page, "432-three-services-1800-cart")
            for index, row in enumerate(state["cart"]):
                for action in ("edit", "delete"):
                    label = page.locator(f'[data-action="{action}"][data-id="{row["id"]}"]').get_attribute("aria-label") or ""
                    assert str(index + 1) in label and ("фото" in label.lower() or "круж" in label.lower()), (action, label)
            self.click(page, "review")
            text = page.locator("#pro-order-text").input_value()
            for part in ("1. Печать фотографий", "4 исх.", "20 отп.", "700 ₽", "2. Кружки", "650 ₽",
                         "3. Фото на документы", "40×60 мм", "450 ₽", "Предварительно: 1800 ₽"):
                assert part in text, (part, text)
            for name in FILE_NAMES:
                assert name + " — 5 экз." in text
            self.full_shot(page, "432-three-services-1800-review")
            order_area = page.locator("#pro-order-text")
            order_area.scroll_into_view_if_needed()
            order_area.evaluate("e => e.scrollTop=0")
            self.shot(page, "432-three-services-1800-order-text-start")
            order_area.evaluate("e => e.scrollTop=e.scrollHeight")
            self.shot(page, "432-three-services-1800-order-text-total")
            order_area.evaluate("e => e.scrollTop=0")
            self.click(page, "send")
            expect(page.locator('[data-action="transfer"]')).to_have_count(0)
            expect(page.locator('[data-route="direct"]')).to_have_count(0)
            page.locator('[data-route="human"]').click()
            expect(page.locator(".channel-links a")).to_have_count(5)
            assert page.locator('[data-action="copy"]').evaluate("e => Boolean(e.compareDocumentPosition(document.querySelector('.channel-links')) & Node.DOCUMENT_POSITION_FOLLOWING)"), "Manual channel links precede the copy step"
            assert page.locator("#pro-order-text").input_value() == text
            assert "Не является принятой заявкой" in text
            self.full_shot(page, "432-three-services-1800-manual-route")
            page.locator('[data-action="copy"]').scroll_into_view_if_needed()
            self.shot(page, "432-three-services-1800-manual-copy-channels")
            # Continue the same order: restore unequal counts after selecting
            # the four files in a different order. A human must confirm mapping.
            self.click(page, "back")
            self.click(page, "back")
            page.locator('[data-action="edit"]').first.click()
            page.locator('[data-config="individual"]').check()
            counts = [1, 3, 5, 7]
            for index, value in enumerate(counts):
                field = page.locator(f'[data-file-copies="{index}"]')
                field.fill(str(value))
                field.press("Tab")
            self.click(page, "saveRow")
            assert self.state(page)["total"]["known"] == 1660
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function("() => Boolean(window.FMProState)")
            state = self.state(page)
            assert [r["fileCount"] for r in state["cart"]] == [4, 0, 1]
            assert all(r["actualFiles"] == 0 for r in state["cart"])
            assert state["cart"][0]["fileCopies"] == counts
            stored = page.evaluate("() => JSON.stringify(sessionStorage)")
            assert all(name not in stored for name in FILE_NAMES)
            page.locator('[data-action="edit"]').first.click()
            self.add_many(page, FILE_NAMES[::-1], FILE_BYTES[::-1])
            self.click(page, "params")
            expect(page.locator('[data-action="confirmCopies"]')).to_be_visible()
            assert [page.locator(f'[data-file-copies="{i}"]').input_value() for i in range(4)] == list(map(str, counts))
            self.save_must_be_blocked(page)
            assert self.state(page)["cart"][0]["actualFiles"] == 0, "Unconfirmed file/count mapping overwrote cart"
            self.click(page, "confirmCopies")
            self.click(page, "saveRow")
            assert self.state(page)["cart"][0]["actualFiles"] == 4
            assert self.state(page)["cart"][0]["fileCopies"] == counts
            self.click(page, "review")
            restored_text = page.locator("#pro-order-text").input_value()
            for name, count in zip(FILE_NAMES[::-1], counts):
                assert name + " — " + str(count) + " экз." in restored_text

    def preview_and_accessibility(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_many(page, FILE_NAMES[:3], FILE_BYTES[:3])
            announcement = " ".join(page.locator('[role="status"][aria-live="polite"]').all_text_contents())
            assert re.search(r"3\s*файл|файл[^\d]*3", announcement, re.I), ("file count was not announced", announcement)
            for index, name in enumerate(FILE_NAMES[:3]):
                remove = page.locator(f'[data-action="removeFile"][data-index="{index}"]')
                assert name in (remove.get_attribute("aria-label") or ""), "Remove file lacks contextual name"
            self.click(page, "params")
            expect(page.locator('[data-action="previewFile"]')).to_have_count(3)
            for index in (2, 0, 1):
                button = page.locator(f'[data-action="previewFile"][data-index="{index}"]')
                assert str(index + 1) in button.inner_text()
                button.focus()
                button.press("Enter")
                expect(button).to_be_focused()
                expect(button).to_have_attribute("aria-pressed", "true")
                expect(page.locator("#preview-file-label")).to_contain_text(FILE_NAMES[index])
                expect(page.locator("#preview-file-label")).to_contain_text(f"{index + 1} из 3")
                # Confirm that the actual canvas follows the selected file.
                page.wait_for_function("""rgb => {
                  const c=document.querySelector('#crop-preview'); if(!c)return false;
                  const p=c.getContext('2d').getImageData(Math.floor(c.width/2),Math.floor(c.height/2),1,1).data;
                  return rgb.every((v,i)=>p[i]===v)&&p[3]===255;
                }""", arg=list(FILE_COLORS[index]))
            self.shot(page, "432-selected-preview-file")
            page.locator('[data-config="individual"]').check()
            for index, name in enumerate(FILE_NAMES[:3]):
                field = page.locator(f'[data-file-copies="{index}"]')
                accessible = field.get_attribute("aria-label") or field.evaluate("e => [...e.labels].map(x=>x.textContent).join(' ')")
                assert name in accessible, ("individual quantity lacks file context", accessible)

    def edited_file_count_reset(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_many(page, FILE_NAMES[:3], FILE_BYTES[:3])
            self.click(page, "params")
            page.locator('[data-config="individual"]').check()
            for index, count in enumerate((1, 3, 5)):
                field = page.locator(f'[data-file-copies="{index}"]')
                field.fill(str(count))
                field.press("Tab")
            self.click(page, "saveRow")
            self.click(page, "edit")
            page.locator('[data-action="removeFile"][data-index="2"]').click()
            self.click(page, "editFiles")
            self.add_file(page, "FM_TEST_NE_PRINT_432_иной файл.png", FILE_BYTES[3])
            self.click(page, "params")
            assert self.state(page)["cfg"]["copies"] == 1
            assert self.state(page)["copies"] == [1, 3, 1], "A new file inherited the removed file's stale count"
            expect(page.locator(".filecard").last).to_contain_text("иной файл.png")
            self.click(page, "saveRow")
            assert self.state(page)["cart"][0]["fileCopies"] == [1, 3, 1]
            assert self.state(page)["total"]["known"] == 175

    def prepare_history_race(self, page):
        self.open(page, SMART + fragment("photos"))
        self.add_file(page, FILE_NAMES[0], FILE_BYTES[0])
        self.click(page, "params")
        self.click(page, "saveRow")
        saved = self.state(page)["cart"]
        self.click(page, "new")
        page.locator('[data-service="id"]').click()
        return saved

    @staticmethod
    def return_to_photo_history(page):
        # The observed route is A params -> cart -> service choice -> B files.
        # Native history, not product state setters, returns to the earlier A.
        page.evaluate("() => history.go(-3)")
        page.wait_for_function("() => window.FMProState?.read().service === 'photos' && FMProState.read().step === 2")

    def delayed_digest_history(self):
        with self.session() as (_, page):
            saved = self.prepare_history_race(page)
            page.evaluate("""() => {
              const original=crypto.subtle.digest.bind(crypto.subtle);
              let held=false,release;
              const latch=new Promise(resolve=>release=resolve);
              window.__fm432ReleaseDigest=release;
              crypto.subtle.digest=async (...args)=>{
                if(!held){held=true;window.__fm432DigestPending=true;await latch}
                return original(...args);
              };
            }""")
            page.locator("#pro-files").set_input_files(payload(FILE_NAMES[1], FILE_BYTES[1]))
            page.wait_for_function("() => window.__fm432DigestPending === true && document.querySelector('#pro-main').getAttribute('aria-busy') === 'true'")
            self.return_to_photo_history(page)
            assert self.state(page)["actualFiles"] == 1 and self.state(page)["cart"] == saved
            expect(page.locator(".filecard")).to_have_count(1)
            expect(page.locator(".filecard")).to_contain_text(FILE_NAMES[0])
            page.evaluate("() => window.__fm432ReleaseDigest()")
            # Leave A current until B really finishes. Forwarding immediately
            # could restore B's globals before a buggy continuation resumes.
            page.wait_for_function("() => document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'")
            assert self.state(page)["actualFiles"] == 1 and self.state(page)["cart"] == saved
            expect(page.locator(".filecard")).to_have_count(1)
            expect(page.locator(".filecard")).to_contain_text(FILE_NAMES[0])
            expect(page.locator(".filecard")).not_to_contain_text(FILE_NAMES[1])
            page.evaluate("() => history.go(3)")
            page.wait_for_function("() => FMProState.read().service === 'id' && FMProState.read().step === 1 && FMProState.read().actualFiles === 1 && document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'")
            expect(page.locator(".filecard")).to_have_count(1)
            expect(page.locator(".filecard")).to_contain_text(FILE_NAMES[1])
            assert self.state(page)["cart"] == saved
            self.return_to_photo_history(page)
            assert self.state(page)["actualFiles"] == 1 and self.state(page)["cart"] == saved
            expect(page.locator(".filecard")).to_contain_text(FILE_NAMES[0])
            expect(page.locator(".filecard")).not_to_contain_text(FILE_NAMES[1])

    def delayed_decode_discarded_branch(self):
        with self.session() as (_, page):
            saved = self.prepare_history_race(page)
            page.evaluate("""() => {
              const decode=HTMLImageElement.prototype.decode,create=URL.createObjectURL.bind(URL),revoke=URL.revokeObjectURL.bind(URL);
              let held=false,release;
              const latch=new Promise(resolve=>release=resolve);
              window.__fm432ReleaseDecode=release;
              window.__fm432Created=[];window.__fm432Revoked=[];
              URL.createObjectURL=object=>{const url=create(object);window.__fm432Created.push({url,name:object.name||''});return url};
              URL.revokeObjectURL=url=>{window.__fm432Revoked.push(url);return revoke(url)};
              HTMLImageElement.prototype.decode=function(...args){
                const actual=decode.apply(this,args);
                if(!held&&this.src.startsWith('blob:')){
                  held=true;window.__fm432DecodePending=true;
                  return actual.then(async result=>{await latch;window.__fm432DecodeReleased=true;return result});
                }
                return actual;
              };
            }""")
            page.locator("#pro-files").set_input_files(payload(FILE_NAMES[1], FILE_BYTES[1]))
            page.wait_for_function("() => window.__fm432DecodePending === true && document.querySelector('#pro-main').getAttribute('aria-busy') === 'true'")
            self.return_to_photo_history(page)
            assert self.state(page)["actualFiles"] == 1 and self.state(page)["cart"] == saved
            # The one in-flight analysis keeps controls disabled across native
            # history. Finishing B must leave it in B's context; saving A then
            # creates a branch that prunes the now-unreachable B snapshot.
            expect(page.locator('[data-action="saveRow"]')).to_be_disabled()
            page.evaluate("() => window.__fm432ReleaseDecode()")
            page.wait_for_function("() => window.__fm432DecodeReleased === true && document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'")
            assert self.state(page)["actualFiles"] == 1 and self.state(page)["cart"] == saved
            expect(page.locator(".filecard")).to_contain_text(FILE_NAMES[0])
            self.pointer_once(page, page.locator('[data-action="saveRow"]'), "save earlier position after pending analysis finishes")
            page.wait_for_function("() => FMProState.read().step === 3")
            page.wait_for_function("""name => {
              const f=window.__fm432Created.find(x=>x.name===name);
              return window.__fm432DecodeReleased===true&&f&&window.__fm432Revoked.includes(f.url);
            }""", arg=FILE_NAMES[1])
            state = self.state(page)
            assert len(state["cart"]) == 1 and state["cart"][0]["service"] == "photos"
            assert state["cart"][0]["actualFiles"] == state["cart"][0]["fileCount"] == 1
            self.click(page, "edit")
            expect(page.locator(".filecard")).to_have_count(1)
            expect(page.locator(".filecard")).to_contain_text(FILE_NAMES[0])
            expect(page.locator(".filecard")).not_to_contain_text(FILE_NAMES[1])
            page.wait_for_function("() => [...document.querySelectorAll('.filecard img')].every(i=>i.complete&&i.naturalWidth>0)")

    def file_quality_and_limits(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            page.locator("#pro-files").set_input_files(payload("FM_TEST_NE_PRINT_432.exe", b"neutral unsupported file", "application/octet-stream"))
            expect(page.locator("#pro-main")).to_contain_text("не поддерживается")
            assert self.state(page)["actualFiles"] == 0
            self.add_file(page, "FM_TEST_NE_PRINT_BROKEN_432.png", b"not a PNG")
            expect(page.locator(".filecard")).to_contain_text("не удалось прочитать")
            self.click(page, "params")
            self.save_must_be_blocked(page)
            self.click(page, "back")
            self.click(page, "removeFile")
            self.add_file(page, "FM_TEST_NE_PRINT_LOW_432.png", LOW_PNG)
            expect(page.locator(".filecard .warn")).to_contain_text("меньший формат")
            self.click(page, "params")
            self.click(page, "saveRow")
            assert self.state(page)["cart"][0]["actualFiles"] == 1, "Low resolution is advisory, not silent rejection"

        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            names = tuple(f"FM_TEST_NE_PRINT_LIMIT_432_{i:02}.png" for i in range(11))
            page.locator("#pro-files").set_input_files([payload(name, SMALL_PNG) for name in names])
            page.wait_for_function("() => FMProState.read().actualFiles === 10 && document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'")
            expect(page.locator(".filecard")).to_have_count(10)
            expect(page.locator("#pro-main")).to_contain_text("превышен лимит")
            # Exercise the real early metadata guard without allocating or
            # hashing many 25 MiB files. It must reject before reading bytes.
            rejected = page.evaluate("""async () => {
              const cases=[{name:'FM_TEST_EMPTY.png',size:0},{name:'FM_TEST_OVERSIZE.png',size:25*1024*1024+1}];
              const result=[];
              for(const meta of cases){let read=false;
                try{await FMPro.analyze({...meta,arrayBuffer(){read=true;throw Error('Unexpected byte read')}});result.push({rejected:false,read})}
                catch(e){result.push({rejected:true,read,message:e.message})}
              } return result;
            }""")
            assert all(x["rejected"] and not x["read"] and "25 МиБ" in x["message"] for x in rejected), rejected
            self.measurements.append({"check": self.current_check, "actual_small_files_selected": 11,
                                      "accepted_file_limit": 10, "size_guard_metadata_cases": rejected,
                                      "large_file_bytes_allocated": 0, "aggregate_100_mib_boundary_tested": False})

    def short_viewport(self):
        with self.session(320, 480) as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_many(page, FILE_NAMES[:2], FILE_BYTES[:2])
            self.layout(page, "432-short-files", 320)
            self.click(page, "params")
            self.reachable(page, page.locator('[data-config="copies"]'), "short viewport copies")
            self.layout(page, "432-short-params", 320)
            self.pointer_once(page, page.locator('[data-action="saveRow"]'), "short viewport add to cart")
            page.wait_for_function("() => FMProState.read().step === 3")
            self.layout(page, "432-short-cart", 320)
            self.click(page, "review")
            self.layout(page, "432-short-review", 320)
            self.click(page, "send")
            page.locator('[data-route="human"]').click()
            self.layout(page, "432-short-manual", 320)
            self.shot(page, "432-short-height-manual")

    def file_byte_boundaries(self):
        started = time.monotonic()
        def remaining():
            ms = int((started + 30 - time.monotonic()) * 1000)
            assert ms > 0, "Real file-boundary check exceeded its 30-second budget"
            return ms
        def select_pdfs(page, size, count, prefix):
            # Allocate once inside the browser. File/DataTransfer/input/change
            # exercise real analysis and SHA-256; no giant RPC buffers or disk.
            return page.evaluate("""({size,count,prefix}) => {
              const bytes=new Uint8Array(size),header=new TextEncoder().encode('%PDF-1.4\\n');
              bytes.set(header.subarray(0,Math.min(size,header.length)));
              const transfer=new DataTransfer();
              for(let i=0;i<count;i++)transfer.items.add(new File([bytes],prefix+'_'+i+'.pdf',{type:'application/pdf'}));
              const metadata=[...transfer.files].map(f=>({name:f.name,bytes:f.size}));
              const input=document.querySelector('#pro-files');input.files=transfer.files;
              input.dispatchEvent(new Event('change',{bubbles:true}));return metadata;
            }""", {"size": size, "count": count, "prefix": prefix})
        with self.session() as (_, page):
            self.open(page, SMART + fragment("documents"))
            exact = select_pdfs(page, 25 * 1024 * 1024, 4, "FM_TEST_NE_PRINT_EXACT25_432")
            page.wait_for_function("() => FMProState.read().actualFiles === 4 && document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'", timeout=remaining())
            assert sum(row["bytes"] for row in exact) == 100 * 1024 * 1024
            expect(page.locator(".filecard")).to_have_count(4, timeout=remaining())
            assert not page.locator(".filecard .bad").count(), "Valid PDF signatures were marked corrupt"
            tiny = select_pdfs(page, len(PDF), 1, "FM_TEST_NE_PRINT_TOTAL_OVER_432")
            page.wait_for_function("() => document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'", timeout=remaining())
            expect(page.locator("#pro-main")).to_contain_text("превышен лимит", timeout=remaining())
            assert self.state(page)["actualFiles"] == 4
            # Leave 50 MiB so the next case reaches analyze's per-file guard,
            # rather than being rejected first by the aggregate-size guard.
            page.locator('[data-action="removeFile"][data-index="3"]').click(timeout=remaining())
            page.locator('[data-action="removeFile"][data-index="2"]').click(timeout=remaining())
            oversized = select_pdfs(page, 25 * 1024 * 1024 + 1, 1, "FM_TEST_NE_PRINT_FILE_OVER_432")
            page.wait_for_function("() => document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'", timeout=remaining())
            expect(page.locator("#pro-main > .notice").first).to_contain_text("не поддерживается или превышает 25 МиБ", timeout=remaining())
            assert self.state(page)["actualFiles"] == 2
            empty = select_pdfs(page, 0, 1, "FM_TEST_NE_PRINT_EMPTY_432")
            page.wait_for_function("() => document.querySelector('#pro-main').getAttribute('aria-busy') === 'false'", timeout=remaining())
            expect(page.locator("#pro-main")).to_contain_text("не поддерживается", timeout=remaining())
            assert self.state(page)["actualFiles"] == 2
            remaining()
            self.measurements.append({"check": self.current_check, "real_browser_files": True,
                "exact_100_mib_accepted": exact, "aggregate_overflow_rejected": tiny,
                "per_file_25_mib_plus_one_rejected": oversized, "empty_rejected": empty,
                "accepted_counts": [4, 4, 2, 2], "seconds": round(time.monotonic() - started, 3),
                "large_buffers_crossing_rpc": 0, "aggregate_100_mib_boundary_tested": True})

    def responsive_route(self, width):
        # The 4.3.1 route remains the basis; 4.3.2 intentionally omits an
        # inapplicable direct-transfer button for manual-only orders.
        with self.session(width) as (context, page):
            self.open(page)
            self.layout(page, "01-services", width)
            page.locator('[data-service="photos"]').click()
            self.add_file(page)
            self.layout(page, "02-files", width)
            self.click(page, "params")
            page.locator('[data-set="paper"][data-value="Матовая"]').click()
            self.layout(page, "03-parameters", width)
            self.click(page, "saveRow")
            self.layout(page, "04-cart", width)
            self.click(page, "review")
            self.layout(page, "05-review", width)
            self.click(page, "send")
            self.layout(page, "06-send", width)
            with page.expect_popup() as opened:
                self.click(page, "transfer")
            receiver = opened.value
            receiver.wait_for_load_state("domcontentloaded")
            expect(receiver.locator("#receive-summary")).to_be_visible()
            self.reachable(receiver, receiver.locator("#receive-accept"), "AGFA parameter confirmation")
            assert receiver.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1")
            assert urlsplit(receiver.url).fragment == ""
            if width == 390:
                self.shot(receiver, "07-confirm-in-agfa")
            self.screen_checks.append({"screen": "07-confirm-in-agfa", "width": width,
                                       "check": self.current_check, "status": "PASS", "hit_tested": True})
            receiver.locator("#receive-accept").click()
            expect(receiver.locator("#upload-kind")).to_have_value("photos")
            expect(receiver.locator("#print-photos-paper")).to_have_value("matte")
            expect(receiver.locator("#upload-consent")).not_to_be_checked()
            assert receiver.locator("#upload-files").evaluate("e=>e.files.length") == 0
            assert receiver.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1")
            if width == 390:
                self.shot(receiver, "08-agfa-files-required")
            self.screen_checks.append({"screen": "08-agfa-files-required", "width": width,
                                       "check": self.current_check, "status": "PASS"})
            assert all(r["method"] in ("GET", "HEAD") for r in self.requests)

        with self.session(width) as (_, page):
            self.open(page, SMART + fragment("id", {"idFormat": "4x6"}))
            self.add_file(page, "FM_TEST_NE_PRINT_ID_432.png")
            self.click(page, "params")
            expect(page.locator('[data-set="idFormat"][data-value="4x6"]')).to_have_attribute("aria-pressed", "true")
            self.layout(page, "10-id-parameters", width)
            self.click(page, "saveRow")
            assert self.state(page)["total"]["known"] == 450
            self.layout(page, "11-id-cart", width)

        with self.session(width) as (_, page):
            cfg = {"docFormat": "A4", "color": "Цветная", "sides": "Двусторонняя",
                   "scale": "100%", "pages": "1,3-5", "copies": 2}
            self.open(page, SMART + fragment("documents", cfg))
            self.add_file(page, "FM_TEST_NE_PRINT_432.pdf", PDF, "application/pdf")
            self.click(page, "params")
            for key in ("docFormat","color","sides","scale"):
                value=cfg[key]
                expect(page.locator(f'[data-set="{key}"][data-value="{value}"]')).to_have_attribute("aria-pressed","true")
                assert self.state(page)["cfg"][key]==value
            expect(page.locator('[data-config="pages"]')).to_have_value("1,3-5")
            self.layout(page, "12-document-parameters", width)
            self.click(page, "saveRow")
            self.click(page, "review")
            expect(page.locator("#pro-order-text")).to_have_value(re.compile("1,3-5"))
            self.layout(page, "13-document-review", width)

        with self.session(width) as (_, page):
            self.open(page)
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            expect(page.locator('[data-action="saveRow"]')).to_be_disabled()
            self.layout(page, "14-mug-catalog", width)
            page.locator("#mug-search").fill("10335")
            page.locator('[data-set="sku"][data-value="10335"]').click()
            expect(page.locator(".mugchosen img")).to_have_attribute("src", re.compile(r"/10335\.webp$"))
            self.layout(page, "15-mug-selected", width)
            self.click(page, "saveRow")
            self.layout(page, "16-mug-cart", width)
            self.click(page, "review")
            self.click(page, "send")
            expect(page.locator('[data-action="transfer"]')).to_have_count(0)
            expect(page.locator('[data-route="direct"]')).to_have_count(0)
            page.locator('[data-route="human"]').click()
            expect(page.locator(".channel-links a")).to_have_count(5)
            self.layout(page, "17-mug-manual-handoff", width)

    def write_report(self, status, failure=None):
        def git(*args):
            try:
                return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()
            except Exception:
                return None
        names = (self.root / "scripts/public_release_files.txt").read_text(encoding="utf-8").splitlines()
        names += ["scripts/test_smart_order_431.py", "scripts/test_smart_order_432.py"]
        hashes = {name: hashlib.sha256((self.root / name).read_bytes()).hexdigest() for name in sorted(set(names))}
        completed = [w for w in WIDTHS if any(x["id"] == "responsive-" + str(w) and x["status"] == "PASS" for x in self.rows)]
        report = {"status": status, "commit": git("rev-parse", "HEAD"), "working_tree_dirty": bool(git("status", "--porcelain")),
                  "source_sha256": hashes,
                  "scope": "Isolated source-only browser. Every HTTP request is intercepted; no live API, delivery, external messaging, phone or printer. Geometry, keyboard and text-growth checks are not a full WCAG or screen-reader audit. SW lifecycle is a separate loopback test.",
                  "checks": self.rows, "configured_widths": WIDTHS, "actually_tested_widths": completed,
                  "screen_checks": self.screen_checks, "screenshots": self.screenshots,
                  "screenshot_checks": self.screenshot_checks, "javascript_errors": self.errors,
                  "measurements": self.measurements, "blocked_requests": self.blocked,
                  "request_count": len(self.requests), "failure": failure,
                  "fixture_sha256": {name: hashlib.sha256(body).hexdigest() for name, body in zip(FILE_NAMES, FILE_BYTES)}}
        (self.output / "SMART432_BROWSER.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser-executable", type=Path)
    parser.add_argument("--only", default="", help="Comma-separated check names, or one name")
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.output.resolve() if args.output else Path(tempfile.mkdtemp(prefix="fotomag432-"))
    if output.is_relative_to(root):
        raise SystemExit("Keep browser evidence outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    with sync_playwright() as pw:
        audit = Audit(None, root, output)
        try:
            browser = pw.chromium.launch(executable_path=existing_browser(pw, args.browser_executable), headless=True,
                                         args=["--disable-background-networking", "--host-resolver-rules=MAP screamble123h.github.io ~NOTFOUND, MAP fotomag-izhevsk.dynv6.net ~NOTFOUND"])
        except Exception as error:
            audit.write_report("BLOCKED", "Browser did not launch: " + str(error))
            print(json.dumps({"status": "BLOCKED", "checks": 0, "report": str(output / "SMART432_BROWSER.json")}))
            raise
        audit = Audit(browser, root, output)
        checks = [("native-history", audit.native_history), ("history-exit-modal", audit.history_exit_modal),
                  ("global-count-validation", audit.global_count_validation),
                  ("individual-count-validation", audit.individual_count_validation), ("document-pages-validation", audit.document_pages_validation),
                  ("entry-new-tab", audit.entry_new_tab), ("mugs-search-edit", audit.mugs_search_and_edit),
                  ("continuous-cart-restore", audit.continuous_cart_and_restore), ("preview-accessibility", audit.preview_and_accessibility),
                  ("edited-file-count-reset", audit.edited_file_count_reset),
                  ("delayed-digest-history", audit.delayed_digest_history), ("delayed-decode-discarded-branch", audit.delayed_decode_discarded_branch),
                  ("file-quality-limits", audit.file_quality_and_limits), ("file-byte-boundaries", audit.file_byte_boundaries),
                  ("short-viewport", audit.short_viewport),
                  ("enlarged-text", audit.enlarged_text), ("cross-tab-guard", audit.cross_tab_guard)]
        checks += [("responsive-" + str(w), lambda w=w: audit.responsive_route(w)) for w in WIDTHS]
        wanted = {name.strip() for name in args.only.split(",") if name.strip()}
        try:
            assert not wanted.difference(name for name, _ in checks), "Unknown check name(s): " + str(wanted)
            for name, fn in checks:
                if not wanted or name in wanted:
                    audit.check(name, fn)
            assert not audit.errors, audit.errors
            assert not audit.blocked, audit.blocked
            assert all(x["method"] in ("GET", "HEAD") for x in audit.requests), "A request attempted a write"
            audit.write_report("PASS")
            print(json.dumps({"status": "PASS", "checks": len(audit.rows), "report": str(output / "SMART432_BROWSER.json"),
                              "scope": "Intercepted source only; no production delivery"}))
        except Exception as error:
            audit.write_report("FAIL", str(error))
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main()
