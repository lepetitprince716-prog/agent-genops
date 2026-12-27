from __future__ import annotations

import hashlib
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from itertools import product
from pathlib import Path
from unittest import mock

import numpy as np

from underlight.hub.places import ForNow
from underlight.poster import BrowserNotFound, Face, RenderError, RenderTimeout, browser, faces, find_browser, laid, letters, letters_of, missing_letters, propose, propose_for, read_scene, render, render_pdf, reword, speaking, voices

def _is_here() -> bool:
    try:
        return find_browser().is_file()
    except BrowserNotFound:
        return False


NEEDS_A_BROWSER = unittest.skipUnless(os.name == "nt" or _is_here(), "no Edge or Chrome on this computer")
CONCERT = "title: Night Concert\nline: Three trumpets and a piano\nwhen: Friday, 8 pm\nwhere: Kulturhaus"
CHINESE = "title: 夜行列车\nline: 末班车之后，城市才开始说话\nwhen: 5月16日 19:30\nwhere: 上海西岸"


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
    if os.name != "nt":
        done = subprocess.run(["pgrep", "-f", "-c", folder.name], capture_output=True, text=True)
        return int(done.stdout)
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


@NEEDS_A_BROWSER
class PosterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        holder = ForNow(prefix="海报 测试 ")
        cls.addClassCleanup(holder.cleanup)
        cls.addClassCleanup(browser.finish_clearing, 30)
        cls.work = Path(holder.name)

    def draw(self, html: str, width: int, height: int, **options) -> np.ndarray:
        return render(html, width, height, work_dir=self.work, **options)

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

    def test_a_browser_that_hangs_at_its_start_is_replaced_by_another_one(self) -> None:
        folder, really, opened = self.work / f"hangs-{os.getpid()}", browser.Page.open, []

        def hangs_once(page: browser.Page, viewport: browser.Viewport) -> None:
            opened.append(page)
            while len(opened) == 1:
                page._receive()
            really(page, viewport)

        with mock.patch.object(browser.Page, "open", hangs_once), mock.patch.object(browser, "_PATIENCE", 1):
            page = render("<style>body{background:#00f}</style>", 20, 10, work_dir=folder, transparent=False)
        np.testing.assert_allclose(page[5, 10, :3], [0, 0, 1], atol=0.01)
        self.assertEqual(len(opened), 2)
        self.assertTrue(within(60, lambda: browsers_using(folder) == 0 and not list(folder.iterdir())))

    def test_a_browser_that_is_slow_to_go_does_not_hold_up_the_finished_page(self) -> None:
        folder, gone, really = self.work / f"slow-{os.getpid()}", threading.Event(), subprocess.Popen.wait

        def wait(process: subprocess.Popen, timeout: float | None = None) -> int:
            if folder.name in str(process.args):
                gone.wait()
            return really(process, timeout)

        with mock.patch.object(subprocess.Popen, "wait", wait):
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

    def test_pages_out_of_one_browser_never_find_the_files_of_the_page_before(self) -> None:
        colour = lambda page: [round(float(share)) for share in page[5, 10, :3]]
        page = '<link rel=stylesheet href="style.css">'
        blue, green = ({"style.css": b"body{background:%b}" % paint} for paint in (b"#00f", b"#0f0"))
        with mock.patch.object(browser, "_started", wraps=browser._started) as started, browser.one_browser(self.work):
            self.assertEqual(colour(self.draw(page, 20, 10, assets=blue)), [0, 0, 1])
            self.assertEqual(colour(self.draw(page, 20, 10, assets=green)), [0, 1, 0])
            self.assertEqual(self.draw(page, 20, 10)[..., 3].max(), 0, "a page without files finds none")
            self.assertEqual(started.call_count, 1)
            with browser.open_page(page, browser.Viewport(20, 10), assets=blue, work_dir=self.work, browser=None, timeout=60):
                self.assertEqual(colour(self.draw(page, 20, 10, assets=green)), [0, 1, 0])
            self.assertEqual(started.call_count, 2, "a page beside an open one gets a browser of its own")

    def test_after_a_page_that_fails_or_hangs_the_next_one_gets_another_browser(self) -> None:
        folder, tried, page_of = self.work / f"shared-{os.getpid()}", [], browser._Browser.page

        def page(one: browser._Browser, *given):
            tried.append(one)
            return page_of(one, *given)

        def blue() -> None:
            np.testing.assert_allclose(render("<style>body{background:#00f}</style>", 20, 10, work_dir=folder, transparent=False)[5, 10, :3], [0, 0, 1], atol=0.01)

        with mock.patch.object(browser._Browser, "page", page), browser.one_browser(folder):
            for html, error, seconds in (("<script>window.pageReady=Promise.reject(Error('broken page'))</script>", RenderError, 90), ("<script>window.pageReady=new Promise(()=>{})</script>", RenderTimeout, 4)):
                with self.assertRaises(error):
                    render(html, 20, 10, work_dir=folder, timeout=seconds)
            blue()
            self.assertEqual(len({id(one) for one in tried}), len(tried), "a browser in which something went wrong is used again")
            before = len(tried)
            blue()
            self.assertIs(tried[before], tried[before - 1], "a page that went well leaves its browser to the next one")
        self.assertTrue(within(60, lambda: browsers_using(folder) == 0 and not list(folder.iterdir())))

    def test_missing_browser_is_explained(self) -> None:
        with mock.patch.dict(os.environ, {"PROGRAMFILES": "Z:/", "PROGRAMFILES(X86)": "Z:/", "LOCALAPPDATA": "Z:/", "PATH": "", "UNDERLIGHT_BROWSER": ""}):
            with self.assertRaisesRegex(BrowserNotFound, "Edge or Google Chrome is needed"):
                find_browser()
        with self.assertRaisesRegex(BrowserNotFound, "no browser at"):
            self.draw("", 10, 10, browser="Z:/none.exe")

    def test_bad_input_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            self.draw("", 0, 10)
        with self.assertRaises(ValueError):
            self.draw("", 10, 10, assets={"../x": b""})

    def test_pdf_has_the_paper_size_and_text(self) -> None:
        path = render_pdf("<p style='font:40px Arial'>Vector</p>", 210, 148, self.work / "单页 a5.pdf", work_dir=self.work)
        data = path.read_bytes()
        self.assertTrue(data.startswith(b"%PDF"))
        width, height = map(float, data.split(b"/MediaBox [0 0 ")[1].split(b"]")[0].split())
        self.assertAlmostEqual(width, 595.3, delta=1)
        self.assertAlmostEqual(height, 419.5, delta=1)
        self.assertIn(b"/Font", data)
        self.assertNotIn(b"/Subtype /Image", data)


