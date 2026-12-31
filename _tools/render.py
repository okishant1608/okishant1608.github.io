"""Render approved articles to a self-contained /entries/ subtree."""

import datetime as dt
import hashlib
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from email.utils import format_datetime
from html import escape as esc
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import markdown
from bs4 import BeautifulSoup
from content import collect, require
from markdown.inlinepatterns import InlineProcessor
from markdown.util import AtomicString

BASE = "https://okishant1608.github.io/entries/"
IMAGES = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8", ".jpeg": b"\xff\xd8", ".webp": b"RIFF"}
LANGS = {
    "c": "cpp",
    "cpp": "cpp",
    "python": "python",
    "sh": "sh",
    "java": "java",
    "javascript": "javascript",
    "asm": "asm",
    "bash": "sh",
    "rust": "rust",
}


class Inline(InlineProcessor):
    def handleMatch(self, m, data):
        if m.group("math"):
            el = ET.Element("span", {"class": "equation"})
            display = len(m["math"]) == 2
            el.text = AtomicString(
                (r"\[" if display else r"\(") + m["tex"] + (r"\]" if display else r"\)")
            )
        else:
            target, _, alias = m["wiki"].partition("|")
            el = ET.Element("a", {"href": target, "data-embed": m["embed"]})
            el.text = AtomicString(alias or target)
        return el, m.start(), m.end()


def asset_bytes(path):
    ext = path.suffix.lower()
    data = path.read_bytes()
    magic = {**IMAGES, ".pdf": b"%PDF-"}.get(ext)
    require(magic and data.startswith(magic), "Invalid attachment: " + path.name)
    if ext == ".pdf":
        return data
    fmt = ext[1:] + ":-"
    return subprocess.run(
        [
            shutil.which("magick") or "convert",
            fmt,
            "-auto-orient",
            "-resize",
            "2000x2000>",
            "-strip",
            "-quality",
            "88",
            fmt,
        ],
        input=data,
        capture_output=True,
        check=True,
    ).stdout


def resolve(target, path, meta, notes, assets, files):
    require(target and not re.search(r"[\x00-\x1f\\]", target), "Invalid link")
    url = urlsplit(target)
    if url.scheme in ("https", "http", "mailto"):
        require(url.scheme == "mailto" or url.hostname, "Invalid URL")
        require(not url.username and not url.password, "Remove credentials from URL")
        if url.hostname == "okishant1608.github.io":
            return url.path + ("#" + url.fragment if url.fragment else ""), False
        return target, False
    require(not (url.scheme or url.netloc or url.query), "Unsafe link: " + target)
    if url.path.startswith(("/posts/", "/projects/")) or url.path in ("/", "/index.html"):
        return target, False
    name = unquote(url.path)
    if name.startswith("../") and "/" in name[3:]:
        name = name[3:]
    require(
        not name.startswith("/") and ".." not in name.split("/") and "\\" not in name,
        "Outside Website: " + target,
    )
    name = name.removeprefix("Website/")
    matches = [
        slug
        for slug, (p, _, _) in notes.items()
        if name in (p.stem, p.name, str(p), str(p.with_suffix("")))
    ]
    asset = name.removeprefix("Assets/")
    if asset in assets:
        require(not matches and asset in meta.get("assets", []), "Unapproved asset: " + asset)
        file = assets[asset]
        data = asset_bytes(file)
        ext = file.suffix.lower()
        key = "assets/" + hashlib.sha256(data).hexdigest()[:24] + ext
        files[key] = data
        return "/entries/" + key, ext in IMAGES
    if not name:
        matches = [meta["slug"]]
    require(len(matches) == 1, "Missing, private or ambiguous link: " + target)
    fragment = unquote(url.fragment)
    return "/entries/" + matches[0] + "/" + ("#" + fragment if fragment else ""), False


