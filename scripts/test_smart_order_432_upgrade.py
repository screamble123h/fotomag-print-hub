"""Upgrade a real UI-created 4.3 draft to 4.3.2 in the same isolated tab.

All HTTP is intercepted at the official origin and fulfilled from archived or
candidate source. No fabricated draft is seeded, API called, file delivered or
external message sent. Service-worker lifecycle has its own separate test.
"""
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from test_smart_order_431 import ROOT, SMART
from test_smart_order_432 import Audit, FILE_BYTES, existing_browser, payload
from test_smart_order_432_sw import old_source

NAMES = tuple("FM_TEST_NE_PRINT_UPGRADE_43_" + x + ".png" for x in "ABC")
COUNTS = [1, 3, 5]
NOTE = "FM_TEST_PRIVATE_NOTE_43_DO_NOT_PRINT"


def stored(page):
    # Read exactly what the old UI actually saved. Never seed or rewrite it.
    raw = page.evaluate("() => sessionStorage.getItem(FMPro.key)")
    assert raw, "The UI did not save a draft"
    assert NOTE not in raw and all(name not in raw for name in NAMES), "Names or free-form notes persisted"
    return raw, json.loads(raw)


def safe_cfg(cfg):
    return {key: value for key, value in cfg.items() if key != "notes"}


def record(report, name, **data):
    report["checks"].append({"id": name, "status": "PASS", **data})
    print("PASS " + name, flush=True)