def hold_a_browser(case: type[unittest.TestCase], folder: Path) -> None:
    """For tests about posters and not about browsers: to start one takes a second here, and three on a busy computer."""
    held = browser.one_browser(folder)
    held.__enter__()
    case.addClassCleanup(held.__exit__, None, None, None)


def poster_picture(height: int, width: int, ground=(0.1, 0.16, 0.3)) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """An even ground with one orange figure right of the middle."""
    picture = np.full((height, width, 3), ground, np.float32) + np.random.default_rng(2).uniform(0, 0.03, (height, width, 3)).astype(np.float32)
    box = int(width * 0.55), int(height * 0.45), int(width * 0.8), int(height * 0.8)
    picture[box[1]:box[3], box[0]:box[2]] = (0.9, 0.5, 0.2)
    return picture, box


@NEEDS_A_BROWSER
class LetteringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        holder = ForNow(prefix="海报 字 ")
        cls.addClassCleanup(holder.cleanup)
        cls.addClassCleanup(browser.finish_clearing, 30)
        cls.work = Path(holder.name)
        hold_a_browser(cls, cls.work)
        cls.fonts = cls.work / "fonts"
        cls.fonts.mkdir()
        letters = block_font("".join(map(chr, range(33, 127))) + CHINESE.replace("\n", "") + "雪夜電車臺北虎の町工場눈오는밤월일서울国한补袜日周六三点起请自带梯子退潮写给小行星的信两幕剧老码头场")
        for face in faces():
            (cls.fonts / face.file).write_bytes(letters)
        for name, instead in (("path", lambda face, folder: folder / face.file), ("ready", lambda face, folder: (folder / face.file).is_file())):
            patch = mock.patch.object(Face, name, instead)
            patch.start()
            cls.addClassCleanup(patch.stop)

    def propose(self, picture: np.ndarray, words: str, **options):
        return propose(picture, words, self.fonts, work_dir=self.work, **options)

    def set(self, picture: np.ndarray, composition, **options):
        return letters(composition, self.fonts, picture.shape[1] / 1000, work_dir=self.work, **options)

    def set_all(self, picture: np.ndarray, compositions, **options):
        return zip(compositions, letters_of(compositions, self.fonts, picture.shape[1] / 1000, work_dir=self.work, **options))

    def test_three_proposals_say_everything_and_leave_the_figure_alone(self) -> None:
        for height, width in ((720, 480), (480, 720)):
            picture, (left, top, right, bottom) = poster_picture(height, width)
            found = self.propose(picture, CONCERT)
            self.assertEqual(len(found), 3)
            self.assertEqual(len({(one["look"], one["voice"]) for one in found}), 3)
            whole = np.rint(picture * 255).astype(np.uint8)
            for one, cut in self.set_all(picture, found):
                with self.subTest(look=one["look"], voice=one["voice"], shape=(height, width)):
                    self.assertEqual({block["role"] for block in one["blocks"]}, {"title", "line", "when", "where"})
                    self.assertEqual([piece.words for piece in cut if piece.role == "title"], ["Night Concert"])
                    result, bare = laid(whole, one, cut), laid(whole, one, [])
                    self.assertGreater((result != bare).any(-1).mean(), 0.01)
                    x, y = (round(side * width / 1000) for side in one["at"])
                    result, bare = (made[y:y + height, x:x + width] for made in (result, bare))
                    np.testing.assert_array_equal(bare, whole)
                    np.testing.assert_array_equal(result[top + 8:bottom - 8, left + 8:right - 8], whole[top + 8:bottom - 8, left + 8:right - 8])

    def test_without_fetched_typefaces_words_stand_in_one_of_this_computer(self) -> None:
        nowhere = self.work / "nothing"
        nowhere.mkdir()
        for voice in ("", "here", "loud"):
            found = propose(np.full((900, 600, 3), 0.6, np.float32), CONCERT, nowhere, voice=voice, work_dir=self.work)
            self.assertEqual(({one["voice"] for one in found}, bool(found)), ({"here"}, True), voice)
        title, *_ = letters(found[0], nowhere, 1.0, work_dir=self.work)
        self.assertGreater(title.cover.max(), 250)

    def test_other_words_leave_the_look_the_paper_and_the_colours(self) -> None:
        picture, _ = poster_picture(480, 720)
        for look in ("sheet", "wall", "gallery"):
            was = self.propose(picture, CONCERT, look=look, count=1)[0]
            was["paper"] = was["paper"] and "#4350a6"
            for words in (CONCERT.replace("Friday, 8 pm", "Saturday, 9 pm"), CONCERT.replace("Friday, 8 pm", "Saturday the 25th of September, in the evening, at half past nine"), CONCERT.rpartition("\n")[0], CONCERT + "\nby: Marlene"):
                with self.subTest(look=look, words=words):
                    made = reword(picture, was, words, self.fonts, work_dir=self.work)
                    self.assertEqual((made["look"], made["voice"], made["paper"]), (was["look"], was["voice"], was["paper"]))
                    self.assertEqual({block["role"]: block["words"] for block in made["blocks"]}, dict(line.split(": ", 1) for line in words.splitlines()))
            made = reword(picture, was, CONCERT.replace("Friday", "Sunday"), self.fonts, work_dir=self.work)
            kept = lambda one: [block for block in one["blocks"] if block["role"] != "when"]
            self.assertEqual(kept(made), kept(was), "every other line stands where it stood")

    def test_a_place_somebody_named_stays_clear(self) -> None:
        picture = np.full((600, 400, 3), 0.9, np.float32)
        for one in self.propose(picture, "title: Moon", keep_clear=[(0, 0, 1, 0.5)]):
            for piece in self.set(picture, one):
                left, top = (round(side * 0.4) for side in one["at"])
                rows, columns = np.nonzero(piece.cover)
                rows, columns = rows + piece.y - top, columns + piece.x - left
                self.assertFalse(((rows >= 0) & (rows < 300 - 2) & (columns >= 0) & (columns < 400)).any(), one["look"])

    def test_letters_are_drawn_anew_at_every_size(self) -> None:
        picture, _ = poster_picture(600, 400)
        one = self.propose(picture, "title: Moon", look="open", count=1)[0]
        small, large = self.set(picture, one)[0], letters(one, self.fonts, 3.2, work_dir=self.work)[0]
        self.assertAlmostEqual(large.cover.shape[1] / small.cover.shape[1], 8, delta=0.3)
        between = lambda piece: ((piece.cover > 8) & (piece.cover < 247)).sum() / (piece.cover > 8).sum()
        self.assertLess(between(large), between(small) / 4)

    def test_a_script_uses_its_own_face_and_its_own_direction(self) -> None:
        picture, _ = poster_picture(720, 480)
        one = self.propose(picture, CHINESE, look="tower", count=1)[0]
        piece = self.set(picture, one)[0]
        title = one["blocks"][0]
        self.assertEqual((title["way"], "".join(row["text"] for row in title["rows"])), ("down", "夜行列车"))
        ink = (piece.cover > 200).sum() / ((title["rows"][0]["size"] * 0.48 * 0.8) ** 2)
        self.assertAlmostEqual(ink, 4, delta=0.2)

    def test_three_posters_in_chinese_japanese_and_korean_differ_and_a_time_is_never_torn(self) -> None:
        said = {"zh-Hans": ("写给小行星的信", "两幕剧", "12月24日 19:00"), "zh-Hant": ("寫給小行星的信", "兩幕劇", "12月24日 19:00"), "ja": ("真夜中のパン屋", "二幕の芝居", "12月24日 19:00"), "ko": ("등대지기의 밤", "2막 연극", "12월 24일 19:00")}
        for (language, (title, line, when)), (height, width) in product(said.items(), ((720, 480), (480, 720))):
            picture, _ = poster_picture(height, width)
            found = self.propose(picture, f"title: {title}\nline: {line}\nwhen: {when}", language=language)
            with self.subTest(language, shape=(height, width)):
                self.assertEqual(len({(one["look"], one["paper"]) for one in found}), 3)
                self.assertIn("gallery", {one["look"] for one in found})
                for one in found:
                    blocks = {block["role"]: block for block in one["blocks"]}
                    rows = [row["text"].strip() for row in blocks["title"]["rows"]]
                    self.assertEqual(len({row["size"] for row in blocks["title"]["rows"]}), 1)
                    self.assertGreater(min(map(len, rows)), 1)
                    self.assertTrue(language != "ko" or all(word in title.split() for row in rows for word in row.split()))
                    self.assertEqual(blocks["when"]["way"], "across")
                    self.assertIn([row["text"].strip() for row in blocks["when"]["rows"]], ([when], when.rsplit(" ", 1)))
                    unit = (one["canvas"][0] * one["canvas"][1]) ** 0.5 / 100
                    self.assertGreater(min(row["size"] for block in one["blocks"] for row in block["rows"]), 3.1 * unit)

    def test_a_date_alone_under_its_title_is_as_wide_as_the_title(self) -> None:
        picture, _ = poster_picture(480, 720)
        title, when = "补袜日", "周六三点起，请自带梯子"
        found = [one for one in self.propose(picture, f"title: {title}\nwhen: {when}", look="sheet", count=6) if one["at"] == [0, 0]]
        self.assertTrue(found)
        for one in found:
            large, small = (block["rows"][0]["size"] for block in one["blocks"])
            with self.subTest(voice=one["voice"]):
                self.assertAlmostEqual(small * len(when) / (large * len(title)), 1, delta=0.12)

    def test_a_title_alone_above_its_picture_begins_where_the_picture_begins_and_fills_the_paper(self) -> None:
        picture, _ = poster_picture(720, 480)
        for language, title in (("zh-Hans", "退潮"), ("ko", "눈오는 밤")):
            found = [one for one in self.propose(picture, f"title: {title}", language=language, look="sheet", count=6) if one["at"][0]]
            self.assertTrue(found)
            for one in found:
                [row, *_], margin = one["blocks"][0]["rows"], one["at"][0]
                with self.subTest(language, voice=one["voice"]):
                    self.assertAlmostEqual(row["x"], margin, delta=0.15 * row["size"])
                    self.assertGreater(row["size"] * len(row["text"]), 0.85 * (one["canvas"][0] - 2 * margin))

    def test_longer_words_never_leave_their_paper_for_the_picture(self) -> None:
        picture, _ = poster_picture(720, 480)
        for language, title, longer in (("ko", "등대지기의 밤", "등대지기의 밤 한밤의 빵집"), ("ja", "灯台守の夜", "灯台守の夜と真夜中のパン屋と雨の地図")):
            was = self.propose(picture, f"title: {title}\nwhen: 12월 24일 19:00" if language == "ko" else f"title: {title}\nwhen: 12月24日 19:00", language=language, look="spine", count=1)[0]
            made = reword(picture, was, f"title: {longer}\nwhen: {was['blocks'][1]['words']}", self.fonts, language=language, work_dir=self.work)
            with self.subTest(language):
                self.assertEqual(was["look"], "spine")
                if made["look"] == "spine":
                    self.assertGreater(min(row["x"] for row in made["blocks"][0]["rows"]), 1000)
                self.assertTrue(made["paper"])

    def test_a_weekday_stays_with_its_day_a_number_with_its_counter_and_every_comma_on_the_poster(self) -> None:
        picture, _ = poster_picture(720, 480)
        for language, title, line, when, halves in (
            ("zh-Hant", "2026，再見！", "一場給12個孩子的音樂會", "12月24日（星期四）19:00開演", ["12月24日（星期四）", "19:00開演"]),
            ("ko", "겨울아, 안녕!", "아이들을 위한, 작은 음악회", "12월 24일 (목) 19:00–21:30", ["12월 24일 (목)", "19:00–21:30"]),
        ):
            for look in ("spine", "sheet"):
                for one in self.propose(picture, f"title: {title}\nline: {line}\nwhen: {when}", language=language, look=look):
                    rows = {block["role"]: [row["text"].strip() for row in block["rows"]] for block in one["blocks"]}
                    with self.subTest(language, look=one["look"], voice=one["voice"]):
                        self.assertIn(rows["when"], ([when], halves))
                        self.assertEqual("".join(rows["line"]).replace(" ", ""), line.replace(" ", ""))
                        self.assertFalse([row for row in rows["line"] if row.endswith("12")])

    def test_a_chinese_title_hangs_beside_an_upright_picture_and_the_columns_begin_at_the_right(self) -> None:
        picture, _ = poster_picture(720, 480)
        one = self.propose(picture, "title: 写给小行星的信\nwhen: 12月24日 19:00", look="spine", count=1)[0]
        title = one["blocks"][0]
        self.assertEqual((one["look"], title["way"], [row["text"] for row in title["rows"]]), ("spine", "down", ["写给", "小行星的信"]))
        self.assertGreater(title["rows"][0]["x"], title["rows"][1]["x"])
        self.assertGreater(title["rows"][1]["x"], 1000)

    def test_a_chinese_title_hangs_or_runs_across_on_a_sheet_that_lies_and_never_on_its_side(self) -> None:
        picture, _ = poster_picture(600, 400)
        scene = read_scene(picture)
        words = {"title": "写给小行星的信", "line": "两幕剧", "when": "12月24日 19:00", "where": "老码头剧场", "by": ""}
        for sheet, way in (((2121, 1500), "down"), ((4500, 1500), "across")):
            found = propose_for([{"scene": scene, "sheet": sheet, "like": "spine", "cost": 0}], words, self.fonts, voice="loud", paper="#7a1010", language="zh-Hans", work_dir=self.work)
            with self.subTest(sheet=sheet):
                self.assertEqual(found[1]["blocks"][0]["way"], way)

    def test_a_chinese_poster_on_coloured_paper_fills_other_paper_too(self) -> None:
        picture, _ = poster_picture(400, 600)
        scene = read_scene(picture)
        words = {"title": "退潮", "line": "", "when": "16日", "where": "老码头剧场", "by": ""}
        for name, sheet, room, least in (("banner", (3 * scene["tall"], scene["tall"]), 3 * scene["tall"] - 1000, 0.65), ("page", (1400, 1980), 1400, 0.55)):
            found = propose_for([{"scene": scene, "sheet": sheet, "like": "sheet", "cost": 0}], words, self.fonts, voice="loud", paper="#e89748", language="zh-Hans", work_dir=self.work)
            with self.subTest(name):
                self.assertIsNotNone(found)
                title, place = (next(block for block in found[1]["blocks"] if block["role"] == role)["rows"] for role in ("title", "where"))
                self.assertEqual([row["text"] for row in place], ["老码头剧场"])
                self.assertGreater(len(title[0]["text"]) * title[0]["size"], least * room)

    def test_a_shorter_chinese_title_fills_its_paper_again(self) -> None:
        picture, _ = poster_picture(400, 600)
        words = "title: 写给小行星的信\nwhen: 12月24日 19:00\nwhere: 老码头剧场"
        poster = propose(picture, words, self.fonts, look="sheet", voice="loud", count=1, language="zh-Hans", work_dir=self.work)[0]
        shorter = reword(picture, poster, words.replace("写给小行星的信", "两幕剧老"), self.fonts, language="zh-Hans", work_dir=self.work)
        rows = shorter["blocks"][0]["rows"]
        self.assertGreater(max(len(row["text"]) * row["size"] for row in rows), 0.8 * shorter["canvas"][0])

    def test_markup_and_line_ends_are_letters(self) -> None:
        picture, _ = poster_picture(600, 400)
        words = {"title": "<b>A</b></script>", "line": "", "when": "", "where": "", "by": ""}
        one = self.propose(picture, words, count=1)[0]
        self.assertEqual(one["blocks"][0]["words"], words["title"])
        self.assertGreater(self.set(picture, one)[0].cover.max(), 250)

    def test_ink_stands_out_from_the_ground(self) -> None:
        for tone in (0.05, 0.95):
            picture = np.full((500, 400, 3), tone, np.float32)
            for one in self.propose(picture, CONCERT):
                ground = int(one["paper"][1:3], 16) / 255 if one["paper"] else tone
                for block in one["blocks"]:
                    self.assertGreater(abs(int(block["ink"][1:3], 16) / 255 - ground), 0.5)


    def test_words_can_be_read_on_night_on_snow_and_on_a_picture_that_is_half_and_half(self) -> None:
        light = lambda colours: np.where(colours <= 0.04045, colours / 12.92, ((colours + 0.055) / 1.055) ** 2.4) @ (0.2126, 0.7152, 0.0722)
        said = {"en": CONCERT, "zh-Hans": CHINESE, "zh-Hant": "title: 雪夜電車\nwhen: 5月16日 19:30\nwhere: 臺北", "ja": "title: 夜の虎\nwhen: 5月16日 19:30\nwhere: 町工場", "ko": "title: 눈 오는 밤\nwhen: 5월 16일 19:30\nwhere: 서울"}
        night, snow = np.array((0.04, 0.09, 0.3), np.float32), np.array((0.9, 0.94, 0.97), np.float32)
        half = np.broadcast_to(night, (600, 400, 3)).copy()
        half[:, 200:] = snow
        pictures = {"night": np.broadcast_to(night, (600, 400, 3)).copy(), "snow": np.broadcast_to(snow, (600, 400, 3)).copy(), "half": half}

        for name, language in product(pictures, said):
            for one, cut in self.set_all(pictures[name], self.propose(pictures[name], said[language], language=language)):
                whole = laid(np.rint(pictures[name] * 255).astype(np.uint8), one, []) / 255
                for piece in cut:
                    rows, columns = np.nonzero(piece.cover > 128)
                    ink, ground = (light(np.array([int(piece.ink[at:at + 2], 16) / 255 for at in (1, 3, 5)])), light(whole[rows + piece.y, columns + piece.x]))
                    contrast = (np.maximum(ink, ground) + 0.05) / (np.minimum(ink, ground) + 0.05)
                    with self.subTest(name, language=language, look=one["look"], role=piece.role):
                        self.assertGreaterEqual(float(np.quantile(contrast, 0.1)), 4.4 if piece.role == "title" else 6.9)


