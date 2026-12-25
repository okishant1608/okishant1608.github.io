"""Read a small, strict subset of YAML and create new Obsidian notes."""

import datetime as dt
import json
import re
import unicodedata
from pathlib import Path

FOLDERS = {
    "blog": "Blog",
    "project": "Projects",
    "note": "Notes",
    "log": "Logs",
    "resource": "Resources",
    "update": "Updates",
}
FIELDS = {
    "title",
    "date",
    "updated",
    "description",
    "tags",
    "category",
    "draft",
    "publish",
    "slug",
    "assets",
    "repository",
    "technologies",
    "status",
}
LISTS = {"assets", "tags", "technologies"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def slugify(title):
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub("[^a-z0-9]+", "-", ascii_title.lower()).strip("-")


def template(kind, title="", day=""):
    source = Path(__file__).parent / "templates" / (kind + ".md")
    text = source.read_text()
    for key, value in {"title": title, "date": day, "slug": slugify(title)}.items():
        text = text.replace(f'{key}: ""', f"{key}: {json.dumps(value, ensure_ascii=False)}", 1)
    return text + "\n"


def setup(root):
    require(
        root.name == "Website" and root.parent.is_dir() and root.resolve() == root,
        "Choose a Website folder under an existing vault",
    )
    root.mkdir(exist_ok=True)
    for name in [*FOLDERS.values(), "Assets", "Templates"]:
        folder = root / name
        require(not folder.is_symlink(), f"Unsafe folder: {name}")
        folder.mkdir(exist_ok=True)
    for kind in FOLDERS:
        path = root / "Templates" / (kind + ".md")
        if not path.exists():
            with path.open("x") as f:
                f.write(template(kind))


def new(root, kind, title):
    today = dt.date.today().isoformat()
    if kind == "log" and not title:
        title = "Learning log " + today
    require(slugify(title), "Supply a title with letters or digits")
    folder = root / FOLDERS[kind]
    require(not folder.is_symlink(), "Unsafe folder")
    path = folder / (slugify(title) + ".md")
    with path.open("x") as f:
        f.write(template(kind, title, today))
    print(path)


def scalar(value):
    value = value.strip()
    if value.startswith('"'):
        result = json.loads(value)
        require(isinstance(result, str), "Expected string")
        return result
    if value.startswith("'"):
        require(value.endswith("'") and len(value) >= 2, "Unclosed string")
        return value[1:-1].replace("''", "'")
    require(not value.startswith(("&", "*", "!", "{", "|", ">")), "Quote this value")
    return value


def parse(text, kind):
    # Only exact, unique, top-level flags can open the publication gate.
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return None
    end = lines.index("---", 1)
    header = lines[1:end]
    if "publish: true" not in header or "draft: false" not in header:
        return None
    data = {}
    current = None
    for line in header:
        if not line.strip():
            continue
        if current and re.fullmatch(r"  - .+", line):
            data[current].append(scalar(line[4:]))
            continue
        key, sep, value = line.partition(":")
        require(sep and key in FIELDS and key not in data, f"Unknown or repeated field {key}")
        current = None
        value = value.strip()
        if key in LISTS:
            if not value:
                current = key
                data[key] = []
            elif value.startswith("[") and value.endswith("]"):
                try:
                    data[key] = json.loads(value)
                except ValueError:
                    require('"' not in value and "'" not in value, "Use JSON or block lists")
                    data[key] = [scalar(x) for x in value[1:-1].split(",")]
            else:
                raise ValueError(f"Use a list for {key}")
            require(all(isinstance(x, str) and x for x in data[key]), "Invalid list")
        else:
            data[key] = scalar(value)
    require(data.get("category") == kind and data.get("title"), "Check category and title")
    require(re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", data.get("slug", "")), "Invalid slug")
    for name in ("date", "updated"):
        if data.get(name):
            require(re.fullmatch(r"\d{4}-\d\d-\d\d", data[name]), "Use YYYY-MM-DD")
    date = dt.date.fromisoformat(data.get("date", ""))
    if data.get("updated"):
        require(dt.date.fromisoformat(data["updated"]) >= date, "updated precedes date")
    if data.get("repository"):
        require(
            re.fullmatch(r"https://github\.com/[\w-]+/[\w.-]+", data["repository"]),
            "Use https://github.com/owner/repo",
        )
    body = "\n".join(lines[end + 1 :]).strip()
    require(body and "%%" not in body, "Empty note or Obsidian comments. Review before publishing")
    require(
        not re.search(
            r"/(?:home|Users)/[^/\s]+/|file://|-----BEGIN [^\n]*PRIVATE KEY|"
            r"(?:gh[pousr]_|github_pat_|AKIA|sk-)[a-zA-Z0-9_]{16,}|"
            r"(?i:password|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+",
            text,
        ),
        "Possible personal path or credential. Remove before publishing",
    )
    return data, body


def collect(root):
    notes, assets, bodies = {}, {}, set()
    for kind, name in [*FOLDERS.items(), ("asset", "Assets")]:
        folder = root / name
        require(folder.is_dir() and not folder.is_symlink(), f"Missing or unsafe {name}")
        for path in sorted(folder.iterdir()):
            if path.name.startswith(".") or "conflicted copy" in path.name.lower():
                continue
            if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
                continue
            if kind == "asset":
                assets[path.name] = path
            elif path.suffix == ".md":
                try:
                    parsed = parse(path.read_text(), kind)
                    if not parsed:
                        print("Private/draft:", path.relative_to(root))
                        continue
                    meta, body = parsed
                    slug = meta["slug"]
                    require(slug not in notes and body not in bodies, "Duplicate slug or body")
                    notes[slug] = (path.relative_to(root), meta, body)
                    bodies.add(body)
                except ValueError as e:
                    raise ValueError(f"{path.name}: {e}") from e
    return notes, assets
