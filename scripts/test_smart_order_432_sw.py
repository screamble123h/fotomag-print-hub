"""Check old/new storefront SW profiles on one disposable loopback origin.

Run with an existing browser and either --old-root PATH or --old-ref COMMIT.
An old Git snapshot is extracted into a temporary directory; the worktree and
branches are untouched. Browser profiles and evidence stay outside Git.

This is a public-shell lifecycle/cache test. It does not promise offline Smart
Order, test a production origin, contact a receiver, or send/upload any file.
"""
import argparse
import hashlib
import io
import json
import mimetypes
import re
import subprocess
import tarfile
import tempfile
import time
from contextlib import contextmanager
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

from test_smart_order_431 import ROOT, neutral_png
from test_smart_order_432 import existing_browser


PROBE = "__fm432_sw_probe.html"
PROBE_HTML = b"<!doctype html><html><head><meta charset='utf-8'><title>Neutral SW test</title></head><body>FM TEST DO NOT PRINT</body></html>"
PHOTO = neutral_png(8, 8)


def revision(root):
    match = re.search(r"const SHELL_REVISION\s*=\s*['\"]([a-f0-9]+)['\"]", (root / "sw.js").read_text(encoding="utf-8"))
    assert match, "Cannot identify source shell revision"
    return match.group(1)


def source_hash(root, name):
    return hashlib.sha256((root / name).read_bytes()).hexdigest()


@contextmanager
def old_source(root, old_root, old_ref):
    if old_root:
        yield old_root.resolve(), None
        return
    commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "--verify", old_ref + "^{commit}"], text=True).strip()
    archive = subprocess.check_output(["git", "-C", str(root), "archive", "--format=tar", commit])
    with tempfile.TemporaryDirectory(prefix="fm432-old-static-") as folder:
        target = Path(folder).resolve()
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
            inventory = bundle.extractfile("scripts/public_release_files.txt").read().decode("utf-8").splitlines()
            for name in inventory:
                member = bundle.getmember(name)
                file = (target / name).resolve()
                assert file.is_relative_to(target) and member.isfile(), "Unexpected archive path/type"
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(bundle.extractfile(member).read())
        yield target, commit


@contextmanager
def loopback_site(initial_root):
    """One server whose static source switches; no production proxy exists."""
    state = {"root": initial_root, "requests": [], "writes": [], "overrides": {}}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.answer(False)

        def do_HEAD(self):
            self.answer(True)

        def do_POST(self):
            state["writes"].append(self.path)
            self.send_error(405, "This test server cannot accept orders or uploads")

        do_PUT = do_POST
        do_PATCH = do_POST
        do_DELETE = do_POST

        def answer(self, head):
            path = unquote(urlsplit(self.path).path).lstrip("/") or "index.html"
            state["requests"].append({"method": self.command, "path": self.path})
            status, mime = 200, "text/html"
            if path == PROBE:
                body = PROBE_HTML
            elif path == "api/FM_TEST_432_PRIVATE" or path == "orders/FM_TEST_432_PRIVATE.json":
                body, mime = b'{"neutral_test_fixture":true}', "application/json"
            elif path == "uploads/FM_TEST_NE_PRINT_432.png":
                body, mime = PHOTO, "image/png"
            elif path == "favicon.ico":
                body, status, mime = b"", 204, "image/x-icon"
            else:
                root = state["root"]
                file = (root / path).resolve()
                if not file.is_relative_to(root) or not file.is_file():
                    body, status = b"Missing local test resource", 404
                else:
                    body = file.read_bytes()
                    mime = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".json": "application/json"}.get(
                        file.suffix, mimetypes.guess_type(file.name)[0] or "application/octet-stream")
            if path in state["overrides"]:
                body=state["overrides"][path]
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not head:
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/", state
        finally:
            server.shutdown()
            thread.join(timeout=5)


@contextmanager
def profile(pw, executable, directory, origin, report):
    context = pw.chromium.launch_persistent_context(str(directory), executable_path=executable, headless=True,
        viewport={"width": 390, "height": 844}, args=["--disable-background-networking"])
    context.set_default_timeout(15000)
    context.set_default_navigation_timeout(15000)

    def restrict(route):
        request = route.request
        if request.url.startswith(origin) and request.method in ("GET", "HEAD"):
            route.continue_()
        else:
            report["blocked_requests"].append({"method": request.method, "url": request.url})
            route.abort()

    context.route("**/*", restrict)
    context.on("page", lambda page: page.on("pageerror", lambda error: report["javascript_errors"].append(str(error))))
    page = context.pages[0] if context.pages else context.new_page()
    # The initial persistent-context page predates the context 'page' listener.
    page.on("pageerror", lambda error: report["javascript_errors"].append(str(error)))
    try:
        yield context, page
    finally:
        context.close()


