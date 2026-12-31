"""End-to-end regression tests. All writes are inside a disposable checkout."""

import contextlib
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import editor
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site = self.root / "site"
        self.website = self.root / "test vault" / "Website"
        self.website.parent.mkdir()
        self.site.mkdir()
        self.env = dict(
            os.environ,
            HOME=str(self.root),
            CAVE_WEBSITE=str(self.website),
            GIT_ALLOW_PROTOCOL="file",
            GIT_CONFIG_NOSYSTEM="1",
        )
        for name in ("_tools", "posts", "projects", "fonts"):
            shutil.copytree(ROOT / name, self.site / name)
        for name in ("cave-publish", "index.html", "style.css", "script.js", ".gitignore"):
            shutil.copy(ROOT / name, self.site / name)
        # Start clean even when running against a site with published articles.
        (self.site / "_tools/output.json").unlink(missing_ok=True)
        self.cli("setup", self.website)
        self.cli("sync")
        self.blog = self.website / "Blog" / "Logic & timing.md"
        self.cli("new", "larp", "Logic & timing")
        (self.blog.parent / "logic-timing.md").rename(self.blog)
        self.approved = (
            self.blog.read_text()
            .replace("draft: true", "draft: false")
            .replace("publish: false", "publish: true")
        )

    def cli(self, *args, ok=True, answers=""):
        run = subprocess.run(
            [self.site / "cave-publish", *args],
            check=False,
            cwd=self.root,
            env=self.env,
            input=answers,
            text=True,
            capture_output=True,
        )
        self.assertEqual(run.returncode == 0, ok, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.site, env=self.env, text=True
        ).strip()

    def test_privacy(self):
        secret = self.website.parent / "private.md"
        secret.write_text(self.approved + "SECRET")
        (self.blog.parent / "link.md").symlink_to(secret)
        (self.blog.parent / "hard.md").hardlink_to(secret)
        (self.blog.parent / ".hidden.md").write_text(secret.read_text())
        (self.website / "Templates" / "ignored.md").write_text(secret.read_text())
        (self.website / "Assets" / "secret.png").symlink_to(secret)
        for flag in ["draft: true", 'publish: "true"', "publish: yes", ""]:
            self.blog.write_text(
                secret.read_text().replace(
                    "draft: false" if flag.startswith("draft") else "publish: true", flag
                )
            )
            self.cli("sync")
            self.assertFalse((self.site / "entries/index.html").exists())
        for body in [
            "[[../../private]]",
            "[[missing]]",
            "![[secret.png]]",
            "![[absent.pdf]]",
            "[x](file:///tmp/x)",
            "api_key=private",
            "[x](javascript:alert)",
            "[x](%2E%2E/%2E%2E/private.md)",
            "[[Logic & timing#absent]]",
            "%% private %%",
        ]:
            self.blog.write_text(
                self.approved.replace("assets: []", 'assets: ["secret.png"]') + body
            )
            self.cli("sync", ok=False)
        self.blog.write_text(
            self.approved.replace("publish: true", "publish: true\npublish: false") + "x"
        )
        self.cli("sync", ok=False)
        self.assertFalse((self.site / "entries/index.html").exists())

    def test_workflow(self):
        self.cli("new", "project", "UART")
        project = self.website / "Projects" / "uart.md"
        project.write_text(
            project.read_text()
            .replace("draft: true", "draft: false")
            .replace("publish: false", "publish: true")
            .replace("## Technical architecture", "## Technical architecture\n\nDesign here.")
            + "Results here."
        )
        for kind in ("log", "note", "resource", "update"):
            path = Path(self.cli("new", kind, kind).strip())
            path.write_text(
                path.read_text()
                .replace("draft: true", "draft: false")
                .replace("publish: false", "publish: true")
                .replace("tags: []", 'tags: ["FPGA"]')
                + kind
            )
        asset = self.website / "Assets" / "A & B.png"
        subprocess.run(
            [shutil.which("magick") or "convert", "-size", "40x20", "xc:teal", asset], check=True
        )
        (asset.parent / "unused.png").write_bytes(b"UNUSED")
        (asset.parent / "test.pdf").write_bytes(b"%PDF-1.4\n%%EOF")
        self.blog.write_text(self.approved + "![[A & B.png]]")
        self.cli("sync", ok=False)
        text = self.approved.replace("assets: []", 'assets: ["A & B.png", "test.pdf"]')
        text += """[[Projects/uart#Technical architecture|UART]] ![[A & B.png|plot]] [[test.pdf]]

[project](../Projects/uart.md)

```c
int x = 1; // [[ignored]]
```
"""
        if os.environ.get("SITE_MATHJAX"):
            text += "\n$E=mc^2$\n\n$$x_i^2$$"
        self.blog.write_text(text)
        self.cli("sync", "--dry-run")
        self.assertFalse((self.site / "entries/index.html").exists())
        self.cli("sync")
        entry = self.site / "entries/logic-timing/index.html"
        home = BeautifulSoup((self.site / "index.html").read_text(), "html.parser")
        self.assertTrue(home.select_one('#projects a[href="/entries/uart/"]'))
        self.assertTrue(home.select_one('#bookmarks a[href="/entries/resource/"]'))
        for slug in ("log", "note", "update", "logic-timing"):
            self.assertTrue(home.select_one(f'#larp a[href="/entries/{slug}/"]'))
        self.assertIn("Tag — FPGA", (self.site / "entries/index.html").read_text())
        self.assertNotIn(
            "Mistakes and lessons", (self.site / "entries/uart/index.html").read_text()
        )
        page = BeautifulSoup(entry.read_text(), "html.parser")
        self.assertTrue(page.select_one('a[href="/entries/uart/#technical-architecture"]'))
        self.assertTrue(page.select_one('img[alt="plot"]'))
        self.assertTrue(page.select_one("code font"))
        if os.environ.get("SITE_MATHJAX"):
            self.assertEqual(len(page.select(".equation")), 2)
            self.assertTrue((self.site / "entries/math/tex-chtml-full.js").is_file())
        self.assertEqual(len(list((self.site / "entries/assets").iterdir())), 2)
        self.assertIn("current", self.cli("sync"))
        self.cli("check", "--static")
        self.assertEqual(self.blog.read_text(), text)
        self.blog.write_text(text + "\n\nUpdated.")
        self.cli("sync")
        self.assertIn("Updated.", entry.read_text())
        duplicate = self.blog.parent / "copy.md"
        duplicate.write_text(text)
        self.cli("sync", ok=False)
        duplicate.unlink()
        self.blog.write_text("private")
        self.cli("sync", ok=False, answers="no\n")
        self.assertTrue(entry.exists())
        self.cli("sync", answers="REMOVE\n")
        self.assertFalse(entry.exists())
        self.cli("check", "--static")

    def test_editor_publish(self):
        self.git("init", "-b", "main")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "fixture")
        self.git(
            "remote",
            "add",
            "origin",
            "https://github.com/okishant1608/okishant1608.github.io.git",
        )
        self.git("add", ".")
        self.git("commit", "-m", "baseline")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.blog.write_text(self.approved + "Hello.")
        app = editor.Editor(self.site, self.website)
        with (
            contextlib.chdir(self.site),
            mock.patch.dict(os.environ, self.env),
            mock.patch.object(
                editor, "cli", runpy.run_path(str(self.site / "cave-publish"))
            ),
        ):
            self.git("switch", "-qc", "feature")
            with self.assertRaisesRegex(ValueError, "feature"):
                app.action({"action": "review"})
            self.git("switch", "-q", "main")
            review = app.action({"action": "review"})
            self.assertIn("index.html", review["paths"])
            self.assertEqual(self.git("log", "-1", "--format=%s"), "baseline")
            self.blog.write_text(self.approved + "Updated.")
            with self.assertRaisesRegex(ValueError, "review changed"):
                app.action({"action": "commit", "token": review["token"]})
            review = app.action({"action": "review"})
            pending = app.action({"action": "commit", "token": review["token"]})
            self.assertEqual(pending["commit"], self.git("rev-parse", "HEAD"))
            self.assertNotEqual(pending["commit"], self.git("rev-parse", "origin/main"))
            push = {
                "action": "push",
                "commit": pending["commit"],
                "token": pending["token"],
            }
            with self.assertRaises(ValueError):
                app.action({**push, "token": review["token"]})
            run = subprocess.run
            sent = []

            def simulate(args, **kwargs):
                if args[:2] == ["git", "push"]:
                    sent.append(args)
                    return subprocess.CompletedProcess(args, 1 if len(sent) == 1 else 0)
                return run(args, **kwargs)

            with mock.patch.object(subprocess, "run", simulate):
                with self.assertRaisesRegex(ValueError, "Push failed"):
                    app.action(push)
                self.assertEqual(app.action({"action": "review"}), pending)
                self.assertEqual(app.action(push)["pushed"], pending["commit"])
                self.assertEqual(
                    sent[-1],
                    ["git", "push", "origin", pending["commit"] + ":refs/heads/main"],
                )
                with self.assertRaises(ValueError):
                    app.action(push)
            self.git("update-ref", "refs/remotes/origin/main", "HEAD")
            self.blog.write_text(
                self.approved.replace("publish: true", "publish: false")
            )
            review = app.action({"action": "review"})
            self.assertTrue(review["removals"])
            with self.assertRaisesRegex(ValueError, "removals"):
                app.action({"action": "commit", "token": review["token"]})

    def test_publish(self):
        self.git("init", "-b", "main")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "fixture")
        self.git(
            "remote", "add", "origin", "https://github.com/okishant1608/okishant1608.github.io.git"
        )
        self.git("add", ".")
        self.git("commit", "-m", "baseline")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.blog.write_text(self.approved + "Hello.")
        (self.site / "private.txt").write_text("private")
        self.cli("publish", answers="no\n", ok=False)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "baseline")
        self.cli("sync")
        self.assertIn("PUSH", self.cli("publish", answers="COMMIT\nno\n", ok=False))
        self.assertEqual(self.git("status", "--short"), "?? private.txt")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        home = self.site / "index.html"
        home.write_text(home.read_text().replace("hello,", "hi,"))
        self.assertIn("--site", self.cli("publish", ok=False))
        self.assertIn(
            "PUSH", self.cli("publish", "--site", "index.html", answers="COMMIT\nno\n", ok=False)
        )
        self.assertEqual(self.git("status", "--short"), "?? private.txt")


if __name__ == "__main__":
    unittest.main()