def article(path, meta, body, notes, assets, files):
    md = markdown.Markdown(extensions=["fenced_code", "tables", "toc"])
    md.preprocessors.deregister("html_block")
    md.inlinePatterns.deregister("html")
    md.inlinePatterns.register(
        Inline(
            r"(?P<embed>!?)\[\[(?P<wiki>[^\]\n]+)\]\]|(?P<math>[$]{1,2})(?P<tex>[^$]+?)(?P=math)"
        ),
        "obsidian",
        185,
    )
    soup = BeautifulSoup(md.convert(body), "html.parser")
    if meta["category"] == "project":
        for heading in soup.find_all("h2"):
            following = heading.find_next_sibling()
            if following is None or following.name == "h2":
                heading.decompose()
        require(soup.get_text(strip=True) or soup.find("img"), "Add project details first")
    for node in soup.find_all(["img", "a"]):
        img = node.name == "img"
        embed = node.attrs.pop("data-embed", "") or img
        key = "src" if img else "href"
        href, picture = resolve(node[key], path, meta, notes, assets, files)
        if embed and picture:
            alt = node.get("alt") or node.get_text()
            node.replace_with(soup.new_tag("img", src=href, alt=alt, loading="lazy"))
        else:
            require(not embed or href.endswith(".pdf"), "Only local asset embeds allowed")
            if img:
                link = soup.new_tag("a", href=href)
                link.string = node.get("alt") or "Download PDF"
                node.replace_with(link)
            else:
                node[key] = href
    for node in soup.find_all(string=True):
        if not node.find_parent(["pre", "code"]) and "[[" in node:
            raise ValueError("Unresolved wikilink. Check brackets or use inline code.")
    for code in soup.select("pre > code[class]"):
        lang = LANGS.get(code["class"][0].removeprefix("language-"))
        if lang:
            result = subprocess.run(
                ["source-highlight", "-s", lang, "-f", "html"],
                input=code.get_text(),
                check=False,
                capture_output=True,
                text=True,
            )
            if not result.returncode:
                highlighted = BeautifulSoup(result.stdout, "html.parser")
                code.clear()
                code.extend(list(highlighted.tt.contents))
    extra = []
    if meta.get("repository"):
        extra.append(f'<a href="{esc(meta["repository"])}">GitHub</a>')
    extra.extend(esc(x) for x in [meta.get("status"), *meta.get("technologies", [])] if x)
    return " · ".join(extra) + str(soup)


def mathjax(files):
    root = Path(
        os.environ.get(
            "SITE_MATHJAX", Path.home() / ".local/share/website-tools/node_modules/mathjax/es5"
        )
    )
    if "SITE_MATHJAX" not in os.environ and not root.exists():
        root = next(
            Path(sys.prefix).glob("lib/python*/site-packages/_aqt/data/web/js/vendor/mathjax"), root
        )
    fonts = "output/chtml/fonts/woff-v2/"
    require((root / fonts / "MathJax_Main-Regular.woff").is_file(), "Install MathJax (see README)")
    license_path = root.parent / "LICENSE"
    if not license_path.is_file():
        license_path = Path("/usr/share/licenses/spdx/Apache-2.0.txt")
    files["math/LICENSE.txt"] = license_path.read_bytes()
    for name in ["tex-chtml-full.js", *(fonts + p.name for p in (root / fonts).glob("*.woff"))]:
        files["math/" + name] = (root / name).read_bytes()


ORIGIN = BASE.removesuffix("entries/")
ROOMS = {"project": "projects", "resource": "bookmarks"}


def page(title, desc, url, body, room="larp", math=False):
    script = '<script defer src="/entries/math/tex-chtml-full.js"></script>' if math else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title><link rel="canonical" href="{url}">