def install(page, origin):
    page.goto(origin + PROBE, wait_until="domcontentloaded")
    page.evaluate("""async () => {
      const r=await navigator.serviceWorker.register('./sw.js',{updateViaCache:'none'});
      await navigator.serviceWorker.ready;
      if(r.active?.state==='activated')return;
      await new Promise((resolve,reject)=>{
        const w=r.installing||r.waiting||r.active;
        const timeout=setTimeout(()=>reject(Error('SW activation timeout')),12000);
        w.addEventListener('statechange',()=>{
          if(w.state==='activated'){clearTimeout(timeout);resolve()}
          if(w.state==='redundant'){clearTimeout(timeout);reject(Error('SW installation failed'))}
        });
      });
    }""")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("() => Boolean(navigator.serviceWorker.controller)")


def cache_snapshot(page):
    return page.evaluate("""async () => {
      const result=[];
      for(const name of await caches.keys()){
        const cache=await caches.open(name), files=[];
        for(const request of await cache.keys()){
          const response=await cache.match(request), bytes=await response.arrayBuffer();
          const hash=await crypto.subtle.digest('SHA-256',bytes);
          files.push({url:request.url,bytes:bytes.byteLength,sha256:[...new Uint8Array(hash)].map(x=>x.toString(16).padStart(2,'0')).join('')});
        }
        result.push({name,files});
      }
      return result;
    }""")


def verify_cache(page, root, origin, expected_revision, waiting_revision=None):
    snapshots = cache_snapshot(page)
    expected_name = "fotomag-public:/:" + expected_revision
    own = [row for row in snapshots if row["name"].startswith("fotomag-public:/:")]
    allowed = {expected_name}
    if waiting_revision:
        allowed.add("fotomag-public:/:" + waiting_revision)
    assert {row["name"] for row in own} == allowed, ("Unexpected or stale public caches", [r["name"] for r in own])
    files = next(row["files"] for row in own if row["name"] == expected_name)
    cached_urls = {row["url"] for row in files}
    assert any(urlsplit(row["url"]).path == "/index.html" for row in files)
    assert any(urlsplit(row["url"]).path == "/.offline-shell-ready" for row in files)
    for document in ("index.html", "mugs.html", "souvenirs.html", "privacy.html"):
        html = (root / document).read_text(encoding="utf-8")
        for link in re.findall(r'(?:src|href)=["\'](assets/[^"\']+\.(?:js|css)(?:\?v=[a-z0-9]+)?)["\']', html):
            assert origin + link in cached_urls, ("Public page dependency missing from cache", document, link)
    for row in files:
        assert row["url"].startswith(origin), "Foreign origin in public cache"
        url = urlsplit(row["url"])
        name = unquote(url.path).lstrip("/")
        assert not url.fragment
        assert not url.query or re.fullmatch(r"v=[a-z0-9]+", url.query), ("Non-version query cached", row["url"])
        assert not name.startswith(("api/", "orders/", "uploads/", "assets/smart-order/")), ("Private or unsupported offline path cached", name)
        if name == ".offline-shell-ready":
            expected = hashlib.sha256(expected_revision.encode()).hexdigest()
        else:
            file = (root / name).resolve()
            assert file.is_relative_to(root) and file.is_file(), ("Unexpected cache key", name)
            expected = source_hash(root, name)
        assert row["sha256"] == expected, ("Cached resource differs from active release", name, row["sha256"], expected)
    return {"cache_name": expected_name, "cached_files": len(files),
            "files": [{"path": urlsplit(row["url"]).path, "query": urlsplit(row["url"]).query,
                       "sha256": row["sha256"], "bytes": row["bytes"]} for row in files]}


def document_refs(page):
    return page.evaluate("""() => [...document.querySelectorAll('script[src],link[rel~="stylesheet"][href]')]
      .map(e=>e.getAttribute(e.tagName==='SCRIPT'?'src':'href')).sort()""")


