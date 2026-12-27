"""Smart Order 4.3.1 regression against local source in an isolated browser.

Every HTTP request is intercepted. Official origins exercise the production
allowlists, but no production API, order, message or delivery is involved.
Uses the repository's existing Playwright/system-Chromium test arrangement.
"""
import argparse
import os
import hashlib
import json
import mimetypes
import re
import shutil
import struct
import subprocess
import tempfile
import time
import zlib
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = "https://screamble123h.github.io/fotomag-print-hub/"
LAN = "https://fotomag-izhevsk.dynv6.net:8443/"
SMART = PUBLIC + "assets/smart-order/index.html"
WIDTHS = (320, 360, 390, 430, 768, 1366)


def fragment(service, cfg=None):
    # Construct independently of the production encoder.
    raw = json.dumps({"v": 1, "s": service, "c": cfg or {}}, ensure_ascii=False, separators=(",", ":"))
    return "#fm431=" + quote(raw, safe="~()*!.'-")


def neutral_png(width=1200, height=1800, color=(237, 211, 60)):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    pixels = (b"\0" + bytes(color) * width) * height
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


PNG = neutral_png()
LOW_PNG = neutral_png(320, 240, (205, 205, 205))
PDF = b"%PDF-1.4\n% FM_TEST - TECHNICAL CHECK - DO NOT PRINT\n1 0 obj<</Type/Catalog>>endobj\n%%EOF\n"