<meta name="description" content="{esc(desc)}"><meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{url}">
<meta property="og:type" content="article"><link rel="stylesheet" href="/style.css">
<link rel="alternate" type="application/rss+xml" href="/feed.xml">{script}</head>
<body class="post-page"><article class="post-window entry"><header class="cave-titlebar">{room}</header>
<main class="post-content"><h1>{esc(title)}</h1>{body}
<nav aria-label="cave"><a href="/index.html#{room}">back to {room}</a> · <a href="/feed.xml">RSS</a></nav>
</main></article><script src="/projects/mandelbrot/wallpaper.js"></script></body></html>""".encode()


def block(home, name, value):
    start, end = f"<!-- cave:{name} -->", f"<!-- /cave:{name} -->"
    require(
        home.count(start) == home.count(end) == 1 and home.index(start) < home.index(end),
        "Restore markers in index.html: " + name,
    )
    return home.split(start)[0] + start + value + end + home.split(end)[1]


def build(root, home, *, collection=None):
    notes, assets = collect(root) if collection is None else collection
    files = {}
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    for k, v in {"title": "cave", "link": ORIGIN, "description": "Ishant Agarwal"}.items():
        ET.SubElement(channel, k).text = v
    sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    urls = {ORIGIN: "", ORIGIN + "projects/mandelbrot/": ""}
    # The two original posts were added to posts/ on the same day.
    items = [
        ("2026-12-11", ORIGIN + "posts/" + name + ".html", title, desc)
        for name, title, desc in [
            ("my-plans-for-the-winter", "my plans for the winter", "so much to do, so little time"),
            ("intro", "intro", "meet the larp."),
        ]
    ]
    groups, rows = {}, []
    rooms = {"projects": "", "larp": "", "resources": ""}
    for slug in sorted(notes, key=lambda s: notes[s][1]["date"], reverse=True):
        path, m, body = notes[slug]
        url, title, date = BASE + slug + "/", m["title"], m["date"]
        desc = m.get("description") or title
        room = ROOMS.get(m["category"], "larp")
        key = "resources" if room == "bookmarks" else room
        link = f'<a href="/entries/{slug}/">{esc(title)}</a>'
        summary = f"<p>{esc(desc)}</p>" if desc != title else ""
        rooms[key] += f"\n    <article><h3>{link}</h3>{summary}</article>"
        html = article(path, m, body, notes, assets, files)
        row = f"<li>{date} {link}</li>"
        rows.append(row)
        links = []
        for label in ["Category — " + m["category"], *("Tag — " + t for t in m.get("tags", []))]:
            groups.setdefault(label, []).append(row)
            anchor = hashlib.sha256(label.encode()).hexdigest()[:12]
            links.append(f'<a href="/entries/#{anchor}">{esc(label)}</a>')
        info = date + (" · Updated " + m["updated"] if m.get("updated") else "")
        math = 'class="equation"' in html
        if math and "math/tex-chtml-full.js" not in files:
            mathjax(files)
        files[slug + "/index.html"] = page(
            title,
            desc,
            url,
            f'<small>{info} · {" · ".join(links)}</small><div class="prose">{html}</div>',
            room,
            math,
        )
        items.append((date, url, title, desc))
        urls[url] = m.get("updated") or date
    if rows:
        urls[BASE] = ""
        index = "<ul>" + "".join(rows) + "</ul>"
        for label, entries in sorted(groups.items()):
            anchor = hashlib.sha256(label.encode()).hexdigest()[:12]
            index += f'<h2 id="{anchor}">{esc(label)}</h2><ul>{"".join(entries)}</ul>'
        files["index.html"] = page("archive", "Ishant Agarwal", BASE, index)
    files = {"entries/" + key: value for key, value in files.items()}
    for name, value in rooms.items():
        home = block(home, name, value)
    files["index.html"] = home.encode()
    for date, url, title, desc in sorted(items, key=lambda x: x[0], reverse=True):
        urls.setdefault(url, "")
        stamp = dt.datetime.fromisoformat(date).replace(tzinfo=dt.UTC)
        item = ET.SubElement(channel, "item")
        for k, v in {
            "title": title,
            "link": url,
            "guid": url,
            "description": desc,
            "pubDate": format_datetime(stamp),
        }.items():
            ET.SubElement(item, k).text = v
    for url, date in urls.items():
        entry = ET.SubElement(sitemap, "url")
        ET.SubElement(entry, "loc").text = url
        if date:
            ET.SubElement(entry, "lastmod").text = date
    for name, tree in [("feed", rss), ("sitemap", sitemap)]:
        files[name + ".xml"] = ET.tostring(tree, encoding="utf-8", xml_declaration=True)
    return files


def validate(files, fix=False):
    pages = {
        p: BeautifulSoup(data, "html.parser") for p, data in files.items() if p.endswith(".html")
    }
    for p, soup in pages.items():
        for el in soup.select("[href],[src]"):
            href = el.get("href") or el.get("src", "")
            url = urlsplit(urljoin(ORIGIN + p, href))
            if url.netloc != urlsplit(ORIGIN).netloc:
                require(url.scheme in ("http", "https", "mailto"), "Unsafe link: " + href)
                continue
            target = unquote(url.path).lstrip("/")
            if not target or target.endswith("/"):
                target += "index.html"
            require(target in files, f"{p}: broken link {href}")
            anchor = unquote(url.fragment)
            if anchor and target in pages and not pages[target].find(id=anchor):
                heading = next(
                    (
                        h
                        for h in pages[target].select("h2,h3,h4,h5,h6,h1")
                        if h.get("id") and h.get_text() == anchor
                    ),
                    None,
                )
                require(fix and heading and p.startswith("entries/"), "Broken heading: " + href)
                el["href"] = href.split("#")[0] + "#" + heading["id"]
                files[p] = str(soup).encode()
    for key in ("feed.xml", "sitemap.xml"):
        require(key in files, "Missing " + key)
        for item in ET.fromstring(files[key]).iter():
            if item.tag.split("}")[-1] in ("link", "loc"):
                path = item.text.removeprefix(ORIGIN)
                require(
                    path + ("index.html" if not path or path.endswith("/") else "") in files,
                    "Broken XML link: " + item.text,
                )
    require(files.get("projects/mandelbrot/mandelbrot.wasm", b"").startswith(b"\0asm"), "Bad WASM")
    for path in (
        "posts/intro.html",
        "posts/my-plans-for-the-winter.html",
        "projects/mandelbrot/worker.js",
        "projects/mandelbrot/mandelbrot.wasm",
        "fonts/IMFellEnglish.ttf",
        "fonts/UnifrakturMaguntia.ttf",
    ):
        require(path in files, "Missing " + path)
