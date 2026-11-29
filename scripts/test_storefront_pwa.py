"""Exercise real browser service-worker lifecycle on a disposable loopback storefront."""
from contextlib import ExitStack
from shutil import which

from playwright.sync_api import expect, sync_playwright

from test_personal_contacts import local_site
from test_responsive import assert_no_horizontal_overflow, check_dialog_close_preserves_new_focus, check_home_layout


def main():
    with sync_playwright() as playwright, ExitStack() as network:
        url = network.enter_context(local_site())
        browser = playwright.chromium.launch(executable_path=which("google-chrome") or which("chromium"))
        context = browser.new_context(viewport={"width": 320, "height": 800})
        page = context.new_page()
        page.goto(url)
        check_home_layout(page)
        check_dialog_close_preserves_new_focus(page)
        assert_no_horizontal_overflow(page)
        assert page.evaluate("navigator.serviceWorker.getRegistrations().then(items => items.length)") == 0
        page.get_by_role("heading", name="Отзывы о FotoMag").scroll_into_view_if_needed()
        for platform, suffix in (("Яндекс Карты", "/reviews/?lang=ru"), ("2ГИС", "/tab/reviews")):
            for action in ("Читать отзывы о FotoMag", "Оставить отзыв о FotoMag"):
                link = page.get_by_role("link", name=f"{action} — {platform}", exact=True)
                assert link.get_attribute("href").endswith(suffix)
        page.evaluate("""async () => {
          const registration = await navigator.serviceWorker.register('./sw.js');
          const worker = registration.installing || registration.waiting || registration.active;
          if (worker.state === 'activated') return;
          await new Promise((resolve, reject) => {
            const timeout = setTimeout(() => reject(Error('Offline shell activation timed out')), 20000);
            worker.addEventListener('statechange', () => {
              if (worker.state === 'activated') { clearTimeout(timeout); resolve(); }
              if (worker.state === 'redundant') { clearTimeout(timeout); reject(Error('Offline shell not installed')); }
            });
          });
        }""")
        page.reload()
        assert page.evaluate("Boolean(navigator.serviceWorker.controller)")
        stored = page.evaluate("""async () => {
          const [name] = await caches.keys();
          return (await (await caches.open(name)).keys()).map(r => new URL(r.url).pathname);
        }""")
        assert all(path.startswith('/assets/') or path in ('/index.html', '/privacy.html', '/mugs.html',
                   '/souvenirs.html', '/site.webmanifest', '/.offline-shell-ready') for path in stored), stored
        for file in ('/assets/direct-upload.js', '/assets/upload-preview.js', '/assets/upload-preview.css',
                     '/assets/mug-catalog.json', '/assets/print-options.js', '/assets/souvenirs.js',
                     '/assets/order-session.js'):
            assert file in stored, (file, stored)
        page.goto(url + "souvenirs.html")
        page.locator("#gift-group-1 summary").click()
        page.locator('input[value="Футболки с фото"]').check()
        page.locator("#gift-note").fill("Проверка офлайн")
        # Stop the actual HTTP server too. Headless browsers may report an active
        # device network under emulation, and a service worker has its own fetch context.
        network.close()
        context.set_offline(True)
        page.reload()
        expect(page.locator('input[value="Футболки с фото"]')).to_be_checked()
        expect(page.locator("#gift-note")).to_have_value("Проверка офлайн")
        page.goto(url)
        expect(page.locator("#offline-note")).to_be_visible()
        expect(page.locator("#resume-gifts")).to_be_visible()
        page.locator("#direct-upload-primary").click()
        expect(page.locator("#upload-availability")).not_to_be_empty()
        expect(page.locator("#upload-submit")).to_be_disabled()
        expect(page.locator("#upload-status")).not_to_contain_text("Файлы получены магазином")
        context.close()
        browser.close()
    print("PASS Chromium 320 px, review links, clean public offline cache, real offline reload and retained gift draft")


if __name__ == "__main__":
    main()