class Audit:
    def __init__(self, browser, root, output):
        self.browser, self.root, self.output = browser, root, output
        self.rows, self.requests, self.errors, self.blocked = [], [], [], []
        self.measurements, self.screenshots = [], []
        self.screen_checks, self.screenshot_checks = [], []
        self.current_check = None
        self.local_delivery_profile = None

    @contextmanager
    def session(self, width=390):
        context = self.browser.new_context(viewport={"width": width, "height": 844}, service_workers="block")
        context.route("**/*", self.serve)
        context.on("page", lambda page: page.on("pageerror", lambda error: self.errors.append(str(error))))
        # Reloads in this isolated regression explicitly exercise loss of memory
        # bytes. Accept only that browser warning; unexpected confirms still fail.
        def dialog_handler(dialog):
            if dialog.type == "beforeunload":
                dialog.accept()
            else:
                self.errors.append("Unexpected dialog: " + dialog.type)
                dialog.dismiss()
        context.on("dialog", dialog_handler)
        page = context.new_page()
        try:
            yield context, page
        finally:
            context.close()

    def serve(self, route):
        request = route.request
        url = request.url
        self.requests.append({"method": request.method, "url": url})
        if request.method not in ("GET", "HEAD"):
            self.blocked.append({"method": request.method, "url": url})
            route.abort()
            return
        prefix = next((base for base in (PUBLIC, LAN) if url.startswith(base)), None)
        if prefix is None:
            self.blocked.append({"method": request.method, "url": url})
            route.abort()
            return
        rel = urlsplit(url[len(prefix):]).path or "index.html"
        if rel == "api/health":
            # A disabled test receiver; never creates a receipt or a delivery.
            route.fulfill(json={"accepting_uploads": False, "supports_print_options": True})
            return
        if rel.startswith("api/"):
            self.blocked.append({"method": request.method, "url": url})
            route.abort()
            return
        file = (self.root / rel).resolve()
        if not file.is_relative_to(self.root) or not file.is_file():
            self.errors.append("Missing local test resource: " + rel)
            route.fulfill(status=404, body="Missing local resource")
            return
        body = file.read_bytes()
        if prefix == LAN and rel == "index.html":
            # Existing LAN build substitution only; no policy widening beyond self.
            html = body.decode("utf-8").replace('content="" name="fotomag-upload-api"', 'content="' + LAN.rstrip("/") + '" name="fotomag-upload-api"')
            body = html.replace("connect-src 'none'", "connect-src 'self'").encode("utf-8")
        profile = self.local_delivery_profile
        if profile is not None:
            delay = min(1.0, 0.150 + len(body) / 200000)
            if profile["planned_delay_s"] + delay > 8.0 or time.monotonic() + delay >= profile["deadline"]:
                self.errors.append("Controlled local-delivery delay exceeded its finite test budget")
                route.abort()
                return
            profile["planned_delay_s"] += delay
            started = time.monotonic()
            time.sleep(delay)
            profile["actual_delay_s"] += time.monotonic() - started
            profile["delayed_resources"] += 1
        route.fulfill(content_type=mimetypes.guess_type(file.name)[0] or "application/octet-stream", body=body)

    def check(self, name, fn):
        start = time.monotonic()
        self.current_check = name
        fn()
        self.rows.append({"id": name, "status": "PASS", "seconds": round(time.monotonic() - start, 3)})
        print("PASS " + name, flush=True)

    def open(self, page, url=SMART):
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_function("() => Boolean(window.FMProState)")

    @staticmethod
    def state(page):
        return page.evaluate("() => FMProState.read()")

    @staticmethod
    def click(page, action):
        page.locator('[data-action="' + action + '"]').click()

    @staticmethod
    def add_file(page, name="FM_TEST_NE_PRINT_431.png", buffer=PNG, mime="image/png"):
        old_count = page.locator(".filecard").count()
        page.locator("#pro-files").set_input_files({"name": name, "mimeType": mime, "buffer": buffer})
        expect(page.locator(".filecard")).to_have_count(old_count + 1)
        expect(page.locator('[data-action="params"]')).to_be_enabled()

    def shot(self, page, name):
        page.evaluate("() => document.fonts.ready")
        page.wait_for_function("() => Array.from(document.images).filter(i=>{const r=i.getBoundingClientRect();return r.top<innerHeight&&r.bottom>0}).every(i=>i.complete&&i.naturalWidth>0)")
        page.screenshot(path=str(self.output / (name + ".jpg")), type="jpeg", quality=82, full_page=False)
        self.screenshots.append(name + ".jpg")
        self.screenshot_checks.append({"file": name + ".jpg", "check": self.current_check,
                                       "viewport": page.viewport_size})

    def layout(self, page, name, width):
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1"), (name, width, "horizontal overflow")
        assert page.locator("#pro-footer").is_visible(), (name, width, "primary action area hidden")
        self.screen_checks.append({"screen": name, "width": width, "check": self.current_check, "status": "PASS"})
        if width == 390:
            self.shot(page, name)

    def number_blur(self):
        # A change event caused by blur must preserve the native Tab destination.
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_file(page)
            self.click(page, "params")
            copies = page.locator('[data-config="copies"]')
            copies.fill("3")
            copies.press("Tab")
            focus = page.evaluate("() => ({tag:document.activeElement?.tagName,config:document.activeElement?.dataset.config||'',html:document.activeElement?.outerHTML.slice(0,200)})")
            assert focus["tag"] != "BODY" and focus["config"] != "copies", ("Tab after changing copies did not advance", focus)
            assert self.state(page)["cfg"]["copies"] == 3

        # One physical pointer click. Locator retry could conceal lost clicks
        # when a synchronous blur handler replaces the button between down/up.
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_file(page)
            self.click(page, "params")
            page.locator('[data-config="copies"]').fill("3")
            box = page.locator('[data-action="saveRow"]').bounding_box()
            assert box and box["width"] > 0 and box["height"] > 0
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.wait_for_function("() => FMProState.read().step === 3", timeout=5000)
            state = self.state(page)
            assert len(state["cart"]) == 1 and state["cart"][0]["cfg"]["copies"] == 3
            assert state["total"]["known"] == 105

    def load_resilience(self):
        started = time.monotonic()
        deadline = started + 14.0
        conditions = ("All HTTP is intercepted and fulfilled from local source. Routing disables HTTP cache; "
                      "reload is not a cache-speed test. Service workers are blocked. Times measure the test browser's "
                      "readiness for service selection, not real network speed, LCP or a customer performance guarantee.")

        def remaining_ms():
            remaining = int((deadline - time.monotonic()) * 1000)
            assert remaining > 0, "load-resilience reached its 14-second deadline"
            return remaining

        def phase(page, name, reload=False, profile=None):
            request_start, error_start, blocked_start = len(self.requests), len(self.errors), len(self.blocked)
            phase_started = time.monotonic()
            measurement = {"name": name, "status": "INCOMPLETE", "conditions": conditions,
                           "viewport": {"width": 390, "height": 844}, "http_cache_tested": False,
                           "service_worker_tested": False, "real_network_tested": False}
            if profile is not None:
                measurement["controlled_delay"] = {"formula": "min(1.0, 0.150 + resource_bytes / 200000) seconds per local resource",
                                                    "delivery": "Serialized in the route handler; not a network bandwidth emulator",
                                                    "total_planned_delay_limit_s": 8.0, "group_deadline_s": 14.0}
            try:
                if reload:
                    page.reload(wait_until="domcontentloaded", timeout=remaining_ms())
                else:
                    page.goto(SMART, wait_until="domcontentloaded", timeout=remaining_ms())
                page.wait_for_function("() => Boolean(window.FMProState) && FMProState.read().step === 0", timeout=remaining_ms())
                expect(page.locator('[data-service]')).to_have_count(8, timeout=remaining_ms())
                measurement["service_selection_ready_ms"] = round((time.monotonic() - phase_started) * 1000, 1)
                primary = page.locator('#pro-footer [data-action="cart"]')
                expect(primary).to_be_enabled(timeout=remaining_ms())
                primary.click(timeout=remaining_ms())
                page.wait_for_function("() => FMProState.read().step === 3", timeout=remaining_ms())
                requests = self.requests[request_start:]
                sku_images = [r for r in requests if "/assets/mugs/" in urlsplit(r["url"]).path]
                assert not sku_images, "The initial service screen must not fetch all mug SKU photographs"
                assert len(self.errors) == error_start, self.errors[error_start:]
                assert len(self.blocked) == blocked_start, self.blocked[blocked_start:]
                measurement.update({"status": "PASS", "service_count": 8, "primary_action_works": True,
                                    "request_count": len(requests), "sku_photo_request_count": len(sku_images),
                                    "javascript_or_resource_errors_added": len(self.errors) - error_start})
            finally:
                measurement["observed_phase_elapsed_ms"] = round((time.monotonic() - phase_started) * 1000, 1)
                if profile is not None:
                    measurement["controlled_delay"].update({"delayed_resources": profile["delayed_resources"],
                        "planned_delay_ms": round(profile["planned_delay_s"] * 1000, 1),
                        "actual_wait_ms": round(profile["actual_delay_s"] * 1000, 1)})
                self.measurements.append(measurement)

        with self.session() as (_, page):
            phase(page, "smart-order-first-open")
            # Empty-cart navigation creates no active item; reload starts again at services.
            phase(page, "smart-order-repeat-open-with-routing", reload=True)
        with self.session() as (_, page):
            profile = {"deadline": deadline, "planned_delay_s": 0.0, "actual_delay_s": 0.0, "delayed_resources": 0}
            self.local_delivery_profile = profile
            try:
                phase(page, "smart-order-controlled-local-delivery-delay", profile=profile)
            finally:
                self.local_delivery_profile = None
        assert time.monotonic() - started < 15.0, "load-resilience exceeded its bounded duration"

    def fast_portrait(self):
        tiny = {"name":"tiny.png", "mimeType":"image/png", "buffer":neutral_png(90,115)}
        photo = {"name":"portrait.png", "mimeType":"image/png", "buffer":neutral_png()}
        with self.session(360) as (_, page):
            page.add_init_script("""Object.defineProperties(navigator, {
              canShare:{value:data=>data.files.length===1},
              share:{value:async data=>{
                window.portrait = [data.files[0].name, data.text];
                if (!window.retry) throw new DOMException('Cancel','AbortError');
              }}
            })""")
            page.goto(PUBLIC + "#order450")
            picker = page.locator("#id-photo-file")
            picker.set_input_files(tiny)
            expect(page.locator("#id-fast .id-warning")).to_contain_text("Переснимите")
            page.locator('[data-format="3x4"]').click()
            send = page.locator("#id-fast .id-action:visible")
            send.click()
            page.get_by_role("button", name="Напрямую", exact=True).click()
            page.locator(".id-options button",has_text="Telegram").click()
            expect(page.locator("#copy-order450")).to_be_visible()
            expect(page.locator(".id-tools [data-copy]")).to_have_attribute("data-copy","Фото на документы 3×4 см, 6 шт. — 450 ₽")
            assert page.locator(".id-chat").get_attribute("href").startswith("https://t.me/Gug18aa?text=")
            expect(page.locator("#id-fast .id-alert")).to_contain_text("отменена")
            assert page.evaluate("window.portrait") == ["tiny.png", "Фото на документы 3×4 см, 6 шт. — 450 ₽"]
            page.evaluate("window.retry=true")
            picker.set_input_files(photo)
            expect(page.locator("#id-fast .id-file")).to_be_visible()
            expect(page.locator("#id-fast .id-warning")).to_have_count(0)
            send.press("Enter")
            page.get_by_role("button", name="Через бота", exact=True).press("Enter")
            page.locator(".id-options button",has_text="MAX").press("Enter")
            expect(page.locator(".id-chat")).to_have_attribute("href",page.locator("#id450-bot-max").get_attribute("href"))
            expect(page.locator("#id-fast .id-alert")).to_contain_text("Дождитесь ответа")
            assert page.evaluate("window.portrait[0]") == "portrait.png"
            page.get_by_role("button", name="Убрать", exact=True).click()
            expect(page.locator("#id-fast .id-file")).to_be_hidden()
        with self.session() as (_, page):
            page.add_init_script("Object.defineProperty(navigator,'share',{value:undefined})")
            page.goto(PUBLIC + "#order450")
            picker = page.locator("#id-photo-file")
            picker.set_input_files(dict(photo, buffer=b"broken"))
            expect(page.locator("#id-fast .id-alert")).to_contain_text("не открылось")
            picker.set_input_files(photo)
            page.get_by_role("button", name="3. Оформить заказ").click()
            for mode in ("Через бота","Напрямую"):
                page.get_by_role("button", name=mode, exact=True).click()
                for label,key in [("MAX","max"),("Telegram","tg"),("ВКонтакте","vk")]:
                    page.locator(".id-options button",has_text=label).click()
                    expect(page.locator(".id-chat")).to_be_focused()
                    dest = page.locator(".id-chat").get_attribute("href")
                    bot = page.locator("#id450-bot-"+key).get_attribute("href")
                    assert dest == bot if mode=="Через бота" else dest.split("?")[0] in (ROOT/"assets/map-contact.html").read_text(encoding="utf-8")
            for width in (360,390,430,768,1366):
                page.set_viewport_size({"width":width,"height":844})
                assert page.locator("#id-fast").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        with self.session() as (_, page):
            page.goto(LAN + "#order450")
            page.locator('[data-format="4x6"]').click()
            page.locator("#id-photo-file").set_input_files(tiny)
            expect(page.locator("#upload-file-list li")).to_have_count(1)
            expect(page.locator("#upload-file-list")).to_contain_text("tiny.png")
            expect(page.locator("#upload-format")).to_have_value("4x6")
            expect(page.locator(".upload-intro")).to_contain_text("Переснимите")
            expect(page.locator("#upload-consent")).not_to_be_checked()
            page.go_back()
            page.locator("#id-photo-file").set_input_files(photo)
            expect(page.locator("#id-fast .id-alert")).to_contain_text("уже есть заявка")
            page.locator("#id450-upload").click()
            expect(page.locator("#upload-file-list li")).to_have_count(1)
            expect(page.locator("#upload-file-list")).to_contain_text("tiny.png")

    def entry_links(self):
        self.fast_portrait()
        for format_value, kit in (("35x45", 8), ("3x4", 6), ("4x6", 4)):
            with self.session() as (_, page):
                page.goto(PUBLIC, wait_until="domcontentloaded")
                page.locator("#quick-id-photo").click()
                demo = page.locator("#sheet-body .portrait-demo img")
                expect(demo).to_be_visible()
                assert demo.evaluate("async img => {await img.decode(); return img.naturalWidth === 1024}")
                expect(page.locator("#sheet-body .id-guide p")).to_have_count(3)
                payment = page.locator("#sheet-body .format-steps")
                expect(payment).to_contain_text("обязательно пришлите чек в тот же чат")
                expect(payment).to_contain_text("помощник проверит оплату")
                page.locator('[data-format="' + format_value + '"]').click()
                page.locator('#sheet-body a[href*="assets/smart-order/index.html"]').click()
                page.wait_for_function("() => Boolean(window.FMProState)")
                state = self.state(page)
                assert state["service"] == "id" and state["cfg"]["idFormat"] == format_value
                assert state["step"] == 1, "Service must not be reselected"
                guide = page.locator("details:has(img[src='../id-pair.webp'])")
                guide.locator("summary").press("Enter")
                expect(guide.locator("img")).to_be_visible()
                guide.locator("summary").press("Enter")
                assert urlsplit(page.url).fragment == "" and urlsplit(page.url).query == ""
                self.add_file(page)
                self.click(page, "params")
                expect(page.locator('[data-set="idFormat"][data-value="' + format_value + '"]')).to_have_attribute("aria-pressed", "true")
                self.click(page, "saveRow")
                cart = self.state(page)["cart"]
                assert cart[0]["cfg"]["idFormat"] == format_value
                assert self.state(page)["total"]["known"] == 450
                assert str(kit) + " шт." in page.locator(".cartline").inner_text()
                self.click(page, "review")
                self.click(page, "send")
                lead = page.locator("#pro-main .lead")
                expect(lead).to_contain_text("обязательно пришлите туда чек")
                expect(lead).to_contain_text("Помощник проверит оплату")
                page.locator('[data-route="human"]').click()
                expect(lead).to_contain_text("пришлёт готовое фото")
                page.locator('[data-route="bot"]').click()
                expect(lead).to_contain_text("Переведите согласованную сумму")
        for button, service in (("#quick-print-photo", "photos"), ("#quick-documents", "documents")):
            with self.session() as (_, page):
                page.goto(PUBLIC, wait_until="domcontentloaded")
                page.locator(button).click()
                page.locator('#sheet-body a[href*="assets/smart-order/index.html"]').click()
                page.wait_for_function("() => Boolean(window.FMProState)")
                assert self.state(page)["service"] == service and self.state(page)["step"] == 1

    def entry_parameters(self):
        photo = {"format": "15x21", "paper": "Матовая", "method": "Сублимационная", "framing": "По формату с обрезкой", "copies": 3}
        docs = {"docFormat": "A4", "color": "Цветная", "sides": "Двусторонняя", "scale": "100%", "pages": "1,3-5", "copies": 2}
        for service, cfg in (("photos", photo), ("documents", docs)):
            with self.session() as (_, page):
                self.open(page, SMART + fragment(service, cfg))
                state = self.state(page)
                assert state["service"] == service and state["step"] == 1
                assert all(state["cfg"][k] == v for k, v in cfg.items())
                assert urlsplit(page.url).fragment == ""

    def conflict_and_restore(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos", {"copies": 2}))
            self.add_file(page)
            self.click(page, "params")
            page.locator('[data-config="notes"]').fill("PRIVATE_431_WISH")
            before = self.state(page)
            hashes = page.evaluate("() => JSON.stringify(sessionStorage)")
            assert "PRIVATE_431_WISH" not in hashes and "FM_TEST_NE_PRINT_431.png" not in hashes
            page.evaluate("hash => location.hash=hash", fragment("id", {"idFormat": "4x6"}))
            expect(page.locator("#pro-entry-conflict")).to_be_visible()
            current = self.state(page)
            assert current["service"] == "photos" and current["actualFiles"] == before["actualFiles"] == 1
            assert current["cfg"]["copies"] == 2
            assert page.locator('[data-config="notes"]').input_value() == "PRIVATE_431_WISH"
            self.click(page, "entryContinue")
            assert self.state(page)["service"] == "photos"
            page.evaluate("hash => location.hash=hash", fragment("id", {"idFormat": "4x6"}))
            self.click(page, "entrySaveAdd")
            state = self.state(page)
            assert len(state["cart"]) == 1 and state["cart"][0]["actualFiles"] == 1
            assert state["service"] == "id" and state["cfg"]["idFormat"] == "4x6"
            self.add_file(page, "FM_TEST_NE_PRINT_ID.png")
            self.click(page, "params")
            self.click(page, "saveRow")
            before_cart = self.state(page)["cart"]
            page.evaluate("hash => location.hash=hash", fragment("documents", {"copies": 3}))
            expect(page.locator("#pro-entry-conflict")).to_be_visible()
            assert self.state(page)["cart"] == before_cart
            self.click(page, "entryContinue")
            assert self.state(page)["cart"] == before_cart
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function("() => Boolean(window.FMProState)")
            restored = self.state(page)["cart"]
            assert len(restored) == 2
            assert [r["fileCount"] for r in restored] == [1, 1]
            assert all(r["actualFiles"] == 0 for r in restored)
            assert restored[1]["cfg"]["idFormat"] == "4x6"
            saved = page.evaluate("() => JSON.stringify(sessionStorage)")
            assert "PRIVATE_431_WISH" not in saved and "FM_TEST_NE_PRINT_ID.png" not in saved

    def invalid_entry(self):
        with self.session() as (_, page):
            self.open(page)
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            page.locator('[data-set="sku"][data-value="classic"]').click()
            self.click(page, "saveRow")
            saved = self.state(page)["cart"]
            invalid = [
                fragment("id", {"idFormat": "<img>"}),
                fragment("photos", {"copies": 0}),
                fragment("photos", {"phone": "PRIVATE_PHONE"}),
                '#fm431=' + quote('{"v":1,"s":"id","c":{"copies":1,"copies":2}}'),
                "#fm431=%E0%A4%A", "#fm431=" + "x" * 5000,
            ]
            for value in invalid:
                page.evaluate("hash => location.hash=hash", value)
                page.wait_for_function("() => location.hash === ''")
                assert self.state(page)["cart"] == saved
                assert not self.state(page).get("pendingEntry")
            assert "PRIVATE_PHONE" not in page.evaluate("() => JSON.stringify(sessionStorage)")

    def mugs(self):
        catalog = json.loads((self.root / "assets/mug-catalog.json").read_text(encoding="utf-8"))["items"]
        expected = {str(x["sku"]) if x["sku"] is not None else "classic" for x in catalog}
        with self.session() as (_, page):
            self.open(page)
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            assert self.state(page)["cfg"]["sku"] == ""
            expect(page.locator('[data-action="saveRow"]')).to_be_disabled()
            expect(page.locator('[data-set="sku"][aria-pressed="true"]')).to_have_count(0)
            expect(page.locator("#mug-series option")).to_have_count(32)
            expect(page.locator('[data-set="sku"]')).to_have_count(12)
            assert "139" in page.locator("#mug-count").inner_text()
            assert page.locator('[data-set="sku"] img:not([loading="lazy"])').count() == 0
            for _ in range(12):
                if not page.locator('[data-action="showMoreMugs"]').is_visible():
                    break
                before_count = page.locator('[data-set="sku"]').count()
                self.click(page, "showMoreMugs")
                expect(page.locator('[data-set="sku"]')).to_have_count(min(before_count + 12, 139))
            assert not page.locator('[data-action="showMoreMugs"]').is_visible(), "Catalog pagination did not terminate"
            all_skus = page.locator('[data-set="sku"]').evaluate_all("els=>els.map(e=>e.dataset.value)")
            assert len(all_skus) == 139 and set(all_skus) == expected
            assert "139" in page.locator("#mug-count").inner_text()
            page.locator('[data-set="sku"][data-value="10335"]').click()
            expect(page.locator('[data-set="sku"][data-value="10335"]')).to_have_attribute("aria-pressed", "true")
            expect(page.locator(".mugchosen")).to_contain_text("10335")
            expect(page.locator(".mugchosen img")).to_have_attribute("src", re.compile(r"/10335\.webp$"))
            zoom = page.locator('[data-action="zoomMug"]').first
            zoom.focus()
            zoom.press("Enter")
            expect(page.locator("#pro-mug-zoom")).to_be_visible()
            expect(page.locator("#pro-mug-zoom img")).to_have_attribute("src", re.compile(r"/10335\.webp$"))
            page.keyboard.press("Escape")
            expect(page.locator("#pro-mug-zoom")).not_to_be_visible()
            expect(zoom).to_be_focused()
            search = page.locator("#mug-search")
            search.fill("10335")
            expect(page.locator('[data-set="sku"]')).to_have_count(1)
            expect(search).to_be_focused()
            search.press("Home")
            search.press("ArrowRight")
            page.keyboard.insert_text("X")
            expect(page.locator("#mug-search")).to_have_value("1X0335")
            assert page.locator("#mug-search").evaluate("e=>e.selectionStart") == 2
            expect(page.locator('[data-set="sku"]')).to_have_count(0)
            assert self.state(page)["cfg"]["sku"] == "10335"
            page.locator("#mug-search").fill("")
            expect(page.locator('[data-set="sku"]')).to_have_count(12)
            for series in sorted({x["series"] for x in catalog}):
                page.locator("#mug-series").select_option(series)
                visible = page.locator('[data-set="sku"]').evaluate_all("els=>els.map(e=>e.dataset.value)")
                matching = {str(x["sku"]) if x["sku"] is not None else "classic" for x in catalog if x["series"] == series}
                assert set(visible).issubset(matching) and len(visible) == min(12, len(matching))
            page.locator("#mug-series").select_option("")
            page.locator("#mug-search").fill("classic")
            page.locator('[data-set="sku"][data-value="classic"]').click()
            assert page.locator(".mugchosen img").count() == 0
            expect(page.locator(".mugchosen")).to_contain_text("650")
            self.click(page, "saveRow")
            assert self.state(page)["cart"][0]["cfg"]["sku"] == "classic"
            self.click(page, "edit")
            assert self.state(page)["cfg"]["sku"] == "classic"
            assert page.locator("#mug-search").input_value() == "classic"
            self.click(page, "saveRow")
            self.click(page, "new")
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            assert self.state(page)["cfg"]["sku"] == ""

    def cart_prices(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos", {"copies": 20}))
            self.add_file(page)
            self.click(page, "params")
            self.click(page, "saveRow")
            self.click(page, "new")
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            page.locator('[data-set="sku"][data-value="classic"]').click()
            self.click(page, "saveRow")
            self.click(page, "new")
            page.locator('[data-service="id"]').click()
            self.add_file(page, "FM_TEST_NE_PRINT_ID.png")
            self.click(page, "params")
            self.click(page, "saveRow")
            assert self.state(page)["total"]["known"] == 1800
            assert not self.state(page)["total"]["unknown"]
            self.click(page, "review")
            assert page.locator("#pro-order-text").input_value().count(". ") >= 3
            self.click(page, "send")
            expect(page.locator('[data-action="transfer"]')).to_have_count(0)
            expect(page.locator('[data-route="human"]')).to_have_attribute("aria-pressed", "true")
            page.locator('[data-route="human"]').click()
            expect(page.locator(".channel-links a")).to_have_count(5)
            page.locator('[data-route="bot"]').click()
            expect(page.locator(".channel-links a")).to_have_count(3)
            self.click(page, "back")
            self.click(page, "back")
            self.click(page, "new")
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            unknown = page.evaluate("() => FMPro.skuKey(FMPro.catalog().find(x=>x.price===null))")
            page.locator("#mug-search").fill(unknown)
            page.locator('[data-set="sku"][data-value="' + unknown + '"]').click()
            self.click(page, "saveRow")
            assert self.state(page)["total"]["known"] == 1800 and self.state(page)["total"]["unknown"]
            expect(page.locator(".cartline").last).to_contain_text("Цену уточним")
            page.locator('.cartline [data-action="delete"]').last.click()
            assert self.state(page)["total"]["known"] == 1800 and not self.state(page)["total"]["unknown"]

    def file_quality_and_keyboard(self):
        with self.session() as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_file(page)
            self.add_file(page, "FM_TEST_DUPLICATE_431.png")
            self.add_file(page, "FM_TEST_LOW_431.png", LOW_PNG)
            assert "Совпадают" in page.locator(".filelist").inner_text() or "одинаковые" in page.locator(".filelist").inner_text()
            assert self.state(page)["actualFiles"] == 3
            self.click(page, "params")
            paper = page.locator('[data-set="paper"][data-value="Матовая"]')
            paper.focus()
            paper.press("Enter")
            expect(paper).to_be_focused()
            expect(paper).to_have_attribute("aria-pressed", "true")
            glossy = page.locator('[data-set="paper"][data-value="Глянцевая"]')
            glossy.focus()
            glossy.press("Space")
            expect(glossy).to_be_focused()
            expect(glossy).to_have_attribute("aria-pressed", "true")
            page.locator('[data-config="individual"]').check()
            for index, copies in enumerate((1, 3, 5)):
                field = page.locator('[data-file-copies="' + str(index) + '"]')
                field.fill(str(copies))
                field.press("Tab")
            self.click(page, "saveRow")
            assert self.state(page)["cart"][0]["fileCopies"] == [1, 3, 5]
            assert self.state(page)["total"]["known"] == 315
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function("() => Boolean(window.FMProState)")
            assert self.state(page)["cart"][0]["fileCopies"] == [1, 3, 5]
            assert self.state(page)["cart"][0]["actualFiles"] == 0

    def responsive_route(self, width):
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
            with page.expect_popup() as popup_info:
                self.click(page, "transfer")
            receiver = popup_info.value
            receiver.wait_for_load_state("domcontentloaded")
            expect(receiver.locator("#receive-summary")).to_be_visible()
            expect(receiver.locator("#receive-accept")).to_be_enabled()
            assert receiver.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1")
            assert urlsplit(receiver.url).fragment == ""
            if width == 390:
                self.shot(receiver, "07-confirm-in-agfa")
            self.screen_checks.append({"screen": "07-confirm-in-agfa", "width": width,
                                       "check": self.current_check, "status": "PASS"})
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
            # The UI remains before actual sending; this is not delivery evidence.
            assert not any(r["method"] not in ("GET", "HEAD") for r in self.requests)

        # Each width also exercises different control types and long product names.
        # Keep these routes short: the 139-model exhaustive test is done once.
        with self.session(width) as (_, page):
            self.open(page, SMART + fragment("id", {"idFormat": "4x6"}))
            self.add_file(page, "FM_TEST_NE_PRINT_ID.png")
            self.click(page, "params")
            expect(page.locator('[data-set="idFormat"][data-value="4x6"]')).to_have_attribute("aria-pressed", "true")
            self.layout(page, "10-id-parameters", width)
            self.click(page, "saveRow")
            assert self.state(page)["total"]["known"] == 450
            self.layout(page, "11-id-cart", width)

        with self.session(width) as (_, page):
            document_cfg = {"docFormat": "A4", "color": "Цветная", "sides": "Двусторонняя",
                            "scale": "100%", "pages": "1,3-5", "copies": 2}
            self.open(page, SMART + fragment("documents", document_cfg))
            self.add_file(page, "FM_TEST_NE_PRINT_431.pdf", PDF, "application/pdf")
            self.click(page, "params")
            for key in ("docFormat","color","sides","scale"):
                value=document_cfg[key]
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
            page.evaluate("() => window.scrollTo(0, 0)")
            self.layout(page, "15-mug-selected", width)
            self.click(page, "saveRow")
            self.layout(page, "16-mug-cart", width)
            self.click(page, "review")
            self.click(page, "send")
            expect(page.locator('[data-action="transfer"]')).to_have_count(0)
            expect(page.locator('[data-route="human"]')).to_have_attribute("aria-pressed", "true")
            page.locator('[data-route="human"]').click()
            expect(page.locator(".channel-links a")).to_have_count(5)
            self.layout(page, "17-mug-manual-handoff", width)

    def enlarged_text(self):
        def grow(page):
            # Test-only genuine text growth, including px-based controls.
            # Snapshot before changes avoids doubling inherited sizes repeatedly.
            page.evaluate("""() => {
              const rows = [...document.querySelectorAll('body *')].map(e=>[e,parseFloat(getComputedStyle(e).fontSize)]);
              for (const [e,size] of rows) if(Number.isFinite(size)) {
                e.dataset.fmTestOriginalFont=e.style.fontSize;
                e.style.fontSize=(size*2)+'px';
              }
            }""")

        def reset_growth(page):
            page.evaluate("""() => {
              for (const e of document.querySelectorAll('[data-fm-test-original-font]')) {
                e.style.fontSize=e.dataset.fmTestOriginalFont;
                delete e.dataset.fmTestOriginalFont;
              }
            }""")

        def focus_visible(page, locator, label):
            locator.focus()
            locator.scroll_into_view_if_needed()
            expect(locator).to_be_focused()
            bounds = locator.evaluate("""e => {
              const r=e.getBoundingClientRect(), x=r.left+r.width/2, y=r.top+r.height/2;
              const hit=document.elementFromPoint(x,y);
              return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,
                viewportWidth:innerWidth,viewportHeight:innerHeight,unobscured:hit===e||e.contains(hit)};
            }""")
            assert bounds["left"] >= -1 and bounds["right"] <= bounds["viewportWidth"] + 1, (label, bounds)
            assert bounds["top"] >= -1 and bounds["bottom"] <= bounds["viewportHeight"] + 1, (label, bounds)
            assert bounds["unobscured"], (label, "focused control is covered", bounds)

        with self.session(320) as (_, page):
            self.open(page, SMART + fragment("photos"))
            self.add_file(page)
            self.click(page, "params")
            grow(page)
            assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1"), "200% text overflows"
            paper = page.locator('[data-set="paper"][data-value="Матовая"]')
            focus_visible(page, paper, "paper at 200%")
            self.screen_checks.append({"screen": "photo-parameters", "width": 320, "text_scale": 2,
                                       "check": self.current_check, "status": "PASS"})
            self.shot(page, "09-text-200-percent")

        with self.session(320) as (_, page):
            self.open(page)
            page.locator('[data-service="mugs"]').click()
            self.click(page, "params")
            page.locator("#mug-search").fill("10335")
            page.locator('[data-set="sku"][data-value="10335"]').click()
            grow(page)
            assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1"), "200% catalog text overflows"
            focus_visible(page, page.locator("#mug-search"), "catalog search at 200%")
            focus_visible(page, page.locator('[data-action="saveRow"]'), "catalog primary action at 200%")
            self.screen_checks.append({"screen": "mug-catalog", "width": 320, "text_scale": 2,
                                       "check": self.current_check, "status": "PASS"})
            self.shot(page, "18-catalog-text-200-percent")
            reset_growth(page)
            self.click(page, "saveRow")
            grow(page)
            assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1"), "200% cart text overflows"
            focus_visible(page, page.locator('[data-action="edit"]'), "cart edit at 200%")
            focus_visible(page, page.locator('[data-action="review"]'), "cart primary action at 200%")
            self.screen_checks.append({"screen": "mug-cart", "width": 320, "text_scale": 2,
                                       "check": self.current_check, "status": "PASS"})
            self.shot(page, "19-cart-text-200-percent")

    def cross_tab_guard(self):
        with self.session() as (context, page):
            self.open(page, SMART + fragment("id", {"idFormat": "4x6"}))
            self.add_file(page)
            self.click(page, "params")
            self.click(page, "saveRow")
            # The diagnostic getter intentionally omits free-form notes.
            # This neutral test order has none; do not extend that getter.
            url = page.evaluate("() => FMTransfer.makeURL(FMProState.read().cart.map(r=>({...r,cfg:{...r.cfg,notes:''}})))")
            first = context.new_page()
            second = context.new_page()
            first.goto(url, wait_until="domcontentloaded")
            second.goto(url, wait_until="domcontentloaded")
            expect(first.locator("#receive-accept")).to_be_enabled()
            expect(second.locator("#receive-accept")).to_be_enabled()
            first.locator("#receive-accept").click()
            expect(first.locator("#upload-kind")).to_have_value("id450")
            expect(second.locator("#receive-accept")).to_be_disabled()
            expect(second.locator("#receive-message")).to_contain_text("другой вкладке")
            existing = first.evaluate("() => sessionStorage.getItem('fotomag.order.v1')")
            first.goto(url, wait_until="domcontentloaded")
            expect(first.locator("#receive-accept")).to_be_disabled()
            assert first.evaluate("() => sessionStorage.getItem('fotomag.order.v1')") == existing

    def write_report(self, status, failure=None):
        try:
            commit = subprocess.check_output(["git", "-C", str(self.root), "rev-parse", "HEAD"], text=True).strip()
        except Exception:
            commit = "unknown"
        try:
            dirty = bool(subprocess.check_output(["git", "-C", str(self.root), "status", "--porcelain"], text=True).strip())
        except Exception:
            dirty = None
        names = (self.root / "scripts/public_release_files.txt").read_text(encoding="utf-8").splitlines()
        names += ["scripts/test_smart_order_431.py", "scripts/test_smart_order_431.cjs"]
        source_hashes = {name: hashlib.sha256((self.root / name).read_bytes()).hexdigest() for name in sorted(names)}
        completed_widths = [width for width in WIDTHS if any(row["id"] == "responsive-" + str(width) and row["status"] == "PASS" for row in self.rows)]
        report = {"status": status, "commit": commit, "working_tree_dirty": dirty, "source_sha256": source_hashes, "scope": "Intercepted source test only. No live API, real delivery, physical phone or external network test. Geometry, selected focus paths and text growth are not a full WCAG audit.",
                  "checks": self.rows, "configured_widths": WIDTHS, "actually_tested_widths": completed_widths,
                  "screen_checks": self.screen_checks, "screenshots": self.screenshots, "screenshot_checks": self.screenshot_checks, "javascript_errors": self.errors,
                  "measurements": self.measurements,
                  "blocked_requests": self.blocked, "request_count": len(self.requests), "failure": failure,
                  "fixture_sha256": hashlib.sha256(PNG).hexdigest()}
        (self.output / "SMART431_BROWSER.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--browser-executable", type=Path, default=None, help="Use an existing, approved Chrome/Chromium executable")
    parser.add_argument("--only", default="", help="Run only the named check (e.g. mugs or responsive-390)")
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.output.resolve() if args.output else Path(tempfile.mkdtemp(prefix="fotomag431-"))
    if output.is_relative_to(root):
        raise SystemExit("Keep private evidence outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    with sync_playwright() as pw:
        candidates = [args.browser_executable] if args.browser_executable else [shutil.which(name) for name in ("google-chrome", "chromium", "chrome")]
        if not args.browser_executable and os.name == "nt":
            candidates += [Path(os.environ[key]) / "Google/Chrome/Application/chrome.exe"
                           for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if os.environ.get(key)]
        executable = next((str(value) for value in candidates if value and Path(value).is_file()), None)
        if args.browser_executable and executable is None:
            raise SystemExit("The specified existing browser executable is not a file")
        browser = pw.chromium.launch(executable_path=executable, headless=True, args=["--disable-background-networking", "--host-resolver-rules=MAP screamble123h.github.io ~NOTFOUND, MAP fotomag-izhevsk.dynv6.net ~NOTFOUND"])
        audit = Audit(browser, root, output)
        checks = [("number-blur", audit.number_blur), ("load-resilience", audit.load_resilience), ("entry-links", audit.entry_links), ("entry-parameters", audit.entry_parameters), ("conflict-restore", audit.conflict_and_restore),
                  ("invalid-entry", audit.invalid_entry), ("mugs", audit.mugs), ("cart-prices", audit.cart_prices),
                  ("file-quality-keyboard", audit.file_quality_and_keyboard), ("enlarged-text", audit.enlarged_text), ("cross-tab-guard", audit.cross_tab_guard)]
        checks += [("responsive-" + str(w), lambda w=w: audit.responsive_route(w)) for w in WIDTHS]
        try:
            selected = [(name, fn) for name, fn in checks if not args.only or name == args.only]
            assert selected, "Unknown check name"
            for name, fn in selected:
                audit.check(name, fn)
            assert not audit.errors, audit.errors
            assert not audit.blocked, audit.blocked
            audit.write_report("PASS")
            print(json.dumps({"status": "PASS", "checks": len(audit.rows), "report": str(output / "SMART431_BROWSER.json"), "scope": "Isolated browser; no real delivery"}))
        except Exception as error:
            audit.write_report("FAIL", str(error))
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main()
