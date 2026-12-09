"""Refresh (--write) or verify content-versioned local client asset URLs."""
from pathlib import Path
import argparse
import hashlib
import re

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("index.html", "mugs.html", "souvenirs.html", "privacy.html")
# Only literal same-project URLs, never text from a request or configuration.
REFERENCE = re.compile(rb"""(?P<quote>["'])(?P<path>assets/[A-Za-z0-9_./-]+\.(?:js|css|json))(?:\?v=[A-Za-z0-9_-]+)?(?P=quote)""")
SW_STAMP = re.compile(rb"(const SHELL_REVISION = ')[A-Za-z0-9_-]+(';)")

def fingerprint(content):
    return hashlib.sha256(content).hexdigest()[:16]

def asset_url(root, name):
    return name + "?v=" + fingerprint((root / name).read_bytes())

def update(root, write=False, *, include_worker=True):
    desired = {}
    active = set()

    def rewrite(name):
        if name in desired:
            return desired[name]
        if name in active:
            raise ValueError("Versioned asset dependency cycle: " + name)
        active.add(name)
        def reference(match):
            dep = match["path"].decode("ascii")
            if ".." in Path(dep).parts:
                raise ValueError("Unexpected parent path in asset URL")
            token = fingerprint(rewrite(dep)).encode()
            return match["quote"] + match["path"] + b"?v=" + token + match["quote"]
        body = (root / name).read_bytes()
        updated = REFERENCE.sub(reference, body) if name.endswith((".html", ".js")) else body
        active.remove(name)
        desired[name] = updated
        return updated

    for name in PAGES:
        rewrite(name)
    nested = root / 'assets/smart-order'
    for page in ('index.html','receive.html'):
        path = nested / page
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        def nested_reference(m):
            rel=m[2].decode('ascii')
            dep=(nested / rel).resolve()
            if not dep.is_relative_to((root/'assets').resolve()) or not dep.is_file():
                raise ValueError('Invalid Smart Order dependency')
            token=fingerprint(rewrite(dep.relative_to(root.resolve()).as_posix())).encode()
            return m[1]+m[2]+b'?v='+token+b'"'
        desired[name]=re.sub(rb'((?:src|href)=")([.a-zA-Z0-9_/-]+\.(?:js|css))(?:\?v=[A-Za-z0-9_-]+)?"',nested_reference,path.read_bytes())
    if include_worker and (root / "sw.js").is_file():
        # Include every static input the offline shell could serve. Hash exact
        # bytes after stamping; change of a nested asset also invalidates the SW.
        digest = hashlib.sha256()
        files = [*PAGES, "site.webmanifest"]
        files.extend(p.relative_to(root).as_posix() for p in (root / "assets").rglob("*") if p.is_file())
        for name in sorted(files):
            body = desired[name] if name in desired else (root / name).read_bytes()
            digest.update(name.encode() + b"\0" + hashlib.sha256(body).digest())
        worker = (root / "sw.js").read_bytes()
        if len(SW_STAMP.findall(worker)) != 1:
            raise ValueError("Service-worker shell revision marker missing or ambiguous")
        # Worker-only logic changes also invalidate the shell; normalize its own stamp.
        digest.update(b"sw.js\0" + hashlib.sha256(SW_STAMP.sub(rb"\g<1>0000000000000000\g<2>", worker)).digest())
        desired["sw.js"] = SW_STAMP.sub(lambda m: m[1] + digest.hexdigest()[:16].encode() + m[2], worker)
    changes = [name for name, value in desired.items() if (root / name).read_bytes() != value]
    if write:
        for name in changes:
            (root / name).write_bytes(desired[name])
    return changes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    changes = update(ROOT, args.write)
    if changes:
        print(("Updated" if args.write else "Stale asset references; run with --write:"), *changes, sep="\n")
    else:
        print("PASS: content-versioned client URLs")
    raise SystemExit(int(bool(changes) and not args.write))