def verify_navigation(page, root, origin):
    # fetch('index.html') is not a navigation: the production SW deliberately
    # leaves that request to the network. Inspect a real browser navigation.
    response = page.goto(origin + "index.html", wait_until="domcontentloaded")
    assert response is not None and response.status == 200
    assert response.from_service_worker, "Controlled storefront navigation bypassed its service worker"
    digest = hashlib.sha256(response.body()).hexdigest()
    assert digest == source_hash(root, "index.html"), "Navigation HTML differs from the expected release"

    class Refs(HTMLParser):
        def __init__(self):
            super().__init__()
            self.urls = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "script" and attrs.get("src"):
                self.urls.append(attrs["src"])
            if tag == "link" and "stylesheet" in attrs.get("rel", "").split() and attrs.get("href"):
                self.urls.append(attrs["href"])

    expected = Refs()
    expected.feed((root / "index.html").read_text(encoding="utf-8"))
    actual = document_refs(page)
    assert actual == sorted(expected.urls), ("Document script/CSS versions differ from its release", actual, expected.urls)
    return {"html_sha256": digest, "from_service_worker": True, "script_css_refs": actual}


def private_cache_exclusion(page, origin):
    # The real public document correctly forbids API fetches through its CSP.
    # Run these neutral exclusion probes from our controlled, same-scope page;
    # do not relax production CSP or skip the actual private-resource fetches.
    page.goto(origin + PROBE, wait_until="domcontentloaded")
    page.wait_for_function("() => Boolean(navigator.serviceWorker.controller)")
    before = cache_snapshot(page)
    results = page.evaluate("""async () => {
      const paths=['api/FM_TEST_432_PRIVATE?token=FM_TEST_NOT_A_SECRET','orders/FM_TEST_432_PRIVATE.json',
        'uploads/FM_TEST_NE_PRINT_432.png'];
      const results=[];
      for(const path of paths){const r=await fetch('./'+path);results.push({path,status:r.status,bytes:(await r.arrayBuffer()).byteLength})}
      const blob=URL.createObjectURL(new Blob(['NEUTRAL LOCAL PHOTO BYTES'],{type:'image/png'}));
      try{const r=await fetch(blob);results.push({path:'blob:neutral-local-fixture',status:r.status,bytes:(await r.arrayBuffer()).byteLength})}
      finally{URL.revokeObjectURL(blob)}
      return results;
    }""")
    assert all(row["status"] == 200 and row["bytes"] > 0 for row in results), results
    after = cache_snapshot(page)
    assert before == after, "API, private order, photo or Blob request changed public caches"
    # Public navigation with a synthetic private query may use the canonical
    # cached document, but must not create a key containing that query.
    page.goto(origin + "index.html?fm_test_private=FM_TEST_NOT_PERSONAL", wait_until="domcontentloaded")
    assert cache_snapshot(page) == before, "Private query leaked into a cache key"
    return results


