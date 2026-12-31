"""Exercise editor requests without opening sockets or reading personal notes."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import content
import editor


class Dashboard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        site = Path(tmp.name)
        (site / "fonts").symlink_to(editor.cli["ROOT"] / "fonts")
        self.index = site / "index.html"
        self.original = (editor.cli["ROOT"] / "index.html").read_bytes()
        self.index.write_bytes(self.original)
        self.root = site / "Website"
        content.setup(self.root)
        self.app = editor.Editor(site, self.root)
        self.entry = {
            "action": "save",
            "kind": "project",
            "id": "",
            "title": "LED timer",
            "body": "## First run\n\nTest **passed**.",
            "description": "Demo",
            "date": "2026-12-01",
            "tags": "logic, digital",
            "status": "testing",
            "repository": "",
            "draft": True,
        }

    def test_rooms(self):
        for name in editor.ROOMS:
            state = self.app.state()
            fields = state["rooms"][name]
            self.assertEqual(
                editor.room(self.original.decode(), name, fields),
                self.original.decode(),
            )
            fields["Heading"] = "Testing <b> & café"
            if name == "bookmarks":
                fields["work"].append(["https://example.com/", "A & B", "Read this"])
            if name == "listening to":
                fields["Spotify link"] = (
                    "https://open.spotify.com/track/3WZZF72ihlKPZBS4zSsNHl?si=1"
                )
            request = {
                "room": name,
                "fields": fields,
                "version": state["version"],
                "action": "preview",
            }
            self.app.action(request)
            self.assertEqual(self.index.read_bytes(), self.original)
            self.assertIn(b"&lt;b&gt;", self.app.preview["index.html"])
            request["action"] = "save"
            saved = self.app.action(request)["rooms"][name]
            self.assertEqual(saved["Heading"], fields["Heading"])
            if name == "listening to":
                self.assertIn("/embed/track/", saved["Spotify link"])
            if name == "bookmarks":
                self.assertEqual(saved["work"], fields["work"])
            with self.assertRaises(ValueError):
                self.app.action(request)
            self.app.action({"action": "undo"})
            self.assertEqual(self.index.read_bytes(), self.original)

    def test_draft_and_build(self):
        state = self.app.action(self.entry)
        key = state["savedId"]
        self.assertTrue(state["notes"][key]["draft"])
        self.assertEqual(content.collect(self.root)[0], {})
        req = {
            **self.entry,
            "id": key,
            "version": state["notes"][key]["version"],
            "draft": False,
        }
        self.app.action({**req, "action": "preview"})
        self.assertIn(
            b"<strong>passed</strong>", self.app.preview["entries/led-timer/index.html"]
        )
        self.assertIn(b"LED timer", self.app.preview["index.html"])
        self.assertEqual(content.collect(self.root)[0], {})
        self.app.action(req)
        self.assertIn("led-timer", content.collect(self.root)[0])
        ready = self.app.state()
        self.app.action(
            {
                "action": "preview",
                "room": "projects",
                "fields": ready["rooms"]["projects"],
                "version": ready["version"],
            }
        )
        self.assertIn(b"LED timer", self.app.preview["index.html"])
        with self.assertRaises(ValueError):
            self.app.action(req)
        self.app.action({"action": "undo"})
        self.assertTrue(self.app.state()["notes"][key]["draft"])

    def test_rejections(self):
        with self.assertRaises(ValueError):
            editor.spotify("https://example.com/track/123")
        data = self.app.state()["rooms"]["bookmarks"]
        data["fun"].append(["javascript:void(0)", "x", ""])
        with self.assertRaises(ValueError):
            editor.room(self.original.decode(), "bookmarks", data)
        with self.assertRaises(ValueError):
            self.app.action({**self.entry, "draft": False, "body": "[[Missing note]]"})
        self.assertFalse(list(self.root.glob("Projects/*.md")))

    def test_image(self):
        image = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        name = self.app.action({"action": "upload", "data": image})["name"]
        req = {
            **self.entry,
            "action": "preview",
            "assets": [name],
            "body": f"![[Assets/{name}]]",
        }
        self.app.action(req)
        self.assertIn(
            b"/entries/assets/", self.app.preview["entries/led-timer/index.html"]
        )

    def test_http(self):
        host = "127.0.0.1:8123"
        server = SimpleNamespace(host=host, editor=self.app)

        def call(route, data=None, origin="http://" + host):
            body = json.dumps(data).encode() if data else b""
            method = "POST" if data else "GET"
            header = (
                f"{method} {route} HTTP/1.0\r\nHost: {host}\r\nOrigin: {origin}\r\n"
                f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
            )
            wire = io.BytesIO()
            request = SimpleNamespace(
                makefile=lambda *args: io.BytesIO(header.encode() + body),
                sendall=wire.write,
            )
            editor.Handler(request, ("127.0.0.1", 1234), server)
            return wire.getvalue()

        for path in ["/", "/editor.css", "/editor.js", "/fonts/IMFellEnglish.ttf"]:
            self.assertIn(b"200 OK", call(path))
        self.assertIn(
            b"403 Forbidden", call("/api", {"action": "state"}, "https://example.com")
        )
        self.assertIn(b"who is ishant", call("/api", {"action": "state"}))
        self.assertIn(b"404 Not Found", call("/_tools/editor.py"))
        self.assertIn(b"savedId", call("/api", self.entry))


if __name__ == "__main__":
    unittest.main()