@NEEDS_A_BROWSER
class OurVoicesTest(unittest.TestCase):
    """The faces that lie in the pack, with nothing fetched."""

    @classmethod
    def setUpClass(cls) -> None:
        holder = ForNow(prefix="voices ")
        cls.addClassCleanup(holder.cleanup)
        cls.addClassCleanup(browser.finish_clearing, 30)
        cls.nothing = Path(holder.name) / "nothing"
        cls.nothing.mkdir()
        hold_a_browser(cls, Path(holder.name))

    def test_a_title_in_latin_letters_stands_in_our_voices_and_one_with_other_letters_in_a_whole_typeface(self) -> None:
        picture, _ = poster_picture(720, 480)
        for title, ours in (("The Lighthouse Keeper", True), ("Über die Dächer", True), ("¿Quién apagó el sol?", True), ("Źdźbło i żółw", True), ("Người giữ đèn", False), ("Смотритель маяка", False)):
            with self.subTest(title):
                found = propose(picture, f"title: {title}", self.nothing)
                said = {one["voice"] for one in found}
                self.assertEqual((len(found), "here" in said, len(said) == 3), (3, not ours, ours))
                lacks = {face.voice: face.lacks for face in faces() if "latin" in face.scripts}
                self.assertFalse([letter for voice in said - {"here"} for letter in title if letter in lacks[voice]])

    def test_three_posters_of_a_latin_title_differ_and_each_says_the_title_in_one_size(self) -> None:
        for height, width in ((720, 480), (600, 600), (480, 720)):
            picture, _ = poster_picture(height, width)
            found = propose(picture, "title: What We Found at the Last Stop\nline: A play in two acts\nwhen: Friday 24 December, 7 pm\nwhere: Old Harbour Theatre", self.nothing)
            with self.subTest(shape=(height, width)):
                self.assertEqual(len({(one["look"], one["paper"]) for one in found}), 3)
                self.assertEqual(len({one["voice"] for one in found}), 3)
                self.assertIn("gallery", {one["look"] for one in found})
                if height != width:
                    self.assertEqual("spine" in {one["look"] for one in found}, height > width)
                for one in found:
                    said = {block["role"]: [row["text"].strip() for row in block["rows"]] for block in one["blocks"]}
                    self.assertEqual(len({row["size"] for row in one["blocks"][0]["rows"]}), 1)
                    self.assertNotIn(said["title"][0].split()[-1], ("the", "at"))
                    self.assertIn(said["when"], (["Friday 24 December, 7\u202fpm"], ["Friday 24 December", "7\u202fpm"]))

    def test_a_look_that_cannot_stand_gives_way_to_another(self) -> None:
        wide, _ = poster_picture(400, 800)
        found = propose(wide, "title: The Lighthouse Keeper", self.nothing, look="spine", count=1)
        self.assertEqual(len(found), 1)
        self.assertNotEqual(found[0]["look"], "spine")

    def test_a_title_in_latin_letters_stands_over_the_picture_where_the_sky_is_clear_and_nowhere_else(self) -> None:
        rough = np.random.default_rng(4).uniform(0, 1, (30, 45, 1)).repeat(16, 0).repeat(16, 1) * np.array((0.4, 0.5, 0.3)) + 0.05
        clear = rough.copy()
        clear[:220] = (0.72, 0.82, 0.92)
        for picture, calm in ((clear, True), (rough, False)):
            found = propose(picture.astype(np.float32), "title: Undertow", self.nothing)
            over = [one for one in found if not one["paper"]]
            with self.subTest(calm=calm):
                self.assertEqual(bool(over), calm)
                for one in over:
                    self.assertLess(max(row["y"] for row in one["blocks"][0]["rows"]), 220 / 720 * 1000)

    def test_a_square_picture_and_any_title_find_room_on_a_sheet_that_lies_and_on_one_that_stands(self) -> None:
        picture, _ = poster_picture(600, 600)
        scene = read_scene(picture)
        for title, sheet in product(("Undertow", "Night Bakery", "What We Found at the Last Stop"), ((1414, 1000), (1000, 1414))):
            words = {"title": title, "line": "A play in two acts", "when": "24 December, 7 pm", "where": "Old Harbour Theatre", "by": ""}
            found = propose_for([{"scene": scene, "sheet": sheet, "like": "sheet", "cost": 0}], words, self.nothing, voice="loud", paper="#f7bd0f")
            with self.subTest(title, sheet=sheet):
                self.assertIsNotNone(found)
                sizes = {block["role"]: max(row["size"] for row in block["rows"]) for block in found[1]["blocks"]}
                self.assertEqual(len(sizes), 4)
                self.assertGreater(sizes["title"], 1.3 * sizes["when"])

    def test_an_orange_picture_gets_orange_paper_and_no_brown_one(self) -> None:
        picture = np.full((720, 480, 3), (0.75, 0.75, 0.73), np.float32)
        picture[260:460, 160:320] = (0.74, 0.37, 0.15)
        papers = [one["paper"] for one in propose(picture, "title: The Lighthouse Keeper", self.nothing) if one["paper"]]
        colours = [[int(paper[at:at + 2], 16) for at in (1, 3, 5)] for paper in papers]
        self.assertTrue(any(red > 230 and blue < 130 for red, _, blue in colours), papers)
        self.assertFalse([paper for paper, (red, green, blue) in zip(papers, colours) if red - blue > 40 and red < 200], papers)


