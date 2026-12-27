import getpass
import io
import json
import socket
import time
import tracemalloc
from dataclasses import replace
from unittest import mock

from PIL import Image

from underlight.drawers import acting, faces, finding, gallery, made_up, memory, picture_file, sharing
from underlight.drawers.test_library import Shelf
from underlight.hub import lying, operations, requests, settings, sheets, texts
from underlight.hub.troubles import Trouble
from underlight.models import catalogue

GRAPH = {
    "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "painter.safetensors"}},
    "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "ink\\rain.safetensors", "strength_model": 0.8}},
    "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "a tram in the rain"}},
    "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry"}},
    "5": {"class_type": "KSampler", "inputs": {"model": ["2", 0], "positive": ["3", 0], "negative": ["4", 0], "seed": 41, "steps": 20, "cfg": 4.5, "sampler_name": "euler"}},
}
WEBUI = "a tram, <lora:rain:0.7>\nNegative prompt: blurry\nSteps: 20, Sampler: Euler a, CFG scale: 7, Seed: 41, Size: 512x768, Model: painter"


class Pictures(Shelf):
    def picture(self, name="one.png", texts=None, **more):
        made_up.picture(self.root / "output" / name, texts, **more)
        gallery.gallery(self.page).look_again()
        return gallery.gallery(self.page).find(name)

    def drawn(self, **known):
        """A picture on a sheet, written the way the desk writes it."""
        paper = sheets.new(self.page, "a tram")
        given = {"card": "text_to_picture", "choice": "anima", "idea": "下雨天的电车", "prompt": "a tram in the rain", "written_by": "Someone", "settings": {"seed": 5, "shape": "wide"}, "state": "done", "picture": "Underlight/a.png", **known}
        version = sheets.add(self.page, paper.id, **given)
        return self.picture("Underlight/a.png", {"underlight": json.dumps(memory.block(paper.id, version)), "prompt": json.dumps(GRAPH)}), paper.id


