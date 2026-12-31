"""Local editor. Only explicit saves touch source files."""

import base64
import datetime
import hashlib
import html
import json
import mimetypes
import os
import re
import runpy
import secrets
import subprocess
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import content
import render
from bs4 import BeautifulSoup
from content import require

HERE = Path(__file__).resolve().parent
cli = runpy.run_path(str(HERE.parent / "cave-publish"))
ROOMS = ["projects", "larp", "listening to", "bookmarks", "who is ishant"]
GROUPS = ("life", "work", "fun")
ROOM = re.compile(r'<details class="room-window".*?</details>', re.DOTALL)
CARD = re.compile(
    r'<article><h3><a href="([^"]+)">([^<]*)</a></h3><p>(.*?)</p></article>', re.DOTALL
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def spotify(link):
    m = re.fullmatch(
        r"https://open\.spotify\.com/(?:intl-\w+/)?(?:embed/)?(album|track|playlist|artist|episode|show)/([A-Za-z0-9]{22})/?(?:\?[^#]*)?",
        link.strip(),
    )
    require(m, "Paste a Spotify track, album, playlist, artist, episode or show link.")
    return "https://open.spotify.com/embed/" + "/".join(m.groups())


def room(home, name, edit=None):
    matches = [m for m in ROOM.finditer(home) if f">{name}</summary>" in m[0]]
    require(len(matches) == 1, "Homepage structure changed. Check " + name)
    match = matches[0]
    source = match[0]
    result = {}
    replacements = []

    def field(key, pattern):
        found = re.search(pattern, source, re.DOTALL)
        require(found, "Missing field: " + key)
        result[key] = html.unescape(found[1])
        if edit is not None and edit[key] != result[key]:
            value = edit[key]
            if key == "Spotify link":
                value = spotify(value)
            require(value.strip() or key != "Heading", "Add a heading.")
            replacements.append(
                (*found.span(1), html.escape(value, quote=key == "Spotify link"))
            )

    field("Heading", r"<h2>(.*?)</h2>")
    if name != "bookmarks":
        field("Description", r"</h2><p>(.*?)</p>")
    if name == "who is ishant":
        field("Closing line", r"</p><p>(.*?)</p>")
        field("Currently", r"</strong>(.*?)</p>")
    if name == "listening to":
        field("Spotify link", r'<iframe class="spotify-embed" src="([^"]+)"')
    if name == "projects":
        field("Mandelbrot title", r'href="projects/mandelbrot/">([^<]*)</a>')
        field(
            "Mandelbrot summary",
            r'href="projects/mandelbrot/">[^<]*</a></h3><p>(.*?)</p>',
        )
    if name == "larp":
        field("Footer", r'<p class="room-note">(.*?)</p>')
    if name == "bookmarks":
        for group in GROUPS:
            marker = (
                "<!-- /cave:resources -->"
                if group == "work"
                else f"<!-- bookmarks:{group} -->"
            )
            start = source.index(marker) + len(marker)
            end = source.index("</section>", start)
            chunk = source[start:end]
            require(
                not CARD.sub("", chunk).strip(),
                "Unexpected bookmark markup in " + group,
            )
            result[group] = [list(map(html.unescape, c)) for c in CARD.findall(chunk)]
            if edit is None or edit[group] == result[group]:
                continue
            cards = ""
            for url, title, desc in edit[group]:
                link = urlsplit(url)
                require(
                    link.scheme in ("https", "http")
                    and link.hostname
                    and not link.username
                    and not re.search(r"[\s\\\x00-\x1f]", url)
                    and title.strip(),
                    "Each bookmark needs a title and an http or https URL.",
                )
                cards += f'\n    <article><h3><a href="{html.escape(url)}">{html.escape(title)}</a></h3><p>{html.escape(desc)}</p></article>'
            replacements.append((start, end, cards))
    if edit is None:
        return result
    for a, b, value in sorted(replacements, reverse=True):
        source = source[:a] + value + source[b:]
    return home[: match.start()] + source + home[match.end() :]


def notes(root):
    # Only include published notes and standard Website drafts.
    out = {}
    if not root:
        return out
    for kind, folder in content.FOLDERS.items():
        directory = root / folder
        require(
            directory.resolve() == directory and directory.is_dir(),
            "Check Website/" + folder,
        )
        for p in directory.glob("*.md"):
            if (
                p.name.startswith(".")
                or "conflicted copy" in p.name.lower()
                or p.is_symlink()
                or not p.is_file()
                or p.stat().st_nlink != 1
            ):
                continue
            raw = p.read_bytes()
            text = raw.decode()
            draft = (
                "\ndraft: true\npublish: false\n" in text.partition("\n---\n")[0] + "\n"
            )
            if draft:
                text = text.replace(
                    "\ndraft: true\npublish: false\n",
                    "\ndraft: false\npublish: true\n",
                    1,
                )
            try:
                parsed = content.parse(text, kind)
            except ValueError:
                if draft:
                    continue
                raise
            if parsed:
                meta, body = parsed
                out[str(p.relative_to(root))] = {
                    "meta": meta,
                    "body": body,
                    "draft": draft,
                    "version": digest(raw),
                }
    return out


def encode(meta, body, draft):
    header = ["---"]
    for key, value in meta.items():
        if key not in ("draft", "publish"):
            header.append(key + ": " + json.dumps(value, ensure_ascii=False))
    header.extend(
        ["draft: true", "publish: false"]
        if draft
        else ["draft: false", "publish: true"]
    )
    return ("\n".join(header) + "\n---\n\n" + body.strip() + "\n").encode()


def write(path, data, expected):
    if expected is None:
        with path.open("xb") as f:
            f.write(data)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        require(
            not path.is_symlink() and path.read_bytes() == expected,
            "File changed. Reload before saving.",
        )
        tmp.chmod(path.stat().st_mode & 0o777)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


class Editor:
    def __init__(self, site, root):
        self.site = site
        self.root = root
        self.preview = {}
        self.undo = None
        self.lock = threading.Lock()
        self.reviewed = None
        self.pending = None

    def state(self):
        data = (self.site / "index.html").read_bytes()
        return {
            "rooms": {n: room(data.decode(), n) for n in ROOMS},
            "version": digest(data),
            "notes": notes(self.root),
            "configured": bool(self.root),
            "today": datetime.date.today().isoformat(),
            "undo": self.undo[0].name if self.undo else None,
        }

    def release(self, req):
        require(
            Path.cwd() == self.site == cli["ROOT"],
            "Start the editor from the website repository.",
        )
        cli["check_destination"]()
        git = cli["git"]
        action = req["action"]
        if self.pending:
            pending = self.pending
            require(
                git("rev-parse", "HEAD") == pending["commit"]
                and git("rev-parse", "origin/main") == pending["base"],
                "Git history changed. Check main and origin/main before continuing.",
            )
            if action == "review":
                return pending
            require(
                action == "push"
                and req.get("commit") == pending["commit"]
                and req.get("token") == pending["token"],
                "Review the local commit again.",
            )
            # Name the reviewed object explicitly, even if HEAD moves during the push.
            try:
                pushed = subprocess.run(
                    ["git", "push", "origin", pending["commit"] + ":refs/heads/main"],
                    env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                    capture_output=True,
                    timeout=90,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise ValueError(
                    "Push timed out. Check GitHub before retrying."
                ) from exc
            require(
                pushed.returncode == 0,
                "Push failed. Your commit is local. Check GitHub authentication, connectivity and branch status before retrying.",
            )
            self.pending = None
            return {"pushed": pending["commit"]}
        require(action != "push", "No reviewed commit is waiting for a push.")
        require(
            self.root and self.root.resolve() == self.root,
            "Configure the Website folder first.",
        )
        base = git("rev-parse", "HEAD")
        old = cli["static"]()
        result, changes = cli["plan"](self.root, old)
        paths = cli["review"](result, ["index.html"])
        removals = sorted(p for p in set(paths) | set(changes) if p not in result)
        review = {
            "base": base,
            "paths": paths,
            "removals": removals,
            "source": digest(old["index.html"]),
        }
        if action == "review":
            self.reviewed = {**review, "token": secrets.token_urlsafe()}
            return self.reviewed
        require(
            self.reviewed and self.reviewed == {**review, "token": req.get("token")},
            "The files or review changed. Close and review again.",
        )
        require(
            not removals or req.get("remove") is True, "Confirm file removals first."
        )
        self.reviewed = None
        commit = cli["commit_site"](result, changes, paths)
        self.undo = None
        require(
            git("rev-list", "--parents", "-1", commit) == commit + " " + base,
            "Unexpected commit history. Review locally.",
        )
        actual = set(
            git("diff", "--no-renames", "--name-only", "-z", base, commit).split(chr(0))
        ) - {""}
        require(
            actual == set(paths), "Commit files differ from review. Inspect locally."
        )
        for name, item in paths.items():
            if item["digest"]:
                data = subprocess.check_output(["git", "show", commit + ":" + name])
                require(
                    digest(data) == item["digest"],
                    "Committed content changed. Inspect locally.",
                )
        self.pending = {**review, "commit": commit, "token": secrets.token_urlsafe()}
        return self.pending

    def action(self, req):
        if req["action"] in ("review", "commit", "push"):
            return self.release(req)
        if req["action"] == "upload":
            require(self.root, "Configure Website first.")
            folder = self.root / "Assets"
            require(
                folder.resolve() == folder and folder.is_dir(), "Check Website/Assets."
            )
            data = base64.b64decode(req["data"], validate=True)
            ext = next(
                (k for k, v in render.IMAGES.items() if data.startswith(v)), None
            )
            require(
                ext and (ext != ".webp" or data[8:12] == b"WEBP"),
                "Choose a PNG, JPEG or WebP image.",
            )
            name = "image-" + digest(data)[:20] + ext
            path = folder / name
            require(not path.is_symlink(), "Unsafe image file.")
            if path.exists():
                require(path.read_bytes() == data, "Choose a different image.")
            else:
                write(path, data, None)
            return {"name": name}
        if req["action"] == "undo":
            require(self.undo, "No previous edit.")
            path, before, after = self.undo
            write(path, before, after)
            self.undo = None
            return self.state()
        save = req["action"] == "save"
        path = self.site / "index.html"
        before = path.read_bytes()
        home = before.decode()
        files = cli["static"]()
        target = "index.html"
        if "room" in req:
            require(
                req["version"] == digest(before),
                "Homepage changed. Reload before saving.",
            )
            home = room(home, req["room"], req["fields"])
            after = files[target] = home.encode()
            if not save and self.root:
                files = {k: v for k, v in files.items() if not k.startswith("entries/")}
                files.update(render.build(self.root, home))
            render.validate(files, fix=not save)
            soup = BeautifulSoup(files[target].decode(), "html.parser")
            for frame in soup.select("iframe"):
                replacement = soup.new_tag("p")
                replacement.string = (
                    "Spotify player · "
                    + frame["src"].split("/")[-2]
                    + " · playback disabled in preview"
                )
                frame.replace_with(replacement)
            soup.find(id="cave-rooms").attrs.pop("hidden", None)
            soup.select("details")[ROOMS.index(req["room"])]["open"] = ""
            files[target] = str(soup).encode()
        else:
            root = self.root
            require(root and root.resolve() == root, "Configure Website first.")
            original = notes(root)
            old = original.get(req["id"])
            require(
                not req["id"] or (old and old["version"] == req["version"]),
                "Note changed. Reload before saving.",
            )
            meta = (
                old["meta"].copy()
                if old
                else {
                    "category": req["kind"],
                    "slug": content.slugify(req["title"]),
                    "assets": [],
                }
            )
            kind = meta["category"]
            folder = root / content.FOLDERS[kind]
            meta.update(
                title=req["title"].strip(),
                description=req["description"],
                date=req["date"],
                tags=[t.strip() for t in req["tags"].split(",") if t.strip()],
            )
            if kind == "project":
                meta.update(repository=req["repository"], status=req["status"])
            slug = meta["slug"]
            require(slug, "Use a title with letters or numbers for the page URL.")
            path = root / req["id"] if old else folder / (slug + ".md")
            require(
                path.parent == folder
                and folder.resolve() == folder
                and not path.is_symlink(),
                "Invalid note path.",
            )
            before = path.read_bytes() if old else None
            require(
                digest(before) == old["version"] if old else not path.exists(),
                "File changed or title already used.",
            )
            body = req["body"]
            # Newly selected attachments must be named explicitly in the editor.
            if "assets" in req:
                assets = req["assets"]
                require(
                    isinstance(assets, list)
                    and all(
                        isinstance(a, str)
                        and a
                        and Path(a).name == a
                        and not a.startswith(".")
                        for a in assets
                    ),
                    "Use one attachment filename per line.",
                )
                meta["assets"] = list(dict.fromkeys(assets))
            parsed, body = content.parse(encode(meta, body, False).decode(), kind)
            draft = req["draft"]
            after = encode(meta, body, draft)
            if not (save and draft and (not old or old["draft"])):
                collection = content.collect(root)
                approved = collection[0]
                rel = path.relative_to(root)
                require(
                    slug not in approved or approved[slug][0] == rel, "Duplicate URL."
                )
                approved.pop(slug, None)
                if not (save and draft):
                    require(
                        all(b != body for _, _, b in approved.values()),
                        "Duplicate article body.",
                    )
                    approved[slug] = (rel, parsed, body)
                files = {k: v for k, v in files.items() if not k.startswith("entries/")}
                files.update(render.build(root, home, collection=collection))
                render.validate(files, fix=True)
                target = f"entries/{slug}/index.html"
        if save:
            write(path, after, before)
            self.undo = (path, before, after) if before is not None else None
            state = self.state()
            if "room" not in req:
                state["savedId"] = str(path.relative_to(root))
            return state
        self.preview = files
        return {"url": "/" + target}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, data, mime, code=200, preview=False):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        policy = "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
        if preview:
            policy += "sandbox allow-same-origin; script-src 'none'; frame-src 'none'; frame-ancestors 'self'; style-src 'self' 'unsafe-inline'"
        else:
            policy += "frame-ancestors 'none'"
        self.send_header("Content-Security-Policy", policy)
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return self.headers.get("Host") == self.server.host

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path in ("/", "/editor.js", "/editor.css"):
            name = path[1:] or "editor.html"
            return self.respond(
                (HERE / name).read_bytes(),
                mimetypes.guess_type(name)[0] + "; charset=utf-8",
            )
        name = path[1:]
        if name.startswith("fonts/") and name in (
            "fonts/IMFellEnglish.ttf",
            "fonts/UnifrakturMaguntia.ttf",
        ):
            data = (self.server.editor.site / name).read_bytes()
        else:
            data = self.server.editor.preview.get(name)
        if data is None:
            return self.send_error(404)
        self.respond(
            data,
            (mimetypes.guess_type(name)[0] or "application/octet-stream")
            + ("; charset=utf-8" if name.endswith(".html") else ""),
            preview=True,
        )

    def do_POST(self):
        if (
            not self.allowed()
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.path != "/api"
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send_error(403)
        try:
            length = int(self.headers["Content-Length"])
            require(0 < length <= 16000000, "Request too large.")
            req = json.loads(self.rfile.read(length))
            editor = self.server.editor
            with editor.lock:
                result = (
                    editor.state() if req["action"] == "state" else editor.action(req)
                )
            self.respond(json.dumps(result).encode(), "application/json")
        except (
            ValueError,
            KeyError,
            TypeError,
            OSError,
            subprocess.SubprocessError,
        ) as exc:
            self.respond(
                json.dumps({"error": str(exc)}).encode(), "application/json", 400
            )


def serve(editor, open_browser=True):
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.editor = editor
        server.host = "127.0.0.1:" + str(server.server_port)
        url = "http://" + server.host
        print("Cave Editor •", url, "• Ctrl+C to stop", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    import sys

    os.chdir(cli["ROOT"])
    config = cli["CONFIG"]
    root = Path(
        os.environ.get("CAVE_WEBSITE")
        or (config.read_text().strip() if config.exists() else "")
    )
    if not (
        root.is_absolute()
        and root.name == "Website"
        and root.resolve() == root
        and root.is_dir()
    ):
        root = None
    try:
        serve(Editor(cli["ROOT"], root), "--no-browser" not in sys.argv)
    except PermissionError as exc:
        raise SystemExit(
            f"Cannot start the local editor ({exc}). Run ./cave-editor from your desktop terminal."
        ) from exc