def run(pw, args, old_root, old_commit, output, report):
    root = args.root.resolve()
    old_rev, candidate_rev = revision(old_root), revision(root)
    assert old_rev != candidate_rev, "Old and candidate shell revisions are identical; regenerate release/cache stamps first"
    report.update({"old_commit": old_commit, "old_shell_revision": old_rev, "candidate_shell_revision": candidate_rev,
                   "source_sha256": {"candidate_sw": source_hash(root, "sw.js"), "old_sw": source_hash(old_root, "sw.js"),
                                     "candidate_index": source_hash(root, "index.html"), "old_index": source_hash(old_root, "index.html")}})
    executable = existing_browser(pw, args.browser_executable)
    with tempfile.TemporaryDirectory(prefix="fm432-sw-profiles-") as profiles, loopback_site(root) as (origin, server):
        profiles = Path(profiles)
        with profile(pw, executable, profiles / "clean", origin, report) as (_, page):
            page.goto(origin + PROBE, wait_until="domcontentloaded")
            assert page.evaluate("navigator.serviceWorker.getRegistrations().then(r=>r.length)") == 0
            assert page.evaluate("caches.keys()") == []
            install(page, origin)
            clean = verify_cache(page, root, origin, candidate_rev)
            navigation = verify_navigation(page, root, origin)
            # A current worker must revalidate HTML even before a new worker
            # is installed. Exercise a complete newer CSS version and an
            # incomplete deployment; neither may modify cached private data.
            html=(root/"index.html").read_bytes()
            css_path="assets/home-v5.css"
            old_css=(root/css_path).read_bytes()
            new_css=old_css+b"\n/* FM_TEST_FRESH */"
            old_hash=hashlib.sha256(old_css).hexdigest()[:16].encode()
            new_hash=hashlib.sha256(new_css).hexdigest()[:16].encode()
            marker=css_path.encode()+b"?v="
            assert marker+old_hash in html
            new_html=html.replace(marker+old_hash,marker+new_hash)+b"\n<!-- FM_TEST_FRESH -->"
            try:
                server["overrides"]={"index.html":new_html,css_path:new_css}
                response=page.goto(origin+"index.html",wait_until="domcontentloaded")
                assert response.from_service_worker and response.body()==new_html,"Fresh complete release was hidden by cache"
                server["overrides"]["index.html"]=new_html.replace(marker+new_hash,marker+b"0000000000000000")
                response=page.goto(origin+"index.html",wait_until="domcontentloaded")
                assert response.body()==html,"Incomplete release was not rejected"
            finally:
                server["overrides"]={}
            report["checks"].append({"id":"fresh-navigation-before-worker-update","status":"PASS","invalid_version_fallback":"PASS"})
            exclusions = private_cache_exclusion(page, origin)
            report["checks"].append({"id": "clean-candidate-profile", "status": "PASS", **clean,
                                     "navigation": navigation, "private_fetch_probes": exclusions})
            page.screenshot(path=str(output / "432-clean-sw-profile.jpg"), type="jpeg", quality=80)
            report["screenshots"].append("432-clean-sw-profile.jpg")
        print("PASS clean-candidate-profile", flush=True)

        server["root"] = old_root
        with profile(pw, executable, profiles / "upgrade", origin, report) as (_, page):
            install(page, origin)
            seeded = verify_cache(page, old_root, origin, old_rev)
            navigation = verify_navigation(page, old_root, origin)
            report["checks"].append({"id": "seed-old-profile", "status": "PASS", **seeded, "navigation": navigation})
        print("PASS seed-old-profile", flush=True)

        # Reopen the old profile and keep a real old storefront page open while
        # switching the server. The worker itself may activate after its verified install.
        with profile(pw, executable, profiles / "upgrade", origin, report) as (context, page):
            page.goto(origin + PROBE, wait_until="domcontentloaded")
            page.wait_for_function("() => Boolean(navigator.serviceWorker.controller)")
            old_navigation = verify_navigation(page, old_root, origin)
            page.wait_for_load_state("load")
            page.evaluate("() => document.fonts.ready")
            old_document = page.evaluate("""() => {
              window.__fm432OldController=navigator.serviceWorker.controller;
              window.__fm432ControllerChanges=0;
              navigator.serviceWorker.addEventListener('controllerchange',()=>window.__fm432ControllerChanges++);
              return performance.timeOrigin;
            }""")
            server["root"] = root
            page.evaluate("navigator.serviceWorker.getRegistration().then(r=>r.update())")
            # The new worker must activate with the original document still
            # open. Do not clear browser data or force that document to reload.
            activated=page.evaluate("""async rev => {
              const deadline=Date.now()+15000;
              let state;
              do {
                const r=await navigator.serviceWorker.getRegistration(), keys=await caches.keys();
                state={active:r?.active?.state,waiting:r?.waiting?.state??null,
                  changed:navigator.serviceWorker.controller!==window.__fm432OldController,
                  changes:window.__fm432ControllerChanges,
                  caches:keys.filter(x=>x.startsWith('fotomag-public:/:'))};
                if(state.active==='activated'&&!state.waiting&&state.changed&&state.changes===1&&
                   state.caches.includes('fotomag-public:/:'+rev))return {ok:true,...state};
                await new Promise(resolve=>setTimeout(resolve,100));
              }while(Date.now()<deadline);
              return {ok:false,...state};
            }""",candidate_rev)
            assert activated["ok"],activated
            assert page.evaluate("() => performance.timeOrigin") == old_document, "Open old document unexpectedly navigated"
            assert document_refs(page) == old_navigation["script_css_refs"]
            continuity = page.evaluate("""() => ({
              same_controller:navigator.serviceWorker.controller===window.__fm432OldController,
              controller_changes:window.__fm432ControllerChanges
            })""")
            assert continuity == {"same_controller": False, "controller_changes": 1}, continuity
            new_tab = context.new_page()
            fresh_navigation = verify_navigation(new_tab, root, origin)
            candidate_cache = verify_cache(new_tab, root, origin, candidate_rev)
            # Old open documents still receive their exact versioned code;
            # fetch from a neutral controlled page, without relaxing real CSP.
            new_tab.goto(origin+PROBE, wait_until="domcontentloaded")
            old_refs=[name for name in old_navigation["script_css_refs"]
                      if re.search(r"\?v=[a-f0-9]{16}$",name) and name not in fresh_navigation["script_css_refs"]]
            assert old_refs,"Expected changed versioned assets"
            for name in old_refs:
                got=new_tab.evaluate("""async path=>{
                  const r=await fetch('./'+path), bytes=await r.arrayBuffer();
                  const hash=await crypto.subtle.digest('SHA-256',bytes);
                  return {status:r.status,hash:[...new Uint8Array(hash)].map(x=>x.toString(16).padStart(2,'0')).join('')};
                }""",name)
                assert got=={"status":200,"hash":source_hash(old_root,name.split('?')[0])},(name,got)
            legacy=cache_snapshot(new_tab)
            for entry in legacy:
                if entry["name"].startswith("fotomag-versioned-code:"):
                    assert all(re.fullmatch(r"v=[a-f0-9]{16}",urlsplit(x["url"]).query) and
                      urlsplit(x["url"]).path.startswith("/assets/") and
                      not urlsplit(x["url"]).path.startswith("/assets/smart-order/") for x in entry["files"])
            report["checks"].append({"id":"candidate-activates-with-old-client","status":"PASS",
                "candidate_cache":candidate_cache,"open_old_navigation":old_navigation,
                "new_tab_current":fresh_navigation,"old_versioned_code_verified":len(old_refs),
                "open_document_unchanged":True,**continuity})
        print("PASS candidate-activates-with-old-client",flush=True)

        # Closing/reopening that same profile releases the old controlled tabs.
        with profile(pw, executable, profiles / "upgrade", origin, report) as (_, page):
            page.goto(origin + PROBE, wait_until="domcontentloaded")
            page.wait_for_function("""async rev => {
              const r=await navigator.serviceWorker.getRegistration(), keys=await caches.keys();
              return Boolean(r?.active)&&r.active.state==='activated'&&!r.waiting&&
                keys.filter(x=>x.startsWith('fotomag-public:/:')).join() === 'fotomag-public:/:'+rev;
            }""", arg=candidate_rev)
            page.reload(wait_until="domcontentloaded")
            upgraded = verify_cache(page, root, origin, candidate_rev)
            navigation = verify_navigation(page, root, origin)
            exclusions = private_cache_exclusion(page, origin)
            report["checks"].append({"id": "same-profile-upgraded", "status": "PASS", **upgraded,
                                     "navigation": navigation, "private_fetch_probes": exclusions})
            page.screenshot(path=str(output / "432-upgraded-sw-profile.jpg"), type="jpeg", quality=80)
            report["screenshots"].append("432-upgraded-sw-profile.jpg")
        assert not server["writes"], server["writes"]
        report["loopback_request_count"] = len(server["requests"])
        report["write_request_count"] = len(server["writes"])
    assert not report["blocked_requests"], report["blocked_requests"]
    assert not report["javascript_errors"], report["javascript_errors"]
    print("PASS same-profile-upgraded", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--old-root", type=Path)
    source.add_argument("--old-ref", help="Local Git commit for the old public shell, e.g. the 4.3 release")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser-executable", type=Path)
    args = parser.parse_args()
    args.root = args.root.resolve()
    output = args.output.resolve() if args.output else Path(tempfile.mkdtemp(prefix="fotomag432-sw-"))
    if output.is_relative_to(args.root):
        raise SystemExit("Keep browser profiles and evidence outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    report = {"status": "INCOMPLETE", "checks": [], "blocked_requests": [], "javascript_errors": [],
              "scope": "Real loopback public-shell service-worker lifecycle; clean profile and persisted old profile. No live receiver, delivery, production origin or complete offline Smart Order claim.",
              "screenshots": []}
    started = time.monotonic()
    try:
        with old_source(args.root, args.old_root, args.old_ref) as (old_root, old_commit), sync_playwright() as pw:
            run(pw, args, old_root, old_commit, output, report)
        report["status"] = "PASS"
    except Exception as error:
        report["status"] = "FAIL"
        report["failure"] = str(error)
        raise
    finally:
        report["seconds"] = round(time.monotonic() - started, 3)
        (output / "SMART432_SW.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"status": report["status"], "report": str(output / "SMART432_SW.json")}))


if __name__ == "__main__":
    main()