class Remembering(Pictures):
    def test_a_picture_of_the_desk_tells_everything(self):
        picture, sheet = self.drawn()
        known = picture.memory
        self.assertEqual((known.idea, known.words, known.written_by, known.seed, known.settings, known.sheet, known.version), ("下雨天的电车", "a tram in the rain", "Someone", 5, {"shape": "wide"}, sheet, "v1"))
        self.assertEqual((known.base, known.styles), ("painter.safetensors", ({"name": "ink\\rain.safetensors", "strength": 0.8},)))

    def test_pictures_of_comfyui_and_of_other_programs_are_read(self):
        novelai = {"Software": "NovelAI", "Source": "Some model", "Comment": json.dumps({"prompt": "a tram", "uc": "blurry", "seed": 41, "steps": 28})}
        for notes, by, words in ({"prompt": json.dumps(GRAPH)}, "comfyui", "a tram in the rain"), ({"parameters": WEBUI}, "webui", "a tram, <lora:rain:0.7>"), (novelai, "novelai", "a tram"):
            known = self.picture(f"{by}.png", notes).memory
            self.assertEqual((known.made_by, known.words, known.negative, known.seed), (by, words, "blurry", 41))

    def test_every_way_a_graph_can_wear_styles_is_read(self):
        rows = {"loras.0.lora_name": "a.safetensors", "loras.0.strength": 0.5, "loras.0.enabled": True, "loras.1.lora_name": "off.safetensors", "loras.1.enabled": False}
        many = {"lora_1": {"on": True, "lora": "b.safetensors", "strength": 0.6}, "lora_2": {"on": False, "lora": "off.safetensors", "strength": 1}}
        ours = {"style": "c.safetensors", "strength": 0.7}
        graph = {str(number): {"class_type": "X", "inputs": inputs} for number, inputs in enumerate((rows, many, ours))}
        self.assertEqual([(one["name"], one["strength"]) for one in memory.from_graph(graph).styles], [("a.safetensors", 0.5), ("b.safetensors", 0.6), ("c.safetensors", 0.7)])

    def test_the_words_of_a_webp_and_a_jpeg_are_found(self):
        for ending, kind in ((".jpg", "JPEG"), (".webp", "WEBP")):
            path = self.root / "output" / f"one{ending}"
            exif = Image.Exif()
            exif[0x010F if ending == ".webp" else 0x9286] = f"prompt:{json.dumps(GRAPH)}" if ending == ".webp" else WEBUI
            Image.new("RGB", (40, 30)).save(path, kind, exif=exif)
            written = picture_file.read(path)
            self.assertEqual((written.width, written.height), (40, 30))
            if ending == ".webp":
                self.assertEqual(memory.understand(written.texts).words, "a tram in the rain")

    def test_a_comment_is_read_whichever_letter_it_begins_with(self):
        for words in ("a tram", "雨の中の電車", "一辆电车", "трамвай"):
            for order in ("utf-16-be", "utf-16-le", "utf-16"):
                for ending, kind in ((".jpg", "JPEG"), (".webp", "WEBP")):
                    exif = Image.Exif()
                    exif.get_ifd(0x8769)[0x9286] = b"UNICODE\0" + WEBUI.replace("a tram, <lora:rain:0.7>", words).encode(order)
                    path = self.root / "output" / f"one{ending}"
                    Image.new("RGB", (40, 30)).save(path, kind, exif=exif)
                    known = memory.understand(picture_file.read(path).texts)
                    self.assertEqual((known.words, known.negative, known.seed), (words, "blurry", 41), (order, kind))

    def test_an_endless_text_and_broken_files_cost_nothing(self):
        self.picture("long.png", {"workflow": "x" * 50_000_000, "parameters": "a tram"})
        (self.root / "output" / "broken.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\xff" * 40)
        (self.root / "output" / "empty.webp").write_bytes(b"")
        gallery.gallery(self.page).look_again()
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        page, total, _ = gallery.gallery(self.page).newest("", 0, 60)
        self.assertLess(tracemalloc.get_traced_memory()[1], 20_000_000)
        self.assertEqual(total, 3)

    def test_graphs_that_run_in_circles_or_are_nonsense_end(self):
        for graph in ({"1": {"class_type": "A", "inputs": {"positive": ["1", 0], "seed": ["1", 0]}}}, {"1": 4, "2": {"inputs": []}}, {"1": {"inputs": {"positive": [[], 0]}}}):
            memory.understand({"prompt": json.dumps(graph)})

    def test_a_picture_with_damaged_words_takes_no_other_one_out_of_the_drawer(self):
        self.picture("good.png", {"parameters": WEBUI})
        self.picture("half.png", {"prompt": r'{"1": {"inputs": {"text": "half a \ud83e tram", "ckpt_name": "\ud83e.ckpt", "lora_name": "\ud83e.pt"}}}'})
        self.picture("endless.png", {"prompt": '{"1": {"inputs": {"text": "an endless tram", "seed": %s, "cfg": NaN, "steps": 1e999}}}' % ("9" * 5000)})
        self.picture("seed.png", {"parameters": "a late tram\nSteps: 20, Seed: " + "9" * 5000})
        told = operations.run("open_drawer", {"what": "picture", "words": "tram"}, self.page)
        self.assertEqual({item["says"] for item in told["result"]["items"]}, {"a tram, <lora:rain:0.7>", "half a \ufffd tram", "an endless tram", "a late tram"})
        for item in told["result"]["items"]:
            json.dumps(operations.run("about_thing", {"id": item["id"]}, self.page)["result"], ensure_ascii=False, allow_nan=False).encode()

    def test_what_is_right_beside_something_wrong_is_kept(self):
        block = {"idea": 4, "words": "a tram", "settings": {"seed": "x", "shape": "wide", "base": [], "styles": [1, {"strength": 1}, {"name": "rain", "strength": "x"}]}, "touched": 5, "sheet": ["a"], "card": None}
        known = memory.understand({"underlight": json.dumps(block), "prompt": "["})
        self.assertEqual(known, memory.Memory("desk", words="a tram", settings={"shape": "wide"}, styles=({"name": "rain", "strength": 1},)))
        for damaged in ("{", "[]", "4", json.dumps(json.dumps(block))):
            self.assertEqual(memory.understand({"underlight": damaged, "prompt": json.dumps(GRAPH)}).words, "a tram in the rain", damaged)
            self.assertEqual(memory.understand({"prompt": damaged, "Comment": damaged, "parameters": WEBUI}).seed, 41, damaged)

    def test_words_as_long_as_a_book_are_read_at_once_whatever_their_shape(self):
        book = 20_000
        behind = [" " * (book // 10), "a " * book, "a" * book, ", a" * book, 'a:"' * book, 'a: "' + "\\" * book, "a:" * book]
        chain = {str(number): {"inputs": {"positive": [str(number + 1), 0]}} for number in range(book // 2)}
        chain[str(book // 2)] = {"inputs": {"text": "a tram"}}
        began = time.perf_counter()
        for tail in behind:
            self.assertEqual(memory.understand({"parameters": f"a tram\nSteps: 20, Seed: 41, {tail}"}).seed, 41)
        for words in ("<lora:" * book, "<lora:a:" + "1" * book, "<lora:" + "a" * book):
            self.assertEqual(memory.understand({"parameters": words + "\nSteps: 20, Seed: 41"}).seed, 41)
        self.assertEqual(memory.understand({"prompt": json.dumps(chain)}).words, "a tram")
        self.assertLess(time.perf_counter() - began, 3)

    def test_the_values_behind_the_words_are_read_with_their_quotes(self):
        known = memory.understand({"parameters": 'a tram, <lora:rain>, <lora:fog:.5:0.2>\nSteps: 20, Hires prompt: "a, \\"b\\", Seed: 5", Seed: 41, Model: a "b" c, CFG scale: 7'})
        self.assertEqual((known.seed, known.base, known.settings, known.styles), (41, 'a "b" c', {"steps": "20", "cfg": "7"}, ({"name": "rain", "strength": 1}, {"name": "fog", "strength": 0.5})))

    def test_pictures_are_found_by_what_was_said(self):
        self.drawn()
        self.picture("two.png", {"prompt": json.dumps({**GRAPH, "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "100% fog_light"}}})})
        find = lambda words: [picture.file for picture in gallery.gallery(self.page).newest(words, 0, 9)[0]]
        self.assertEqual(find("电车"), ["Underlight/a.png"])
        self.assertEqual(find("100%"), ["two.png"])
        self.assertEqual(find("snow"), [])

    def test_the_gallery_is_narrowed_by_what_drew_and_by_a_list_of_files(self):
        self.drawn(settings={"seed": 5, "shape": "wide", "styles": [{"name": "ink/rain.safetensors", "strength": 1}]})
        self.picture("two.png")
        ask = lambda **given: operations.run("open_drawer", {"what": "picture", **given}, self.page)["result"]
        for _ in range(100):
            if not (told := ask())["unread"]:
                break
            time.sleep(0.05)
        names = lambda **given: sorted(item["file"].replace("\\", "/") for item in ask(**given)["items"])
        self.assertEqual(names(), ["Underlight/a.png", "two.png"])
        [model], [style] = told["used"]["models"], told["used"]["styles"]
        self.assertEqual((style["id"], style["count"], model["count"]), ("rain.safetensors", 1, 1))
        self.assertEqual(names(style_file=style["id"]), ["Underlight/a.png"])
        self.assertEqual(names(model_file=model["id"]), ["Underlight/a.png"])
        self.assertEqual(names(model_file="another.safetensors"), [])
        self.assertEqual(names(narrow=True, among=["two.png"]), ["two.png"])
        self.assertEqual(names(narrow=True), [])
        self.assertNotIn("used", ask(after=1))

    def test_pictures_are_found_and_told_by_the_name_of_their_style(self):
        file = catalogue()["files"]["moss-jewel-gouache"]["name"]
        self.drawn(settings={"styles": [{"name": file, "strength": 1}]})
        chat = replace(self.page, door="chat")
        for language in texts.LANGUAGES:
            for words in ("Jewel Gouache", texts.say(language, "models.for.moss-jewel-gouache").split()[0]):
                (found,) = finding.find_things(chat, "picture", words).result["found"]
                self.assertEqual(found["styles"], ["Jewel Gouache"], words)
        self.assertEqual(finding.find_things(chat, "picture", "Kodachrome").result["found"], [])
        self.assertEqual([one["name"] for one in operations.run("open_drawer", {"what": "picture"}, self.page)["result"]["used"]["styles"]], ["Jewel Gouache"], "the file itself is not here")

    def test_a_style_without_a_picture_borrows_the_last_one_made_with_it(self):
        self.style("ink/rain")
        self.look("style")
        thing = self.look("style")[0]
        self.assertFalse(faces.there(thing, {}))
        self.picture("one.png", {"prompt": json.dumps(GRAPH)})
        gallery.gallery(self.page).newest("", 0, 60)
        self.assertTrue(faces.there(thing, gallery.gallery(self.page).last_with()))
        self.assertEqual(Image.open(io.BytesIO(faces.of(self.page, thing.file.id, 240))).format, "WEBP")


class Sharing(Pictures):
    PRIVATE = ("下雨天的电车", "secretgarden", "Sekret", "painter", "a tram", "Someone", "underlight", "workflow", "output", "tEXt", "iTXt", "eXIf", "iCCP")

    def shared(self, picture, **more):
        told = sharing.share(self.page, picture, **more)
        return told, (self.root / "output" / "shared" / told["name"]).read_bytes()

    def test_the_copy_is_the_picture_and_nothing_else(self):
        self.style("ink/rain")
        picture, _ = self.drawn(added="secretgarden")
        exif = Image.Exif()
        exif[0x010E] = "Sekret"
        image = Image.open(picture.path)
        pixels = image.tobytes()
        note = made_up.PngImagePlugin.PngInfo()
        for name, text in image.info.items():
            note.add_text(name, str(text))
        image.save(picture.path, pnginfo=note, exif=exif)
        with picture.path.open("ab") as file:
            file.write(b"secretgarden behind the end")
        told, body = self.shared(gallery.gallery(self.page).find(picture.id))
        for word in self.PRIVATE:
            self.assertNotIn(word.encode(), body, word)
        self.assertEqual({body[at - 4 : at] for at in _chunks(body)}, {b"IHDR", b"IDAT", b"IEND"})
        self.assertEqual(Image.open(io.BytesIO(body)).tobytes(), pixels)
        self.assertRegex(told["name"], r"^picture-[a-z0-9]{5}\.png$")

    def test_how_it_was_made_holds_no_name_of_this_computer_and_no_private_style(self):
        self.style("ink/rain", notes={"modelspec.trigger_phrase": "secretgarden"})
        words = rf"a tram, <lora:Sekret:1>, C:\Users\user\Sekret\my.png, /home/user/Sekret/x, someone@example.org, {getpass.getuser()}, {socket.gethostname()}, Sekret.safetensors, secretgarden, green light"
        picture, _ = self.drawn(prompt=words)
        told, body = self.shared(picture, with_words=True)
        for word in ("下雨天", "Sekret", "Users", "my.png", "/home", "secretgarden", "rain", "painter", "example.org", getpass.getuser(), socket.gethostname(), "Someone", str(self.root)):
            self.assertNotIn(word.lower().encode(), _beside_the_pixels(body).lower(), word)
        info = Image.open(io.BytesIO(body)).info
        self.assertEqual(set(info), {"parameters"})
        self.assertEqual(info["parameters"], told["how"])
        self.assertTrue(told["how"].startswith("a tram, green light\n"), told["how"])
        self.assertIn("a private style 0.8", told["how"])
        self.assertIn("Seed: 5", told["how"])

    def test_a_style_with_a_public_page_keeps_its_name(self):
        path = self.style("ink/rain")
        path.with_suffix(".metadata.json").write_text(json.dumps({"model_name": "Rainy window", "civitai": {"modelId": 7}}), encoding="utf-8")
        picture, _ = self.drawn()
        self.assertIn("Rainy window 0.8", self.shared(picture, with_words=True)[0]["how"])

    def test_a_text_hidden_in_the_pixels_does_not_travel(self):
        import numpy

        hidden = b"stealth_pnginfo" + b"\0\0\1\0" + b"secretgarden" * 8
        bits = numpy.unpackbits(numpy.frombuffer(hidden, numpy.uint8))
        for bands in (4, 3):
            pixels = numpy.full((64, 80, bands), 201, numpy.uint8)
            if bands == 4:
                pixels[..., 3] = 254
                pixels[..., 3].T.reshape(-1)[: len(bits)] |= bits
                alpha = pixels[..., 3].T.copy().reshape(-1)
                alpha[: len(bits)] = 254 + bits
                pixels[..., 3] = alpha.reshape(80, 64).T
            else:
                hidden = b"stealth_rgbinfo" + b"\0\0\1\0" + b"secretgarden" * 8
                bits = numpy.unpackbits(numpy.frombuffer(hidden, numpy.uint8))
                flat = pixels.transpose(1, 0, 2).reshape(-1).copy()
                flat[: len(bits)] = (flat[: len(bits)] & 0xFE) | bits
                pixels = flat.reshape(80, 64, 3).transpose(1, 0, 2)
            path = self.root / "output" / f"hidden{bands}.png"
            Image.fromarray(pixels).save(path)
            clean = numpy.array(Image.open(io.BytesIO(sharing.clean(path))))
            for plane in ([clean[..., 3].T] if clean.shape[2] == 4 else []) + [clean.transpose(1, 0, 2)]:
                self.assertNotIn(b"secretgarden", numpy.packbits(plane.reshape(-1) & 1).tobytes(), bands)

    def test_a_grey_picture_of_sixteen_bits_keeps_its_grey_in_the_drawer_and_in_the_copy(self):
        import numpy

        path = self.root / "output" / "deep.png"
        Image.fromarray(numpy.full((40, 30), 90 * 257, numpy.uint16)).save(path)
        for made in (faces.reduced(path, 30), sharing.clean(path)):
            with Image.open(io.BytesIO(made)) as shown:
                self.assertLess(abs(shown.convert("RGB").getpixel((9, 9))[0] - 90), 3)

    def test_shared_copies_do_not_come_back_as_pictures(self):
        picture, _ = self.drawn()
        self.shared(picture)
        gallery.gallery(self.page).look_again()
        self.assertEqual(gallery.gallery(self.page).newest("", 0, 9)[1], 1)

    def test_a_file_that_is_no_picture_is_said_plainly(self):
        path = self.root / "output" / "no.png"
        path.write_bytes(b"hello")
        with self.assertRaises(Trouble) as raised:
            sharing.clean(path)
        self.assertEqual(raised.exception.code, "cannot_copy")


class ForTheAi(Pictures):
    def found(self, call, **more):
        return finding.find_things(call, "picture", **more).result["found"]

    def test_words_of_other_pictures_stay_here_until_the_person_says_so(self):
        picture = self.picture("old.png", {"prompt": json.dumps(GRAPH)})
        self.assertNotIn("tram", json.dumps(self.found(self.chat)))
        self.assertIsNotNone(acting._asks(self.chat, id=picture.id, do="carry_on"))
        settings.change(self.chat, "drawers", tell_ai=True)
        self.assertIn("a tram in the rain", json.dumps(self.found(self.chat)))
        self.assertIsNone(acting._asks(self.chat, id=picture.id, do="carry_on"))

    def test_words_that_stay_here_are_not_guessed_by_searching_nor_read_from_the_copy(self):
        picture = self.picture("old_night.png", {"prompt": json.dumps(GRAPH)})
        for allowed in (False, True):
            settings.change(self.chat, "drawers", tell_ai=allowed)
            with mock.patch.object(operations, "takes", return_value=False):
                self.assertEqual(len(self.found(self.chat, words="tram")), allowed)
            self.assertEqual((len(self.found(self.chat, words="old night")), len(self.found(self.page, words="tram"))), (1, 1))
            self.assertIsNone(acting._asks(self.chat, id=picture.id, do="share"))
            self.assertEqual(acting._asks(self.chat, id=picture.id, do="share", with_words=True) is None, allowed)

    def test_a_second_path_to_a_picture_does_not_lead_past_the_question(self):
        self.picture("old.png", {"prompt": json.dumps(GRAPH)})
        door = self.another_door(self.root / "output")
        for path in (self.root / "output" / "old.png", door / "old.png"):
            self.assertIsNotNone(finding.asks_for_words_in(self.chat, path), path)
            self.assertIsNone(finding.asks_for_words_in(self.page, path), path)
        self.assertIsNone(finding.asks_for_words_in(self.chat, self.root / "output" / "none.png"))

    def test_the_words_of_the_desk_are_told(self):
        self.drawn()
        self.assertIn("下雨天的电车", json.dumps(self.found(self.chat), ensure_ascii=False))

    def test_a_picture_without_words_is_known_by_the_name_of_its_sheet(self):
        self.drawn(card="", choice="", idea="", prompt="", written_by="", settings={})
        self.assertEqual(self.found(self.chat)[0]["title"], "a tram")

    def test_a_file_that_only_lies_on_the_computer_is_found_as_well(self):
        self.picture()
        path = self.root / "ink 07.jpg"
        with mock.patch.object(operations, "takes", return_value=True), mock.patch.object(lying, "find", return_value=(path, {})):
            answer = finding.find_things(self.chat, "picture", "ink 07")
        self.assertEqual((answer.next.do, answer.next.given), ("bring_picture", {"file": str(path)}))
        with mock.patch.object(operations, "takes", return_value=True), mock.patch.object(lying, "find", side_effect=Trouble("lies_nowhere", given="fox", address="http://here")):
            nothing = finding.find_things(self.chat, "picture", "fox").result["nothing"]
        self.assertTrue("fox" in nothing and nothing.endswith("http://here"), "who asks for a path is told none; the page takes the photo")

    def test_ten_at_a_time_and_how_many_more(self):
        for number in range(13):
            made_up.picture(self.root / "output" / f"p{number}.png", {"prompt": json.dumps(GRAPH)})
        first = finding.find_things(self.chat, "picture").result
        self.assertEqual((len(first["found"]), first["more"]), (10, 3))
        self.assertLess(len(json.dumps(first)), 3000)
        self.assertEqual(len(finding.find_things(self.chat, "picture", after=10).result["found"]), 3)


class OnSheets(Pictures):
    def test_carry_on_lays_the_picture_on_top_of_its_sheet(self):
        picture, sheet = self.drawn()
        sheets.add(self.page, sheet, card="text_to_picture", choice="anima", state="done", picture="Underlight/b.png")
        told = acting.use_thing(self.page, picture.id, "carry_on").result
        self.assertEqual((told, sheets.read(self.page, sheet).now), ({"sheet": sheet, "version": "v1"}, "v1"))

    def test_carry_on_with_a_picture_from_elsewhere_begins_a_sheet_with_it(self):
        picture = self.picture("old.png", {"prompt": json.dumps(GRAPH)})
        told = acting.use_thing(self.page, picture.id, "carry_on").result
        version = sheets.read(self.page, told["sheet"]).version()
        self.assertEqual((version.picture, version.prompt, version.state, version.width), ("old.png", "a tram in the rain", "done", 64))

    def test_a_graph_from_elsewhere_runs_again_with_a_fresh_seed_or_the_same(self):
        picture = self.picture("old.png", {"prompt": json.dumps(GRAPH), "workflow": json.dumps({"nodes": []})})
        with mock.patch.object(acting.jobs, "start") as start:
            acting.use_thing(self.page, picture.id, "again")
            acting.use_thing(self.page, picture.id, "again", same=True)
        fresh, same = (given.args[1]["5"]["inputs"]["seed"] for given in start.call_args_list)
        self.assertNotEqual(fresh, 41)
        self.assertEqual(same, 41)
        self.assertEqual(start.call_args.kwargs["canvas"], {"nodes": []})

    def test_a_question_is_read_in_the_language_of_the_page(self):
        picture = self.picture("old.png", {"prompt": json.dumps(GRAPH)})
        for do, said in (("again", "この画像ファイルに保存されているプロンプトを AI が読んでもよいですか"), ("put_away", "画像をアーカイブしますか")):
            answer = operations.run("use_thing", {"id": picture.id, "do": do}, self.chat)
            self.assertIn("asked", answer["result"], answer)
            self.assertIn(said, requests.read(answer["result"]["asked"]).told(replace(self.page, language="ja"))["question"])

    def test_a_silent_picture_offers_the_way_that_works(self):
        with self.assertRaises(Trouble) as raised:
            acting.use_thing(self.page, self.picture("mute.png").id, "again")
        self.assertEqual((raised.exception.code, raised.exception.repairs[0].given["do"]), ("does_not_say_how", "carry_on"))


def _beside_the_pixels(body):
    """Every byte of the file but the packed pixels, in which a name of two letters turns up by chance."""
    return b"|".join(body[at - 4 : at + int.from_bytes(body[at - 8 : at - 4], "big")] for at in _chunks(body) if body[at - 4 : at] != b"IDAT")


def _chunks(body):
    at = 8
    while at < len(body):
        length = int.from_bytes(body[at : at + 4], "big")
        yield at + 8
        at += length + 12
