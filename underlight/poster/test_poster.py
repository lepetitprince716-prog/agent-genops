from __future__ import annotations

import os
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from underlight.poster import browser
from underlight.poster import (
    LAYOUTS, BrowserNotFound, FontsMissing, RenderError, RenderTimeout, catalogue, find_browser,
    missing_characters, render, render_pdf, set_type,
)

LONG = "关于我在末班电车上捡到一只会说人话的狐狸并且被迫与它同居这件事"
WORDS = {"title": "夜行列车", "line": "末班车之后，城市才开始说话", "date": "5月16日",
         "place": "上海 西岸", "credit": "青木遥"}
BOX = 0.8


def block_font(characters: str) -> bytes:
    """A TrueType font that draws every character as the same solid square."""
    codes = sorted({ord(char) for char in characters} - {32})
    square = struct.pack(">5h", 1, 100, -100, 900, 700) + struct.pack(">HH", 3, 0) + bytes([1] * 4)
    square += struct.pack(">8h", 100, 800, 0, -800, -100, 0, 800, 0)
    groups = struct.pack(">III", 32, 32, 2) + b"".join(struct.pack(">III", code, code, 1) for code in codes)
    cmap = struct.pack(">HHHHI", 0, 1, 3, 10, 12)
    cmap += struct.pack(">HHIII", 12, 0, 16 + len(groups), 0, len(groups) // 12) + groups
    name = "Block".encode("utf-16-be")
    records = b"".join(struct.pack(">6H", 3, 1, 0x409, key, len(name), 0) for key in (1, 2, 4, 6))
    tables = {
        b"OS/2": struct.pack(">HhHHH", 4, 1000, 400, 5, 0) + struct.pack(">11h", *[500] * 10, 0) + bytes(10)
        + struct.pack(">4I", 1, 0, 0, 0) + b"NONE" + struct.pack(">HHH", 64, 32, 0xFFFF)
        + struct.pack(">hhhHH", 800, -200, 0, 900, 200) + struct.pack(">II", 1, 0)
        + struct.pack(">hhHHH", 500, 700, 0, 32, 1),
        b"cmap": cmap,
        b"glyf": square,
        b"head": struct.pack(">IIIIHHQQhhhhHHhhh", 0x10000, 0x10000, 0, 0x5F0F3CF5, 3, 1000, 0, 0,
                             100, -100, 900, 700, 0, 8, 2, 1, 0),
        b"hhea": struct.pack(">Ihhh", 0x10000, 800, -200, 0) + struct.pack(">Hhhh", 1000, 100, 100, 900)
        + struct.pack(">hhh4hh", 1, 0, 0, 0, 0, 0, 0, 0) + struct.pack(">H", 3),
        b"hmtx": struct.pack(">HhHhHh", 1000, 100, 1000, 100, 300, 0),
        b"loca": struct.pack(">4I", 0, len(square), len(square) * 2, len(square) * 2),
        b"maxp": struct.pack(">IH13H", 0x10000, 3, 4, 1, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0),
        b"name": struct.pack(">HHH", 0, 4, 6 + len(records)) + records + name,
        b"post": struct.pack(">IIhhIIIII", 0x30000, 0, 0, 0, 0, 0, 0, 0, 0),
    }
    tables[b"glyf"] = square * 2
    head = struct.pack(">IHHHH", 0x10000, len(tables), 128, 3, len(tables) * 16 - 128)
    offset, body = 12 + 16 * len(tables), b""
    for tag, data in sorted(tables.items()):
        padded = data + bytes(-len(data) % 4)
        check = sum(struct.unpack(f">{len(padded) // 4}I", padded)) & 0xFFFFFFFF
        head += struct.pack(">4sIII", tag, check, offset + len(body), len(data))
        body += padded
    return head + body


def browsers_using(folder: Path) -> int:
    script = (
        "@(Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and "
        f"$_.CommandLine -like '*{folder.name}*' -and $_.Name -match 'msedge|chrome' }}).Count"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, check=True
    )
    return int(result.stdout)


def within(seconds: float, done) -> bool:
    end = time.monotonic() + seconds
    while not done():
        if time.monotonic() > end:
            return False
        time.sleep(0.2)
    return True


@unittest.skipUnless(os.name == "nt", "the browser is driven the Windows way")
class PosterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        holder = tempfile.TemporaryDirectory(prefix="海报 测试 ", ignore_cleanup_errors=True)
        cls.addClassCleanup(holder.cleanup)
        cls.work = Path(holder.name)
        cls.fonts = cls.work / "字体 fonts"
        cls.fonts.mkdir()
        text = LONG + "".join(WORDS.values()) + "<>&\"'/{}=()" + "".join(map(chr, range(48, 123)))
        for file in ("SourceHanSansSC-Heavy.otf", "ChillGSans_Medium.otf"):
            (cls.fonts / file).write_bytes(block_font(text))

    def draw(self, html: str, width: int, height: int, **options) -> np.ndarray:
        return render(html, width, height, work_dir=self.work, **options)

    def set(self, picture: np.ndarray, layout: str, words: dict, **options):
        return set_type(picture, layout, words, self.fonts, work_dir=self.work, **options)

    def test_transparent_layer_has_exact_size_and_colour(self) -> None:
        html = "<style>body{margin:0}div{width:50px;height:20px;background:rgba(255,0,0,.5)}</style><div></div>"
        layer = self.draw(html, 90, 61)
        self.assertEqual((layer.shape, layer.dtype), ((61, 90, 4), np.float32))
        np.testing.assert_allclose(layer[10, 25], [1, 0, 0, 0.5], atol=0.01)
        self.assertEqual(layer[20:].max(), 0)
        self.assertEqual(self.draw(html, 90, 61, scale=1.5).shape, (92, 135, 4))
        self.assertEqual(self.draw(html, 90, 61, transparent=False)[..., 3].min(), 1)

    def test_assets_load_and_nothing_else_does(self) -> None:
        with socket.create_server(("127.0.0.1", 0)) as server:
            visits: list[int] = []

            def listen() -> None:
                while True:
                    try:
                        connection = server.accept()[0]
                    except OSError:
                        return
                    visits.append(1)
                    connection.close()

            threading.Thread(target=listen, daemon=True).start()
            port = server.getsockname()[1]
            secret = self.work / "secret.css"
            secret.write_text("body{background:#0f0}")
            html = f"""<link rel=stylesheet href="http://127.0.0.1:{port}/a.css">
              <link rel=stylesheet href="{secret.as_uri()}">
              <link rel=stylesheet href="style/ok.css">
              <img src="http://localhost:{port}/b.png"><iframe style="width:1px;height:1px" src="http://127.0.0.1:{port}/c"></iframe>
              <script>
              const tries = [fetch("http://127.0.0.1:{port}/d"), new Promise((r, j) => {{
                const s = new WebSocket("ws://127.0.0.1:{port}/e"); s.onerror = j; s.onopen = r; }})];
              window.pageReady = Promise.allSettled(tries).then(all => {{
                if (all.some(x => x.status === "fulfilled")) document.body.style.background = "#f00"; }});
              </script>"""
            page = self.draw(html, 60, 40, transparent=False, assets={"style/ok.css": b"body{background:#00f}"})
            np.testing.assert_allclose(page[38, 58, :3], [0, 0, 1], atol=0.01)
            self.assertEqual(visits, [])

    def test_timeout_leaves_no_browser_and_no_profile(self) -> None:
        folder = self.work / f"profile-{os.getpid()}"
        started = time.monotonic()
        with self.assertRaisesRegex(RenderTimeout, "4 seconds"):
            render("<script>while(true){}</script>", 50, 50, work_dir=folder, timeout=4)
        self.assertLess(time.monotonic() - started, 60)
        self.assertTrue(within(60, lambda: browsers_using(folder) == 0 and not list(folder.iterdir())))

    def test_a_browser_that_is_slow_to_go_does_not_hold_up_the_finished_page(self) -> None:
        folder, gone, really = self.work / f"slow-{os.getpid()}", threading.Event(), subprocess.Popen.wait

        def wait(process: subprocess.Popen, timeout: float | None = None) -> int:
            if folder.name in str(process.args):
                gone.wait()
            return really(process, timeout)

        with mock.patch.object(subprocess.Popen, "wait", wait), mock.patch.object(browser, "_PATIENCE", 0.2):
            page = render("<style>body{background:#00f}</style>", 20, 10, work_dir=folder, transparent=False)
            np.testing.assert_allclose(page[5, 10, :3], [0, 0, 1], atol=0.01)
            self.assertEqual(len(list(folder.iterdir())), 1)
            gone.set()
            self.assertTrue(within(60, lambda: not list(folder.iterdir())))

    def test_script_error_is_reported_and_browser_closed(self) -> None:
        folder = self.work / f"error-{os.getpid()}"
        with self.assertRaisesRegex(RenderError, "broken page"):
            render("<script>window.pageReady=Promise.reject(Error('broken page'))</script>", 50, 50, work_dir=folder)
        self.assertTrue(within(60, lambda: browsers_using(folder) == 0))

    def test_missing_browser_is_explained(self) -> None:
        with mock.patch.dict(os.environ, {"PROGRAMFILES": "Z:/", "PROGRAMFILES(X86)": "Z:/", "LOCALAPPDATA": "Z:/"}):
            with self.assertRaisesRegex(BrowserNotFound, "Edge or Google Chrome is needed"):
                find_browser()
        with self.assertRaisesRegex(BrowserNotFound, "no browser at"):
            self.draw("", 10, 10, browser="Z:/none.exe")

    def test_pdf_has_the_paper_size_and_text(self) -> None:
        path = render_pdf("<p style='font:40px Arial'>Vector</p>", 210, 148, self.work / "单页 a5.pdf", work_dir=self.work)
        data = path.read_bytes()
        self.assertTrue(data.startswith(b"%PDF"))
        width, height = map(float, data.split(b"/MediaBox [0 0 ")[1].split(b"]")[0].split())
        self.assertAlmostEqual(width, 595.3, delta=1)
        self.assertAlmostEqual(height, 419.5, delta=1)
        self.assertIn(b"/Font", data)
        self.assertNotIn(b"/Subtype /Image", data)

    def test_words_are_text_not_markup(self) -> None:
        words = {"title": "<b>A</b>{{line}}", "line": "</script><script>document.body.innerHTML=''</script>"}
        result = self.set(np.ones((300, 300, 3), np.float32), "event", words)
        self.assertIn("&lt;b&gt;A&lt;/b&gt;{{line}}", result.html)
        self.assertNotIn("<script>document.body", result.html)
        self.assertEqual({block.word for block in result.blocks}, {"title", "line"})

    def test_every_layout_keeps_the_picture_and_the_face(self) -> None:
        rng = np.random.default_rng(2)
        for layout in LAYOUTS:
            for shape in ((640, 480), (480, 720)):
                with self.subTest(layout=layout, shape=shape):
                    picture = np.full((*shape, 3), (0.1, 0.16, 0.3), np.float32)
                    picture += rng.uniform(0, 0.04, picture.shape).astype(np.float32)
                    x, y = shape[1] * 0.42, shape[0] * 0.3
                    focus = (x, y, x + 80, y + 90)
                    result = self.set(picture, layout, WORDS, focus=focus)
                    self.assertEqual(result.text_layer.shape, (*result.merged.shape[:2], 4))
                    left, top, right, bottom = result.picture_box
                    inside = result.merged[top:bottom, left:right]
                    untouched = result.text_layer[top:bottom, left:right, 3] == 0
                    np.testing.assert_array_equal(inside[untouched], picture[untouched])
                    self.assertGreater(result.text_layer[..., 3].mean(), 0.004)
                    face = result.text_layer[int(y) : int(y) + 90, left + int(x) : left + int(x) + 80, 3]
                    self.assertEqual(face.max(), 0)
                    self.assertEqual({block.word for block in result.blocks}, set(WORDS))
                    expected = ("Without a character mask the title lies over the figure.",) if layout == "behind" else ()
                    self.assertEqual(result.notes, expected)

    def test_lettering_turns_light_or_dark(self) -> None:
        for tone, expected in ((0.05, True), (0.95, False)):
            picture = np.full((320, 260, 3), tone, np.float32)
            for layout in ("vertical", "behind"):
                result = self.set(picture, layout, {"title": "夜行"})
                ink = result.text_layer[result.text_layer[..., 3] == 1][:, :3].mean()
                self.assertEqual(ink > 0.5, expected)

    def test_long_titles_are_whole(self) -> None:
        for layout in LAYOUTS:
            for shape in ((640, 480), (480, 640)):
                with self.subTest(layout=layout, shape=shape):
                    result = self.set(np.ones((*shape, 3), np.float32), layout, {"title": LONG})
                    small = 0.68 if layout == "cover" else 1
                    connectives = sum(char in "的与" for char in LONG)
                    full = (result.blocks[0].font_px * BOX) ** 2
                    ink = result.text_layer[..., 3].sum() / full
                    self.assertGreater(ink, (len(LONG) - connectives + connectives * small**2) * 0.97)
                    self.assertLess(ink, len(LONG) * 1.03)
                    self.assertEqual(result.text_layer[[0, -1], :, 3].max(), 0)
                    self.assertEqual(result.text_layer[:, [0, -1], 3].max(), 0)

    def test_title_goes_behind_the_character(self) -> None:
        picture = np.ones((480, 480, 3), np.float32)
        character = np.zeros((480, 480), np.float32)
        character[120:, 200:290] = 1
        result = self.set(picture, "behind", {"title": "狐狸"}, character=character)
        left, top, right, bottom = map(int, result.blocks[0].box)
        self.assertLess(left, 200)
        self.assertGreater(right, 290)
        self.assertEqual(result.text_layer[130:, 205:285, 3].max(), 0)
        self.assertGreater(result.text_layer[..., 3].max(), 0.99)
        bare = self.set(picture, "behind", {"title": "狐狸"})
        self.assertIn("Without a character mask", " ".join(bare.notes))

    def test_font_problems_are_explained(self) -> None:
        font = self.fonts / "SourceHanSansSC-Heavy.otf"
        self.assertEqual(missing_characters(font, "夜龘行龘 "), "龘")
        picture = np.ones((200, 200, 3), np.float32)
        self.assertIn("cannot draw 龘", " ".join(self.set(picture, "event", {"title": "夜龘"}).notes))
        empty = self.work / "empty"
        empty.mkdir()
        with self.assertRaisesRegex(FontsMissing, "Download it from https://"):
            set_type(picture, "cover", {"title": "夜"}, empty)

    def test_bad_input_is_refused(self) -> None:
        picture = np.ones((200, 200, 3), np.float32)
        for bad in (
            lambda: self.set((picture * 255).astype(np.uint8), "cover", {"title": "夜"}),
            lambda: self.set(picture, "banner", {"title": "夜"}),
            lambda: self.set(picture, "cover", {"title": " "}),
            lambda: self.set(picture, "cover", {"title": "夜", "headline": "x"}),
            lambda: self.set(picture, "cover", {"title": "夜"}, focus=(10, 10, 400, 50)),
            lambda: self.set(picture, "cover", {"title": "夜"}, character=np.ones((9, 9), np.float32)),
            lambda: self.draw("", 0, 10),
            lambda: self.draw("", 10, 10, assets={"../x": b""}),
        ):
            with self.assertRaises(ValueError):
                bad()

    def test_catalogue_is_complete(self) -> None:
        fonts = catalogue()
        self.assertTrue(8 <= len(fonts) <= 10)
        for font in fonts:
            self.assertRegex(font.sha256, "^[0-9a-f]{64}$")
            self.assertTrue(font.download_url.startswith("https://github.com/"))
        for layout in LAYOUTS:
            for role in ("title", "text"):
                self.assertTrue(any(role in font.layouts.get(layout, {}) for font in fonts))


if __name__ == "__main__":
    unittest.main()
