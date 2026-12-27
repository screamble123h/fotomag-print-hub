"""Capture comparable real FotoMag 4.3 / 4.3.1 screens without network orders.

Run only against the existing approved baseline and candidate directories.
All HTTP is served from those directories through the existing Audit harness.
One installed headless Chrome is used, with fresh contexts for each route.
No live API, message, receipt, upload or production configuration is created.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from playwright.sync_api import expect, sync_playwright

WIDTH, HEIGHT = 390, 844
BASELINE_COMMIT = "831a0cc16ae3611349d44f9b54ffed87d3bc38d3"
OLD_SCREENS = (
    "01-home.jpg", "02-id.jpg", "03-photo.jpg", "04-documents.jpg", "05-gifts.jpg", "06-mugs.jpg",
    "07-smart-services.jpg", "08-smart-files.jpg", "09-smart-parameters.jpg", "10-smart-cart.jpg",
    "11-smart-review.jpg", "12-smart-send.jpg", "13-confirm.jpg", "14-lan-upload.jpg", "15-smart-mugs.jpg",
    "16-manual.jpg", "smart-id.jpg", "smart-documents.jpg", "smart-gifts.jpg", "01-home-settled.jpg",
    "07-smart-services-settled.jpg", "smart-id-settled.jpg", "15-smart-mugs-settled.jpg",
)
SCREENS = {
    "01-service-selection": "Выбор услуги: верхняя часть Smart Order",
    "02-id-format": "Фото на документы после входа из выбранного 40×60 мм",
    "03-mug-catalog": "Новая кружка: исходное состояние каталога",
    "04-service-cards": "Полная внутренняя витрина восьми услуг",
    "05-photo-parameters": "Параметры фотопечати",
    "06-mixed-cart": "Корзина: 700 + 650 + 450 = 1800 ₽",
    "07-order-review": "Проверка заказа перед выбором способа передачи",
}
# The owner explicitly replaced the two expanded channel panels on 08.12.2026.
# Everything outside that block still has to match the approved baseline.
HOME_COMPONENTS = {
    "header": ".fm-head",
    "hero": ".fm-hero-art",
    "call-and-wifi": ".fm-head-actions",
    "service-heading": ".service-heading",
    "services": ".fm-home .app-grid",
    "address": ".fm-home .fm-addr",
    "documents": ".fm-extra",
    "direct-upload": ".quick-upload",
    "reviews": ".fm-home .reviews",
    "visit": ".fm-home .visit",
    "contact": ".fm-home .social-contact",
    "footer": ".site-foot",
    "dock": "nav.dock",
}
HOME_FIXED_POSITION = {"header", "hero", "dock"}
# Keep detailed comparison images at 2x; owner-facing full-page evidence stays 1x.
# The requested row moves following content by 125.5 CSS px (251 device pixels).
# CI219/220 showed that DPR alone cannot stabilize it: Blink snaps paint edges in
# CSS pixels, and locator.screenshot encloses fractional bounds in integer CSS
# pixels. Strict comparisons therefore use a separate, explicitly registered
# layout: the approved changed row receives a temporary bottom margin that
# restores the baseline flow origin. The replaced old bot panel's own shadow is
# also removed in that context: its 6px blur paints 38 pixels into the adjacent
# protected buttons' transparent edge, changing each RGB channel by 1 (CI222).
# No protected style is changed.
# Raw geometry/DOM/computed styles are checked separately, all original images
# remain available, and no pixel tolerance or trimming of edges is used.
HOME_COMPARISON_DENSITY = 2
HOME_REGISTRATION_STYLES = {
    "before": (".fm-panel--bot", ("box-shadow", "margin-bottom")),
    "after": (".fm-order-choices", ("margin-bottom",)),
}
HOME_PROTECTED_ASSETS = (
    "assets/fotomag_logo_official.svg", "assets/home-approved.webp",
    "assets/FotoMag_FACADE_APPROVED_web.webp", "assets/fm.svg",
    "assets/manrope-cyrillic-ext.woff2", "assets/manrope-cyrillic.woff2",
    "assets/manrope-latin.woff2", "assets/mug-catalog.json",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now_local():
    try:
        zone = ZoneInfo("Europe/Samara")
    except ZoneInfoNotFoundError:
        zone = timezone(timedelta(hours=4))
    return datetime.now(zone).isoformat()


def git_info(root):
    def run(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True, timeout=15, stderr=subprocess.DEVNULL).strip()
    inventory = root / "scripts/public_release_files.txt"
    names = [name.strip() for name in inventory.read_text(encoding="utf-8").splitlines()
             if name.strip() and not name.lstrip().startswith("#")]
    # git archive baselines intentionally have no .git directory.
    try:
        commit, branch, dirty = run("rev-parse", "HEAD"), run("branch", "--show-current"), bool(run("status", "--porcelain"))
    except subprocess.CalledProcessError:
        commit, branch, dirty = None, None, None
    return {"directory": str(root), "head": commit, "branch": branch, "working_tree_dirty": dirty,
            "source_sha256": {name: sha(root / name) for name in sorted(set(names))}}


def import_harness(candidate):
    script = candidate / "scripts/test_smart_order_431.py"
    spec = importlib.util.spec_from_file_location("fotomag431_audit", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def classes(module):
    class Demo(module.Audit):
        def __init__(self, browser, root, output, label, home_reference=None):
            super().__init__(browser, root, output)
            self.label = label
            self.action_routes, self.captures, self.observations = {}, [], {}
            self.home_reference = home_reference

        @contextmanager
        def session(self, width=WIDTH, device_scale_factor=1):
            context = self.browser.new_context(viewport={"width": width, "height": HEIGHT}, device_scale_factor=device_scale_factor,
                                               locale="ru-RU", timezone_id="Europe/Samara",
                                               reduced_motion="reduce", service_workers="block")
            context.route("**/*", self.serve)
            context.on("page", lambda page: page.on("pageerror", lambda error: self.errors.append(str(error))))
            page = context.new_page()
            try:
                yield context, page
            finally:
                context.close()

        def step(self, page, route_name, label, selector, value=None, kind="click"):
            if kind == "click":
                page.locator(selector).click()
            elif kind == "fill":
                page.locator(selector).fill(str(value))
            elif kind == "files":
                if value == "pdf":
                    self.add_file(page, "FM_TEST_NE_PRINT_431.pdf", module.PDF, "application/pdf")
                else:
                    self.add_file(page)
            elif kind == "blur":
                page.locator(selector).press("Tab")
            else:
                raise ValueError("Unsupported action")
            # Blur/scroll/wait are harness navigation, not a counted user decision.
            if kind != "blur":
                self.action_routes.setdefault(route_name, []).append({"number": len(self.action_routes.get(route_name, [])) + 1,
                                                                      "action": label, "kind": kind, "selector": selector})

        def screenshot(self, page, name, full=False, png=False, top=True):
            if top:
                page.evaluate("() => window.scrollTo(0,0)")
            page.evaluate("() => document.fonts.ready")
            if full:
                # Trigger lazy images in the actual page, sequentially and bounded.
                height = page.evaluate("() => document.documentElement.scrollHeight")
                assert height < 18000, "Unexpectedly large demonstration page"
                for y in range(0, height, 600):
                    page.evaluate("y => window.scrollTo(0,y)", y)
                    page.wait_for_function("() => Array.from(document.images).filter(i=>{const r=i.getBoundingClientRect();return r.top<innerHeight&&r.bottom>0}).every(i=>i.complete&&i.naturalWidth>0)")
                page.evaluate("() => window.scrollTo(0,0)")
            page.wait_for_function("() => Array.from(document.images).filter(i=>{const r=i.getBoundingClientRect();return r.top<innerHeight&&r.bottom>0}).every(i=>i.complete&&i.naturalWidth>0)")
            extension = ".png" if png else ".jpg"
            file = self.output / (name + extension)
            if png:
                page.screenshot(path=str(file), type="png", full_page=full, animations="disabled")
            else:
                page.screenshot(path=str(file), type="jpeg", quality=88, full_page=full, animations="disabled")
            row = {"name": name, "title": SCREENS.get(name, name), "file": str(file), "sha256": sha(file),
                   "viewport": {"width": WIDTH, "height": HEIGHT}, "full_page": full,
                   "url": page.url, "horizontal_overflow": page.evaluate("() => document.documentElement.scrollWidth > innerWidth+1")}
            if page.locator("#pro-main").count():
                row["step"] = page.evaluate("() => window.FMProState?.read().step")
            self.captures.append(row)
            print(json.dumps({"capture": self.label + "/" + name, "bytes": file.stat().st_size}, ensure_ascii=True), flush=True)

        def home_and_services(self):
            with self.session() as (_, page):
                page.goto(module.PUBLIC, wait_until="load")
                self.screenshot(page, "00-home-protected", full=True, png=True)
                self.open(page)
                self.screenshot(page, "01-service-selection")
                self.screenshot(page, "04-service-cards", full=True)
            with self.session(device_scale_factor=HOME_COMPARISON_DENSITY) as (_, page):
                page.goto(module.PUBLIC, wait_until="load")
                self.capture_home_components(page)

        def component_capture(self, page, name, selector):
            component = page.locator(selector)
            expect(component).to_have_count(1)
            component.scroll_into_view_if_needed()
            page.evaluate("() => document.fonts.ready")
            component.evaluate("""async node => {
                await Promise.all(Array.from(node.querySelectorAll('img'), async image => {
                    let deadline;
                    try {
                        await Promise.race([
                            image.decode(),
                            new Promise((_, reject) => {
                                deadline=setTimeout(()=>reject(new Error('Protected component image did not load')),5000);
                            })
                        ]);
                        if (!image.complete || image.naturalWidth<=0) throw new Error('Protected component image is invalid');
                    } finally { clearTimeout(deadline); }
                }));
            }""")
            state = component.evaluate("""node => {
                const r=node.getBoundingClientRect(), scroller=document.getElementById('screen-scroll');
                const inScroller=scroller.contains(node);
                const style = (element, pseudo=null) => {
                    const computed=getComputedStyle(element,pseudo);
                    return Object.fromEntries(Array.from(computed).sort().map(key=>[key,computed.getPropertyValue(key)]));
                };
                const elements=[node,...node.querySelectorAll('*')];
                return {
                    geometry:{x:r.x, y:r.y+(inScroller?scroller.scrollTop:0),
                              width:r.width, height:r.height, in_scroller:inScroller},
                    viewport_geometry:{x:r.x,y:r.y,width:r.width,height:r.height},
                    scroll_top:scroller.scrollTop,
                    styles:elements.map(element=>({tag:element.tagName,normal:style(element),
                            before:style(element,'::before'),after:style(element,'::after')})),
                    descendants:elements.map(element=>{
                        const child=element.getBoundingClientRect();
                        const hasBox=element.getClientRects().length>0;
                        // display:none descendants have an empty 0,0,0,0 rect.
                        // Subtracting the parent's origin invents movement for
                        // them. Preserve box presence and all their DOM/styles,
                        // but only express real layout boxes relative to root.
                        return {tag:element.tagName,has_layout_box:hasBox,
                                x:hasBox?child.x-r.x:child.x,y:hasBox?child.y-r.y:child.y,
                                width:child.width,height:child.height};
                    }),
                    html:node.outerHTML,
                };
            }""")
            geometry = state["geometry"]
            assert 0 < geometry["height"] < HEIGHT - 60, (selector, geometry)
            file = self.output / ("00-" + name + ".png")
            clip = state["viewport_geometry"]
            assert clip["x"] >= 0 and clip["y"] >= 0 and clip["x"] + clip["width"] <= WIDTH
            assert clip["y"] + clip["height"] <= HEIGHT, (selector, clip)
            # screenshotElement rounds its crop to whole CSS pixels before DPR.
            # The page clip preserves the measured fractional component bounds.
            page.screenshot(path=str(file), type="png", clip=clip, animations="disabled")
            styles = json.dumps(state["styles"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            state_file = self.output / ("00-" + name + "-state.json")
            state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            row = {"name": "00-" + name, "selector": selector, "file": str(file),
                   "sha256": sha(file), "geometry": geometry,
                   "viewport_geometry": clip, "scroll_top": state["scroll_top"],
                   "dom_sha256": hashlib.sha256(state["html"].encode("utf-8")).hexdigest(),
                   "computed_styles_sha256": hashlib.sha256(styles.encode("utf-8")).hexdigest(),
                   "descendant_geometry": state["descendants"], "state_file": str(state_file),
                   "viewport": {"width": WIDTH, "height": HEIGHT,
                                "device_scale_factor": page.evaluate("() => devicePixelRatio")}, "url": page.url}
            self.captures.append(row)
            print(json.dumps({"capture": self.label + "/00-" + name, "bytes": file.stat().st_size}, ensure_ascii=True), flush=True)
            return row

        def capture_home_components(self, page):
            self.observations["protected_home_components"] = {
                name: self.component_capture(page, "protected-" + name, selector)
                for name, selector in HOME_COMPONENTS.items()
            }
            if self.label == "after":
                choices = page.locator(".fm-order-choices")
                expect(choices).to_have_count(1)
                expect(choices.locator("button")).to_have_count(2)
                expect(choices.locator("a")).to_have_count(0)
                bots = choices.locator("#bot-primary-cta")
                personal = choices.locator("#quick-personal")
                expect(bots).to_have_attribute("data-action", "bots")
                expect(personal).to_have_attribute("data-action", "personal")
                expect(bots.locator("strong")).to_have_text("Автоматическая отправка")
                expect(bots.locator("small")).to_have_text("Через бота")
                expect(personal.locator("strong")).to_have_text("Ручная отправка")
                expect(personal.locator("small")).to_have_text("Лично Александру")
                choices.scroll_into_view_if_needed()
                left, right = bots.bounding_box(), personal.bounding_box()
                assert left and right and left["width"] > 0 and right["width"] > 0
                assert abs(left["y"] - right["y"]) <= 1, (left, right)
                assert left["x"] + left["width"] <= right["x"] + 1, (left, right)
                capture = self.component_capture(page, "requested-order-choices", ".fm-order-choices")
                self.observations["requested_home_change"] = {
                    "status": "PASS", "owner_request_date": "2026-12-09",
                    "left": "bots", "right": "personal", "capture": capture,
                    "scope": "Two channel-choice buttons replace the two expanded panels; dialog channel counts and destinations are checked by the existing UI and public-site gates.",
                }
            else:
                self.observations["previous_home_panels"] = {
                    "personal": self.component_capture(page, "previous-personal-panel", ".fm-panel--direct"),
                    "bots": self.component_capture(page, "previous-bot-panel", ".fm-panel--bot"),
                }
            page.locator("#screen-scroll").evaluate("node=>{node.scrollTop=0}")

        def capture_registered_home(self, page, target_y):
            raw = self.observations["protected_home_components"]
            original_html = page.locator("html").evaluate("node=>node.outerHTML")
            allowed_selector, allowed_properties = HOME_REGISTRATION_STYLES[self.label]
            changed = page.locator(allowed_selector)
            expect(changed).to_have_count(1)
            original_style = changed.get_attribute("style")
            style_declarations = "node=>Object.fromEntries(Array.from(node.style).map(key=>[key,{value:node.style.getPropertyValue(key),priority:node.style.getPropertyPriority(key)}]))"
            original_declarations = changed.evaluate(style_declarations)
            delta = target_y - raw["services"]["geometry"]["y"]
            assert 0 <= delta < HEIGHT, ("Unexpected registration shift", delta)
            registration = {"scope": "Test-only flow registration and removal of the replaced old panel's overflowing shadow; not an owner preview.",
                            "margin_bottom_added_css_px": delta, "allowed_node": allowed_selector,
                            "allowed_style_properties": allowed_properties,
                            "replaced_panel_shadow_removed": self.label == "before",
                            "raw_document_sha256": hashlib.sha256(original_html.encode("utf-8")).hexdigest()}
            self.observations["home_capture_registration"] = registration
            try:
                updates = {}
                if delta:
                    updates["margin-bottom"] = changed.evaluate("""(node,delta)=>{
                        const margin=Number.parseFloat(getComputedStyle(node).marginBottom);
                        if (!Number.isFinite(margin)) throw new Error('Invalid registration margin');
                        const value=(margin+delta)+'px';
                        node.style.setProperty('margin-bottom',value,'important');
                        return node.style.getPropertyValue('margin-bottom');
                    }""", delta)
                if self.label == "before":
                    changed.evaluate("node=>node.style.setProperty('box-shadow','none','important')")
                    updates["box-shadow"] = "none"
                assert set(updates).issubset(allowed_properties), "Unapproved registration property"
                expected_declarations = {**original_declarations, **{
                    key: {"value": value, "priority": "important"} for key, value in updates.items()
                }}
                assert changed.evaluate(style_declarations) == expected_declarations, "Registration changed an unapproved style property"
                registration["only_allowed_style_property_changed"] = True
                # The only DOM change allowed for comparison is that row's style.
                # A cloned document restores it solely for this exact equality check.
                registered_html = page.locator("html").evaluate("""(node,original)=>{
                    const clone=node.cloneNode(true);
                    const choice=clone.querySelector(original.selector);
                    if (original.style===null) choice.removeAttribute('style');
                    else choice.setAttribute('style',original.style);
                    return clone.outerHTML;
                }""", {"selector": allowed_selector, "style": original_style})
                assert registered_html == original_html, "Registration changed DOM outside the approved row style"
                registration["only_allowed_node_changed"] = True
                page.locator("#screen-scroll").evaluate("node=>{node.scrollTop=0}")
                registered = {}
                self.observations["registered_home_components"] = registered
                for name, selector in HOME_COMPONENTS.items():
                    capture = self.component_capture(page, "registered-protected-" + name, selector)
                    registered[name] = capture
                    expected = {**raw[name]["geometry"]}
                    if name not in HOME_FIXED_POSITION:
                        expected["y"] += delta
                    assert capture["geometry"] == expected, ("Registered boundary differs", name, capture["geometry"], expected)
                    assert capture["dom_sha256"] == raw[name]["dom_sha256"], ("Registration changed protected DOM", name)
                    assert capture["computed_styles_sha256"] == raw[name]["computed_styles_sha256"], ("Registration changed protected computed styles", name)
                    assert same_descendants(capture["descendant_geometry"], raw[name]["descendant_geometry"]), ("Registration changed protected internal layout", name)
                registration["registered_boundaries_match_baseline"] = True
                registration["protected_dom_styles_and_internal_layout_unchanged"] = True
            finally:
                changed.evaluate("""(node,style)=>{
                    if (style===null) node.removeAttribute('style');
                    else node.setAttribute('style',style);
                }""", original_style)
                assert page.locator("html").evaluate("node=>node.outerHTML") == original_html, "Comparison DOM was not restored exactly"
                registration["original_dom_restored"] = True
                page.locator("#screen-scroll").evaluate("node=>{node.scrollTop=0}")

        def id_route(self):
            route = "id-40x60-to-send"
            with self.session() as (_, page):
                page.goto(module.PUBLIC, wait_until="load")
                self.step(page, route, "Открыть фото на документы", "#quick-id-photo")
                self.step(page, route, "Выбрать 40×60 мм", '[data-format="4x6"]')
                page.locator('#sheet-body a[href*="assets/smart-order/index.html"]').wait_for(state="attached")
                if page.locator("#id-extras:not([open])").count():
                    self.step(page, route, "Открыть помощь и другие варианты заказа", "#id-extras summary")
                self.step(page, route, "Открыть Smart Order", '#sheet-body a[href*="assets/smart-order/index.html"]')
                page.wait_for_function("() => Boolean(window.FMProState)")
                repeated_service = self.state(page)["step"] == 0
                if repeated_service:
                    self.step(page, route, "Повторно выбрать фото на документы", '[data-service="id"]')
                self.step(page, route, "Выбрать нейтральный исходник", "#pro-files", kind="files")
                self.step(page, route, "Открыть параметры", '[data-action="params"]')
                observed = page.locator('[data-set="idFormat"][aria-pressed="true"]').get_attribute("data-value")
                self.observations["id_entry"] = {"requested_format": "4x6", "observed_format_before_correction": observed,
                                                  "service_reselected": repeated_service}
                # Capture the actual observed behavior before any corrective action.
                self.screenshot(page, "02-id-format")
                if observed != "4x6":
                    self.step(page, route, "Повторно восстановить выбранные 40×60 мм", '[data-set="idFormat"][data-value="4x6"]')
                self.step(page, route, "Добавить комплект в корзину", '[data-action="saveRow"]')
                assert self.state(page)["cart"][0]["cfg"]["idFormat"] == "4x6"
                self.step(page, route, "Проверить заказ", '[data-action="review"]')
                self.screenshot(page, "07-order-review", full=True)
                self.step(page, route, "Выбрать способ передачи", '[data-action="send"]')
                self.screenshot(page, "08-transfer-not-submitted", full=True)
                self.observations["id_entry"]["final_amount"] = self.state(page)["total"]["known"]
                assert self.state(page)["total"]["known"] == 450
                # Deliberately stop before transfer, receiver or any API.

        def service_entry_actions(self):
            for button, service in (("#quick-print-photo", "photos"), ("#quick-documents", "documents")):
                route = service + "-entry-to-send"
                with self.session() as (_, page):
                    page.goto(module.PUBLIC, wait_until="load")
                    self.step(page, route, "Открыть раздел услуги", button)
                    self.step(page, route, "Открыть Smart Order", '#sheet-body a[href*="assets/smart-order/index.html"]')
                    page.wait_for_function("() => Boolean(window.FMProState)")
                    if self.state(page)["step"] == 0:
                        self.step(page, route, "Повторно выбрать услугу", '[data-service="' + service + '"]')
                    self.step(page, route, "Выбрать нейтральный исходник", "#pro-files", "pdf" if service == "documents" else None, "files")
                    self.step(page, route, "Открыть параметры", '[data-action="params"]')
                    self.step(page, route, "Добавить в корзину", '[data-action="saveRow"]')
                    assert self.state(page)["cart"][0]["service"] == service
                    self.step(page, route, "Проверить заказ", '[data-action="review"]')
                    self.step(page, route, "Выбрать способ передачи", '[data-action="send"]')

        def mugs_route(self):
            with self.session() as (_, page):
                self.open(page)
                page.locator('[data-service="mugs"]').click()
                self.click(page, "params")
                selected = page.locator('[data-set="sku"].selected')
                self.observations["new_mug"] = {"selected_skus": selected.evaluate_all("els=>els.map(e=>e.dataset.value)"),
                                                "save_enabled": page.locator('[data-action="saveRow"]').is_enabled(),
                                                "visible_models": page.locator('[data-set="sku"]').count(),
                                                "has_more_button": page.locator('[data-action="showMoreMugs"]').count() > 0}
                self.screenshot(page, "03-mug-catalog")
                page.locator("#mug-search").fill("10335")
                page.locator("#mug-search").press("Tab")
                page.locator('[data-set="sku"][data-value="10335"]').click()
                expect(page.locator(".mugchosen img")).to_have_attribute("src", __import__("re").compile(r"/10335\.webp$"))
                self.screenshot(page, "03b-mug-explicit-selection")

        def photo_and_cart(self):
            route = "mixed-cart-demonstration"
            with self.session() as (_, page):
                self.open(page)
                self.step(page, route, "Выбрать фотопечать", '[data-service="photos"]')
                self.step(page, route, "Выбрать нейтральный исходник", "#pro-files", kind="files")
                self.step(page, route, "Открыть параметры", '[data-action="params"]')
                self.step(page, route, "Выбрать матовую бумагу", '[data-set="paper"][data-value="Матовая"]')
                self.step(page, route, "Указать 20 отпечатков", '[data-config="copies"]', 20, "fill")
                # Explicit blur keeps the two versions comparable; the separate
                # number-blur regression tests one-click behavior without this aid.
                self.step(page, route, "Зафиксировать ввод", '[data-config="copies"]', kind="blur")
                self.screenshot(page, "05-photo-parameters", full=True)
                self.step(page, route, "Добавить фотопечать", '[data-action="saveRow"]')
                assert self.state(page)["total"]["known"] == 700
                self.step(page, route, "Добавить ещё услугу", '[data-action="new"]')
                self.step(page, route, "Выбрать кружки", '[data-service="mugs"]')
                self.step(page, route, "Открыть каталог", '[data-action="params"]')
                self.step(page, route, "Явно выбрать классическую белую кружку", '[data-set="sku"][data-value="classic"]')
                self.step(page, route, "Добавить кружку", '[data-action="saveRow"]')
                self.step(page, route, "Добавить ещё услугу", '[data-action="new"]')
                self.step(page, route, "Выбрать фото на документы", '[data-service="id"]')
                self.step(page, route, "Выбрать нейтральный исходник", "#pro-files", kind="files")
                self.step(page, route, "Открыть параметры", '[data-action="params"]')
                self.step(page, route, "Добавить комплект", '[data-action="saveRow"]')
                state = self.state(page)
                assert len(state["cart"]) == 3 and state["total"]["known"] == 1800 and not state["total"]["unknown"]
                self.observations["mixed_cart"] = state
                self.screenshot(page, "06-mixed-cart", full=True)

        def run(self):
            initial_source = git_info(self.root)
            self.home_and_services()
            self.id_route()
            self.service_entry_actions()
            self.mugs_route()
            self.photo_and_cart()
            assert not self.errors, self.errors
            assert not self.blocked, self.blocked
            assert not any("/api/" in r["url"] for r in self.requests), "No receiver API should be requested during demonstration"
            final_source = git_info(self.root)
            assert initial_source["source_sha256"] == final_source["source_sha256"], "Source files changed during screenshot capture"
            return {"status": "PASS", "source": final_source, "source_unchanged_during_capture": True, "captures": self.captures,
                    "action_routes": self.action_routes, "observations": self.observations,
                    "javascript_errors": self.errors, "blocked_requests": self.blocked,
                    "request_count": len(self.requests)}

    return Demo


def compare_home(before, after):
    equal = before.read_bytes() == after.read_bytes()
    return {"status": "IDENTICAL" if equal else "PNG_BYTES_DIFFER_MANUAL_REVIEW_REQUIRED",
            "exact_png_bytes_equal": equal, "before_sha256": sha(before), "after_sha256": sha(after),
            "interpretation": "Equal PNG bytes prove the same rendered pixels. Different PNG bytes require visual review and do not by themselves establish which pixels changed."}


def same_descendants(before, after):
    return len(before) == len(after) and all(
        a["tag"] == b["tag"] and a["has_layout_box"] == b["has_layout_box"] and
        all(abs(a[key] - b[key]) < .02 for key in ("x", "y", "width", "height"))
        for a, b in zip(before, after)
    )


def only_allowed_style_changed(before, after, property_name, value):
    expected = {**before, property_name: {"value": value, "priority": "important"}}
    return after == expected


def compare_protected_home(before, after):
    old = before["observations"]["protected_home_components"]
    new = after["observations"]["protected_home_components"]
    old_registered = before["observations"]["registered_home_components"]
    new_registered = after["observations"]["registered_home_components"]
    # All following sections may move only by the same amount as the service grid.
    # Individual spacing, dimensions, text, links and rendered content stay protected.
    flow_shift = new["services"]["geometry"]["y"] - old["services"]["geometry"]["y"]
    components = {}
    for name in HOME_COMPONENTS:
        a, b = old[name], new[name]
        registered_a, registered_b = old_registered[name], new_registered[name]
        pixels = compare_home(Path(registered_a["file"]), Path(registered_b["file"]))
        raw_pixels = compare_home(Path(a["file"]), Path(b["file"]))
        expected_shift = 0 if name in HOME_FIXED_POSITION else flow_shift
        geometry_equal = all(abs(a["geometry"][key] - b["geometry"][key]) < .02 for key in ("x", "width", "height"))
        geometry_equal = geometry_equal and a["geometry"]["in_scroller"] == b["geometry"]["in_scroller"]
        geometry_equal = geometry_equal and abs(b["geometry"]["y"] - a["geometry"]["y"] - expected_shift) < .02
        dom_equal = a["dom_sha256"] == b["dom_sha256"]
        styles_equal = a["computed_styles_sha256"] == b["computed_styles_sha256"]
        descendants_equal = same_descendants(a["descendant_geometry"], b["descendant_geometry"])
        density_equal = a["viewport"]["device_scale_factor"] == b["viewport"]["device_scale_factor"] == HOME_COMPARISON_DENSITY
        boundaries_equal = registered_a["geometry"] == registered_b["geometry"] and registered_a["viewport_geometry"] == registered_b["viewport_geometry"]
        fixed_raw_equal = name not in HOME_FIXED_POSITION or raw_pixels["exact_png_bytes_equal"]
        unchanged_by_registration = all(
            registered["dom_sha256"] == raw["dom_sha256"] and
            registered["computed_styles_sha256"] == raw["computed_styles_sha256"] and
            same_descendants(registered["descendant_geometry"], raw["descendant_geometry"])
            for registered, raw in ((registered_a, a), (registered_b, b))
        )
        passed = pixels["status"] == "IDENTICAL" and all((dom_equal, styles_equal, descendants_equal, geometry_equal,
                  density_equal, boundaries_equal, fixed_raw_equal, unchanged_by_registration))
        components[name] = {"status": "IDENTICAL" if passed else "FAIL",
                            "selector": HOME_COMPONENTS[name], "pixels": pixels, "raw_pixels": raw_pixels,
                            "dom_equal": dom_equal, "computed_styles_equal": styles_equal,
                            "descendant_layout_equal": descendants_equal, "registered_boundaries_equal": boundaries_equal,
                            "registration_preserved_dom_styles_and_internal_layout": unchanged_by_registration,
                            "fixed_components_raw_pixels_equal": fixed_raw_equal,
                            "capture_density_equal": density_equal,
                            "geometry_equal_after_allowed_flow_shift": geometry_equal,
                            "allowed_vertical_shift": expected_shift, "before_geometry": a["geometry"], "after_geometry": b["geometry"]}
    assets = {}
    for name in HOME_PROTECTED_ASSETS:
        a, b = before["source"]["source_sha256"][name], after["source"]["source_sha256"][name]
        assets[name] = {"status": "IDENTICAL" if a == b else "FAIL", "before_sha256": a, "after_sha256": b}
    registrations_valid = all(
        side["observations"]["home_capture_registration"][key] is True
        for side in (before, after)
        for key in ("only_allowed_node_changed", "only_allowed_style_property_changed", "registered_boundaries_match_baseline",
                    "protected_dom_styles_and_internal_layout_unchanged", "original_dom_restored")
    )
    return {"status": "PASS" if registrations_valid and all(row["status"] == "IDENTICAL" for row in [*components.values(), *assets.values()]) else "FAIL",
            "components": components, "assets": assets, "following_sections_vertical_shift": flow_shift,
            "registration_integrity_verified": registrations_valid,
            "component_device_scale_factor": HOME_COMPARISON_DENSITY,
            "interpretation": "Raw component DOM, all descendant/pseudo-element computed styles, internal layout, dimensions and relative vertical spacing must match; raw images remain available. For pixel comparison only, a temporary nonnegative margin on the smaller changed row aligns both versions at the later flow origin, and the replaced old bot panel's own overflowing shadow is removed. No protected element style is changed. All registered document and viewport boundaries must coincide exactly, protected DOM/styles/internal layout must stay unchanged, and registered PNG bytes must match without tolerance. Full-home owner-preview images retain the original layout at 1x density."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser-executable", type=Path, default=None)
    parser.add_argument("--archive", type=Path, default=None, help="Optional existing directory containing the prior 23 audit screenshots")
    parser.add_argument("--baseline-commit", default=BASELINE_COMMIT, help="Provenance label for an exported baseline; verify the archive commit externally")
    args = parser.parse_args()
    baseline, candidate, output = args.baseline.resolve(), args.candidate.resolve(), args.output.resolve()
    assert baseline != candidate, "Compare two distinct source directories"
    assert not output.is_relative_to(baseline) and not output.is_relative_to(candidate), "Keep evidence outside both repositories"
    executable = str(args.browser_executable) if args.browser_executable else shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chrome")
    assert executable and Path(executable).is_file(), "Use an existing approved browser; installation is outside this script"
    output.mkdir(parents=True, exist_ok=True)
    assert not (output / "DEMONSTRATION431.json").exists(), "Choose a new output directory to preserve previous evidence"
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    module = import_harness(candidate)
    Demo = classes(module)
    report = {"status": "RUNNING", "time": now_local(),
              "viewport": {"width": WIDTH, "height": HEIGHT}, "scope": "Real screenshots of local source rendered in one headless browser with intercepted HTTP. No live API, publication, physical phone, delivery or employee confirmation.",
              "method": "Actions count semantic clicks, one file-set selection and each field fill. Waiting, scrolling, focus/blur and screenshots are excluded. OS file-picker clicks, typing speed and time-to-complete are not measured. The ID comparison starts on the homepage and ends on the transfer-choice screen with the same correct 40x60/4/450 order; the old-format corrective action is counted.",
              "required_screens": SCREENS,
              "baseline_commit_label": args.baseline_commit,
              "legacy_audit": {"directory": str(args.archive), "files": [{"name": name, "exists": (args.archive / name).is_file(),
                              "sha256": sha(args.archive / name) if (args.archive / name).is_file() else None} for name in OLD_SCREENS]} if args.archive else None}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=executable, headless=True, args=["--disable-background-networking", "--host-resolver-rules=MAP screamble123h.github.io ~NOTFOUND, MAP fotomag-izhevsk.dynv6.net ~NOTFOUND"])
            try:
                demos = {}
                for label, root in (("before", baseline), ("after", candidate)):
                    folder = output / label
                    folder.mkdir(exist_ok=False)
                    demo = Demo(browser, root, folder, label)
                    demos[label] = demo
                    report[label] = demo.run()
                    (output / "DEMONSTRATION431.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                target_y = max(d.observations["protected_home_components"]["services"]["geometry"]["y"] for d in demos.values())
                for label, demo in demos.items():
                    with demo.session(device_scale_factor=HOME_COMPARISON_DENSITY) as (_, page):
                        page.goto(module.PUBLIC, wait_until="load")
                        page.evaluate("() => document.fonts.ready")
                        demo.capture_registered_home(page, target_y)
                    assert not demo.errors, demo.errors
                    assert not demo.blocked, demo.blocked
                    assert not any("/api/" in r["url"] for r in demo.requests)
                    report[label]["request_count"] = len(demo.requests)
                    assert report[label]["source"]["source_sha256"] == git_info(demo.root)["source_sha256"]
            finally:
                browser.close()
        report["homepage_pixel_comparison"] = compare_home(output / "before/00-home-protected.png", output / "after/00-home-protected.png")
        report["homepage_pixel_comparison"].update({
            "status": "IDENTICAL" if report["homepage_pixel_comparison"]["exact_png_bytes_equal"] else "INTENTIONAL_CHANGE",
            "intentional_change": {"owner_request_date": "2026-12-09", "scope": "Replace the two expanded channel panels with bots on the left and employee contact on the right; channels appear after choosing a button."},
            "interpretation": "These are the unmodified full-page before/after captures. Whole-home pixel identity is not required for this explicitly requested layout change; all protected components and assets must pass the separate strict comparison.",
        })
        report["homepage_protection"] = compare_protected_home(report["before"], report["after"])
        old_count = len(report["before"]["action_routes"]["id-40x60-to-send"])
        new_count = len(report["after"]["action_routes"]["id-40x60-to-send"])
        report["measured_actions"] = {"route": "id-40x60-to-send", "before": old_count, "after": new_count, "saved": old_count - new_count}
        report["other_measured_actions"] = [{"route": route,
            "before": len(report["before"]["action_routes"][route]),
            "after": len(report["after"]["action_routes"][route]),
            "saved": len(report["before"]["action_routes"][route]) - len(report["after"]["action_routes"][route])}
            for route in ("photos-entry-to-send", "documents-entry-to-send")]
        report["status"] = "PASS" if report["homepage_protection"]["status"] == "PASS" and report["after"]["observations"]["requested_home_change"]["status"] == "PASS" else "FAIL"
        if report["status"] == "FAIL":
            report["failure"] = "A protected homepage component or asset changed beyond the owner-requested channel block. Inspect homepage_protection and the retained before/after component captures."
    except Exception as error:
        report["status"] = "FAIL"
        report["failure"] = str(error)
        raise
    finally:
        (output / "DEMONSTRATION431.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(output / "DEMONSTRATION431.json"),
                      "homepage": report["homepage_pixel_comparison"], "actions": report["measured_actions"]}, ensure_ascii=True), flush=True)
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