def run(audit, candidate, report):
    with audit.session() as (context, page):
        audit.current_check = "upgrade-old-ui-draft"
        page.goto(SMART, wait_until="domcontentloaded")
        expect(page.locator('[data-service="photos"]')).to_be_visible()
        page.locator('[data-service="photos"]').click()
        page.locator("#pro-files").set_input_files([payload(name, body) for name, body in zip(NAMES, FILE_BYTES)])
        expect(page.locator(".filecard")).to_have_count(3)
        expect(page.locator('[data-action="params"]')).to_be_enabled()
        audit.click(page, "params")
        page.locator('[data-set="paper"][data-value="Матовая"]').click()
        page.locator('[data-set="framing"][data-value="По формату с обрезкой"]').click()
        page.locator('[data-config="copies"]').fill("2")
        page.locator('[data-config="copies"]').press("Tab")
        page.locator('[data-config="individual"]').check()
        for index, count in enumerate(COUNTS):
            field = page.locator(f'[data-file-copies="{index}"]')
            field.fill(str(count))
            field.press("Tab")
        page.locator('[data-config="notes"]').fill(NOTE)
        page.locator('[data-config="notes"]').press("Tab")
        audit.click(page, "saveRow")
        expect(page.locator(".cartline")).to_have_count(1)
        old_raw, old_draft = stored(page)
        old_row = old_draft["rows"][0]
        assert len(old_draft["rows"]) == 1 and old_row["service"] == "photos"
        assert old_row["fileCount"] == 3 and old_row["fileCopies"] == COUNTS and old_row["hadNotes"] is True
        assert old_row["cfg"]["copies"] == 2 and old_row["cfg"]["individual"] is True
        assert old_row["cfg"]["paper"] == "Матовая" and old_row["cfg"]["framing"] == "По формату с обрезкой"
        audit.click(page, "review")
        old_text = page.locator("#pro-order-text").input_value()
        assert NOTE in old_text and "315 ₽" in old_text
        for name, count in zip(NAMES, COUNTS):
            assert name + " — " + str(count) + " экз." in old_text
        audit.shot(page, "432-upgrade-old-43-live-draft")
        record(report, "real-43-ui-created-draft", draft=old_draft, live_file_count=3,
               free_note_present_only_in_live_order=True, no_private_fields_in_storage=True)

        audit.current_check = "upgrade-open-old-tab"
        old_document = page.evaluate("() => performance.timeOrigin")
        old_script = page.locator('script[src*="ui.js"]').get_attribute("src")
        old_markup = page.locator("#pro-main").inner_html()
        audit.root = candidate  # Only subsequent intercepted requests change source.
        assert page.evaluate("() => performance.timeOrigin") == old_document
        assert page.locator('script[src*="ui.js"]').get_attribute("src") == old_script
        assert page.locator("#pro-main").inner_html() == old_markup
        assert page.locator("#pro-order-text").input_value() == old_text
        assert stored(page)[0] == old_raw
        record(report, "open-old-tab-survives-source-switch", same_document=True, same_order_text=True, same_draft=True)

        # An independent tab has no opener and must not inherit sessionStorage.
        fresh = context.new_page()
        assert fresh.opener() is None
        fresh.goto(SMART, wait_until="domcontentloaded")
        fresh.wait_for_function("() => Boolean(window.FMProState)")
        fresh_state = audit.state(fresh)
        assert fresh_state["step"] == 0 and fresh_state["cart"] == [] and fresh_state["actualFiles"] == 0
        _, fresh_draft = stored(fresh)
        assert fresh_draft["rows"] == [] and not fresh_draft.get("active")
        assert stored(page)[0] == old_raw and page.locator("#pro-order-text").input_value() == old_text
        fresh.close()
        record(report, "new-independent-tab-is-empty", original_draft_unchanged=True)

        audit.current_check = "upgrade-reloaded-432-draft"
        page.reload(wait_until="domcontentloaded")
        page.wait_for_function("() => Boolean(window.FMProState)")
        assert page.locator('script[src*="ui.js"]').get_attribute("src") != old_script, "Candidate UI did not load"
        state = audit.state(page)
        assert state["step"] == 3 and not state["draftBroken"] and len(state["cart"]) == 1
        row = state["cart"][0]
        assert row["id"] == old_row["id"] and row["service"] == old_row["service"]
        assert row["fileCount"] == 3 and row["actualFiles"] == 0 and row["fileCopies"] == COUNTS
        assert safe_cfg(row["cfg"]) == safe_cfg(old_row["cfg"]) and state["total"]["known"] == 315
        _, restored = stored(page)
        assert restored["rows"] == old_draft["rows"]
        expect(page.locator(".cartline")).to_contain_text("выбрать заново")
        expect(page.locator(".cartline")).to_contain_text("восстановить пожелания")
        audit.shot(page, "432-upgrade-restored-metadata-no-bytes")
        record(report, "same-tab-432-restores-43-metadata", actual_files=0, file_count=3,
               copies=COUNTS, config_preserved=True, free_notes_not_restored=True)

        audit.current_check = "upgrade-requires-files-and-count-confirmation"
        audit.click(page, "edit")
        expect(page.locator(".filecard")).to_have_count(0)
        audit.click(page, "params")
        expect(page.locator('[data-config="notes"]')).to_have_value("")
        audit.save_must_be_blocked(page)
        assert audit.state(page)["cart"][0]["actualFiles"] == 0
        audit.click(page, "editFiles")
        audit.add_many(page, NAMES[::-1], FILE_BYTES[:3][::-1])
        audit.click(page, "params")
        expect(page.locator('[data-action="confirmCopies"]')).to_be_visible()
        assert [page.locator(f'[data-file-copies="{i}"]').input_value() for i in range(3)] == list(map(str, COUNTS))
        audit.save_must_be_blocked(page)
        assert audit.state(page)["cart"][0]["actualFiles"] == 0
        audit.shot(page, "432-upgrade-reselected-files-need-confirmation")
        audit.click(page, "confirmCopies")
        audit.click(page, "saveRow")
        row = audit.state(page)["cart"][0]
        assert row["actualFiles"] == 3 and row["fileCopies"] == COUNTS and safe_cfg(row["cfg"]) == safe_cfg(old_row["cfg"])
        stored(page)
        audit.click(page, "review")
        text = page.locator("#pro-order-text").input_value()
        assert NOTE not in text and "Пожелания надо восстановить" in text
        for name, count in zip(NAMES[::-1], COUNTS):
            assert name + " — " + str(count) + " экз." in text
        record(report, "files-and-mapping-must-be-confirmed", save_blocked_without_bytes=True,
               save_blocked_without_mapping_confirmation=True, confirmed_file_count=3, copies=COUNTS)
        assert not audit.errors and not audit.blocked, (audit.errors, audit.blocked)
        assert all(r["method"] in ("GET", "HEAD") for r in audit.requests)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--old-ref", required=True, help="Local Git commit of the original 4.3 public release")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser-executable", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.output.resolve() if args.output else Path(tempfile.mkdtemp(prefix="fotomag432-upgrade-"))
    if output.is_relative_to(root):
        raise SystemExit("Keep upgrade evidence outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    report = {"status": "INCOMPLETE", "checks": [], "scope": "UI-created 4.3 draft, source switch and reload in one isolated official-origin browser context; independent empty tab. All HTTP intercepted. No API, delivery, messages or complete offline claim."}
    started, audit = time.monotonic(), None
    try:
        with old_source(root, None, args.old_ref) as (old, commit), sync_playwright() as pw:
            report["old_commit"] = commit
            report["candidate_commit"] = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
            paths = ("assets/smart-order/index.html", "assets/smart-order/model.js", "assets/smart-order/ui.js", "assets/smart-order/smart.css")
            report["source_sha256"] = {label: {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in paths}
                                       for label, folder in (("old", old), ("candidate", root))}
            report["test_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            browser = pw.chromium.launch(executable_path=existing_browser(pw, args.browser_executable), headless=True,
                args=["--disable-background-networking",
                      "--host-resolver-rules=MAP screamble123h.github.io ~NOTFOUND, MAP fotomag-izhevsk.dynv6.net ~NOTFOUND"])
            try:
                audit = Audit(browser, old, output)
                run(audit, root, report)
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
            report.update({"request_count": len(audit.requests), "blocked_requests": audit.blocked,
                           "javascript_errors": audit.errors, "screenshots": audit.screenshots,
                           "screenshot_checks": audit.screenshot_checks, "measurements": audit.measurements})
        path = output / "SMART432_UPGRADE.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"status": report["status"], "checks": len(report["checks"]), "report": str(path)}))


if __name__ == "__main__":
    main()