class LeftoverTest(unittest.TestCase):
    def test_what_an_earlier_page_left_goes_and_a_page_at_work_stays(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, minutes in (("poster-old", 90), ("poster-now", 5), ("somebody-else", 900)):
                (Path(folder) / name).mkdir()
                (Path(folder) / name / "cache").write_text("x")
                os.utime(Path(folder) / name, (time.time() - minutes * 60,) * 2)
            browser._clear_leftovers(Path(folder))
            self.assertEqual(sorted(os.listdir(folder)), ["poster-now", "somebody-else"])

    @unittest.skipUnless(sys.platform == "win32", "elsewhere the browser is ended when we close it")
    def test_what_was_started_quietly_ends_with_the_python_that_started_it(self) -> None:
        with socket.create_server(("127.0.0.1", 0)) as ear:
            ear.settimeout(30)
            calls = f"import socket; socket.create_connection(('127.0.0.1', {ear.getsockname()[1]})).recv(1)"
            starts = f"import sys, time; from underlight.poster.browser import start_quiet; kept = start_quiet([sys.executable, '-c', {calls!r}]); time.sleep(60)"
            with subprocess.Popen([sys.executable, "-B", "-c", starts], cwd=Path(__file__).parents[2]) as first:
                try:
                    caller = ear.accept()[0]
                finally:
                    first.kill()
            with caller:
                caller.settimeout(10)
                try:
                    self.assertEqual(caller.recv(1), b"")
                except ConnectionResetError:
                    pass


class SceneTest(unittest.TestCase):
    def test_the_figure_is_found(self) -> None:
        picture, (left, top, right, bottom) = poster_picture(600, 400)
        scene = read_scene(picture)
        grid = scene["grid"]
        figure = np.array(grid["figure"]).reshape(grid["rows"], grid["columns"])
        cell = 400 / grid["columns"]
        inside = figure[round(top / cell) + 1:round(bottom / cell) - 1, round(left / cell) + 1:round(right / cell) - 1]
        self.assertGreater(inside.min(), 0.5)
        self.assertLess(figure[:, : int(left / cell) - 3].max(), 0.4)
        self.assertIsNotNone(grid["cutout"])
        self.assertTrue(any(int(one["ink"][1:3], 16) > 200 for one in scene["inks"]["own"]))

    def test_bare_paper_around_a_print_is_seen(self) -> None:
        picture = np.full((600, 400, 3), 0.95, np.float32)
        picture[60:540, 40:360] = (0.6, 0.1, 0.1)
        np.testing.assert_allclose(read_scene(picture)["frame"], [100, 150, 900, 1350], atol=12)


    def test_a_small_light_in_the_night_is_a_colour_and_a_field_of_yellow_is_none(self) -> None:
        night = np.full((400, 600, 3), (0.05, 0.2, 0.5), np.float32)
        lamp, field = night.copy(), night.copy()
        lamp[150:190, 400:440] = field[200:] = (0.95, 0.75, 0.35)
        glow = read_scene(lamp)["inks"]["glow"]
        self.assertGreater(int(glow["ink"][1:3], 16) - int(glow["ink"][5:7], 16), 100)
        self.assertIsNone(read_scene(night)["inks"]["glow"])
        self.assertIsNone(read_scene(field)["inks"]["glow"])

    def test_a_quiet_colour_that_covers_much_is_a_paper_and_no_ink(self) -> None:
        meadow = np.full((300, 200, 3), (0.21, 0.34, 0.25), np.float32)
        meadow[:120] = (0.8, 0.85, 0.86)
        inks = read_scene(meadow)["inks"]
        self.assertEqual(len(inks["tones"]), 2)
        self.assertFalse(inks["own"])


class FacesTest(unittest.TestCase):
    def test_every_face_has_its_source_and_every_voice_its_latin_letters(self) -> None:
        for face in faces():
            with self.subTest(face=face.id):
                self.assertRegex(face.sha256, "^[0-9a-f]{64}$")
                self.assertTrue(all(source["url"].startswith("https://") for source in face.sources))
                self.assertLess(face.bytes, 20_000_000)
                self.assertEqual(face.ours, bool({"latin", "figures"} & {*face.scripts}))
                if face.ours:
                    data = face.path(Path("nowhere")).read_bytes()
                    self.assertEqual((data[:4], len(data), hashlib.sha256(data).hexdigest()), (b"wOF2", face.bytes, face.sha256))
        for voice in voices():
            self.assertTrue(any(face.voice == voice and "latin" in face.scripts for face in faces()))
        self.assertLess(sum(face.bytes for face in speaking("latin")), 300_000)

    def test_missing_letters_are_named(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.ttf"
            path.write_bytes(block_font("夜行"))
            self.assertEqual(missing_letters(path, "夜龘行龘 "), "龘")


if __name__ == "__main__":
    unittest.main()
