"""Chromium regression for delayed upload code and the actual form/manifest.
Every request is served in-process. No production endpoint or customer data.
"""
import argparse
import base64
from mimetypes import guess_type
from pathlib import Path
from shutil import which
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://fotomag-fixture.test"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aY2kAAAAASUVORK5CYII=")


def check(browser, root=ROOT):
    context = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
    page = context.new_page()
    delayed, creates, puts, submits = [], [], [], []
    calls = 0

    def serve(route):
        nonlocal calls
        url = urlsplit(route.request.url)
        assert url.netloc == "fotomag-fixture.test", url.netloc
        path = url.path
        if path == "/assets/direct-upload.js":
            calls += 1
            if calls == 1:
                route.abort()
            elif calls == 2:
                delayed.append(route)
            else:
                route.fulfill(content_type="application/javascript", body=(root / "assets/direct-upload.js").read_bytes())
            return
        if path == "/api/health":
            route.fulfill(json={"accepting_uploads": True, "supports_print_options": True})
        elif path == "/api/orders":
            creates.append(route.request.post_data_json)
            n = len(creates)
            route.fulfill(json={"order_id": f"order-{n}", "receipt": f"FM-TEST-{n}", "upload_token": "fixture-write",
                                 "files": [{"file_id": f"slot-{i}"} for i in range(len(creates[-1]["files"]))]})
        elif "/files/slot-" in path:
            puts.append((path, route.request.post_data_buffer))
            route.fulfill(status=200, json={})
        elif path.endswith("/submit"):
            submits.append(path)
            route.fulfill(json={"received": True, "receipt": f"FM-TEST-{len(creates)}"})
        elif path.endswith("/status"):
            route.fulfill(json={"status": "pending", "receipt": f"FM-TEST-{len(creates)}", "downloaded_to_pc": False})
        elif path == "/":
            html = (root / "index.html").read_text(encoding="utf-8")
            html = html.replace('content="" name="fotomag-upload-api"', f'content="{ORIGIN}" name="fotomag-upload-api"')
            html = html.replace("connect-src 'none'", "connect-src 'self'")
            route.fulfill(content_type="text/html", body=html)
        else:
            asset = (root / path.lstrip("/")).resolve()
            assert asset.is_relative_to(root.resolve())
            if asset.is_file():
                route.fulfill(body=asset.read_bytes(), content_type=guess_type(asset.name)[0] or "application/octet-stream")
            else:
                route.fulfill(status=404, body="")

    page.route("**/*", serve)
    page.goto(ORIGIN + "/?kind=id450&format=4x6#send-files", wait_until="domcontentloaded")
    files = {"name": "нейтральный.png", "mimeType": "image/png", "buffer": PNG}
    expect(page.locator("#upload-recheck")).to_have_text("Загрузить форму ещё раз")
    with page.expect_request(lambda request: urlsplit(request.url).path == "/assets/direct-upload.js"):
        page.locator("#upload-recheck").click()
    page.locator("#upload-files").set_input_files(files)
    assert len(delayed) == 1 and calls == 2
    delayed.pop().fulfill(content_type="application/javascript", body=(root / "assets/direct-upload.js").read_bytes())
    expect(page.locator(".upload-file-name")).to_have_text(files["name"])
    expect(page.locator(".upload-file-size")).to_have_text(f"{len(PNG)} Б")
    expect(page.locator("#upload-kind")).to_have_value("id450")
    expect(page.locator("#upload-comment")).to_have_value("")
    page.locator("#upload-comment").fill("Два экземпляра")
    for kind in ["documents", "id450", "documents"]:
        page.locator(f'[data-upload-choice="{kind}"]').click()
        expect(page.locator("#upload-comment")).to_have_value("Два экземпляра")
    page.locator("#upload-consent").check()
    page.locator("#upload-submit").click()
    expect(page.locator("#upload-status")).to_contain_text("принята сервером")
    assert len(creates) == len(puts) == len(submits) == 1
    assert creates[0]["kind"] == "documents" and creates[0]["comment"] == "Два экземпляра"
    assert creates[0]["files"] == [{"name": files["name"], "size": len(PNG)}]
    assert puts[0] == ("/api/orders/order-1/files/slot-0", PNG)
    page.locator("#upload-new").click()
    page.locator('[data-upload-choice="id450"]').click()
    page.locator("#upload-format").select_option("4x6")
    page.locator("#upload-files").set_input_files(files)
    page.locator("#upload-comment").fill("Без полей")
    page.locator("#upload-consent").check()
    page.locator("#upload-submit").click()
    expect(page.locator("#upload-status")).to_contain_text("FM-TEST-2")
    assert len(creates) == len(puts) == len(submits) == 2
    assert creates[1]["kind"] == "id450" and creates[1]["comment"] == "Фото на документы 4×6 см, 4 шт. — 450 ₽\nБез полей"
    if page.locator("#photo-options").count():
        page.locator("#upload-new").click()
        page.locator('[data-upload-choice="documents"]').click()
        page.locator("#print-documents-color").select_option("mono")
        page.locator("#print-documents-copies").fill("2")
        page.locator("#upload-comment").fill("Двумя стопками")
        page.locator("#upload-name").fill("Приватное имя")
        page.locator("#upload-files").set_input_files(files)
        page.reload(wait_until="domcontentloaded")
        expect(page.locator("#upload-status")).to_contain_text("Выберите файлы заново")
        expect(page.locator("#upload-comment")).to_have_value("Двумя стопками")
        expect(page.locator("#upload-name")).to_have_value("")
        expect(page.locator("#print-documents-color")).to_have_value("mono")
        expect(page.locator("#print-documents-copies")).to_have_value("2")
        expect(page.locator("#upload-consent")).not_to_be_checked()
        expect(page.locator("#upload-file-list li")).to_have_count(0)
        page.locator("#upload-files").set_input_files(files)
        other = {**files, "name": "лишний.png"}
        page.locator("#upload-files").set_input_files([other, files])
        expect(page.locator("#upload-file-list li")).to_have_count(3)
        # A pending change event fires on blur between pointerdown and click.
        page.locator("#print-documents-copies").fill("3")
        expect(page.locator("#print-documents-copies")).to_be_focused()
        page.get_by_role("button", name="Удалить лишний.png").click()
        expect(page.locator("#upload-file-list li")).to_have_count(2)
        page.locator("#upload-consent").check()
        page.locator("#upload-submit").click()
        expect(page.locator("#upload-status")).to_contain_text("FM-TEST-3")
        assert creates[2]["print_options"] == {"color": "mono", "copies": 3}
        assert creates[2]["comment"].endswith("\nДвумя стопками")
        assert [item["name"] for item in creates[2]["files"]] == [files["name"], files["name"]]
        assert [body for _, body in puts[-2:]] == [PNG, PNG]
        assert puts[-2][0] != puts[-1][0]
        page.reload(wait_until="domcontentloaded")
        expect(page.locator("#upload-status")).to_contain_text("FM-TEST-3")
        expect(page.locator("#upload-submit")).to_be_disabled()
        assert len(creates) == len(submits) == 3
        page.locator("#upload-new").click()
        assert page.evaluate("window.FotoMagOrderSession.read()") is None
    context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=which("google-chrome") or which("chromium"))
        check(browser, args.root)
        browser.close()
    print("PASS Chromium T15/T16/T17: retry without F5, early file bytes uploaded intact, service/format/wish preserved")
