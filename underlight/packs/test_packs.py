import asyncio
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tracemalloc
import types
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.hub import places, requests, texts, unpacking
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.packs import archive, at_start, changes, checking, drawing, fitting, operations, packages, page, room, sets, settling, standing, storing, theirs, trying
from underlight.packs.offers import Offer, offers, wheels
from underlight.packs.uses import of_graph, of_workflow

HERE = Path(__file__).parent
NODES = json.loads((HERE / "captured" / "object_info.json").read_text(encoding="utf-8"))
LENS = "NKDLensDistort"


def with_change(change, node=LENS):
    changed = json.loads(json.dumps(NODES))
    change(changed[node])
    return changed


def an_offer(**changed):
    known = {
        "id": "nkd-vfx-tools", "name": "Lens pack", "folder": "Lens", "version": "2.0", "registry": "", "url": "", "home": "https://example.org/lens", "bytes": 10, "contents": "", "license": "MIT",
        "needs": [], "python": {}, "nodes": [LENS], "smallest_card": 8, "tried_with": [],
    }
    return Offer(**{**known, **changed})


def zipped(files):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as packed:
        for name, text in files.items():
            packed.writestr(name, text)
    return raw.getvalue()


class InAFolder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="包 ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.home = self.root / "user" / "underlight" / "packs"
        self.home.mkdir(parents=True)
        self.call = Call("en", "page", places.Places(self.root, self.root, self.root / "user", self.root, self.root, {}), mock.Mock())


class List(unittest.TestCase):
    def test_every_pack_names_one_version_and_all_it_needs(self):
        for offer in offers().values():
            self.assertRegex(offer.contents, r"^[0-9a-f]{64}$", offer.id)
            self.assertTrue(offer.version in offer.url and offer.nodes and offer.license and offer.tried_with, offer.id)
            for python, lock in offer.python.items():
                for entry in lock["wheels"]:
                    self.assertRegex(wheels()[entry["file"]].sha256, r"^[0-9a-f]{64}$", f"{offer.id} {python}")

    def test_every_proof_uses_nodes_of_its_pack(self):
        for offer in offers().values():
            if proof := fitting.proof_of(offer):
                self.assertTrue({node["class_type"] for node in proof["graph"].values()} & set(offer.nodes), offer.id)

    def test_practice_packs_are_only_for_who_builds_underlight(self):
        with mock.patch.dict(os.environ, {"UNDERLIGHT_PRACTICE_PACKS": "nowhere.json"}):
            os.environ.pop("UNDERLIGHT_DEV", None)
            self.assertEqual(offers()["gguf"].registry, "ComfyUI-GGUF")


class ByHand(InAFolder):
    def test_the_tools_of_who_builds_on_this_find_the_pack_in_a_folder_of_any_name(self):
        piece = self.root / "underlight-piece"
        shutil.copytree(HERE / "stories", piece / "packs" / "stories")
        shutil.copy(HERE / "renew.py", piece / "packs")
        for name, text in {"__init__": "", "packs/__init__": "", "packs/archive": "contents_of = read_archive = None", "packs/room": "free_port = None", "packs/theirs": "plain = None"}.items():
            (piece / f"{name}.py").write_text(text)
        for words in ((str(piece / "packs" / "stories"), "--help"), ("-c", f"import runpy; runpy.run_path({str(piece / 'packs' / 'renew.py')!r})")):
            done = subprocess.run([sys.executable, "-B", *words], cwd=self.root, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)


class Finding(InAFolder):
    def test_only_a_pack_that_does_what_was_asked_for_is_suggested(self):
        with mock.patch.object(operations.theirs, "installed", return_value=[]), mock.patch.object(operations.standing, "refresh"):
            found = operations.list_packs(self.call, "lamps on a picture")
            nothing = operations.list_packs(self.call, "xylophone")
        self.assertEqual((found.result["packs"][0]["id"], found.next.do), ("nkd-vfx-tools", "add_pack"))
        self.assertGreater(len(nothing.result["packs"]), 1)
        self.assertIsNone(nothing.next)

    def test_a_copy_newer_than_the_one_we_tried_is_not_offered_as_an_update(self):
        ours = offers()["nkd-vfx-tools"]
        self.assertEqual(ours.version, "1.18.2")

        def state(version):
            copy = theirs.Theirs(self.root / "NKD", "comfyui-nkd-vfx-tools", version)
            return operations._told(self.call, ours, at_start.read(self.home), [copy])["state"]

        self.assertEqual([state(version) for version in ("1.9.0", "1.18.2", "1.18.10", "2.0")], ["newer", "yours", "yours", "yours"])
        self.assertEqual([state(version) for version in ("", "nightly")], ["newer", "newer"])


class Archives(unittest.TestCase):
    def test_a_name_that_leaves_the_folder_is_refused(self):
        for name in ("../evil.py", "/evil.py", "C:/evil.py", "a/../../evil.py", "a/con.py", "a/b. /c.py", "..\\evil.py"):
            with self.assertRaises(archive.Unsafe, msg=name):
                archive.read_archive(zipped({name: "", "b/c.py": ""}))

    def test_an_archive_that_is_too_large_by_its_own_word_is_refused_unread(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as out:
            for name in "abc":
                out.writestr(f"p/{name}", bytes(3 << 20))
        self.assertLess(len(packed.getvalue()), 20_000)
        pieces = []
        def read(self, size=-1, real=zipfile.ZipExtFile.read):
            pieces.append(size)
            return real(self, size)
        with mock.patch.object(zipfile.ZipExtFile, "read", read):
            with self.assertRaises(unpacking.TooLarge):
                unpacking.files_in(packed.getvalue(), 5 << 20)
            self.assertEqual(pieces, [])
            self.assertEqual(len(unpacking.files_in(packed.getvalue(), 9 << 20)), 3)
        self.assertTrue(pieces and all(0 < size <= 1 << 20 for size in pieces))

    def test_an_archive_that_says_less_than_it_holds_is_counted(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as out:
            out.writestr("p/a", bytes(9 << 20))
        lying = packed.getvalue().replace((9 << 20).to_bytes(4, "little"), (1 << 20).to_bytes(4, "little"))
        self.assertNotEqual(lying, packed.getvalue())
        got = []
        def read(self, size=-1, real=zipfile.ZipExtFile.read):
            got.append(len(piece := real(self, size)))
            return piece
        with mock.patch.object(zipfile.ZipExtFile, "read", read), self.assertRaises((unpacking.TooLarge, zipfile.BadZipFile)):
            unpacking.files_in(lying, 5 << 20)
        self.assertLessEqual(sum(got), 1 << 20)

    def test_a_tar_is_refused_at_the_first_file_that_is_too_much(self):
        with places.ForNow() as folder:
            packed = Path(folder) / "p.tar.gz"
            with tarfile.open(packed, "w:gz") as out:
                for name in "abc":
                    entry = tarfile.TarInfo(f"p/{name}")
                    entry.size = 3 << 20
                    out.addfile(entry, io.BytesIO(bytes(3 << 20)))
            opened = []
            def extract(self, entry, real=tarfile.TarFile.extractfile):
                opened.append(entry.name)
                return real(self, entry)
            with mock.patch.object(tarfile.TarFile, "extractfile", extract), self.assertRaises(unpacking.TooLarge):
                unpacking.files_in(packed, 5 << 20)
            self.assertEqual(opened, ["p/a"])
            self.assertEqual(len(unpacking.files_in(packed, 9 << 20)), 3)

    def test_what_lies_between_two_files_of_a_tar_is_short(self):
        with places.ForNow() as folder:
            packed = Path(folder) / "p.tar"
            for kind in (tarfile.XHDTYPE, tarfile.GNUTYPE_LONGNAME, b"Z"):
                for size, ends in ((1 << 10, contextlib.nullcontext()), (1 << 20, self.assertRaises(unpacking.TooLarge))):
                    note = tarfile.TarInfo("p/note")
                    note.type, note.size = kind, size
                    packed.write_bytes(note.tobuf(tarfile.GNU_FORMAT) + bytes(size) + tarfile.TarInfo("p/a").tobuf() + bytes(1024))
                    with self.subTest(kind=kind, size=size), ends:
                        self.assertEqual(len(unpacking.files_in(packed)), 1)

    def test_an_archive_of_more_files_than_any_program_has_is_refused_unread(self):
        with places.ForNow() as folder, mock.patch.object(unpacking, "MOST_FILES", 3):
            packed = Path(folder) / "p.tar"
            for count in (2, 4):
                with tarfile.open(packed, "w") as out:
                    for number in range(count):
                        out.addfile(tarfile.TarInfo(f"p/{number}"))
                for raw in (packed, zipped({f"p/{number}": "" for number in range(count)})):
                    with self.assertRaises(unpacking.TooLarge) if count > 3 else contextlib.nullcontext():
                        self.assertEqual(len(unpacking.files_in(raw)), count)

    def test_the_same_bytes_are_not_unpacked_for_one_file_after_another(self):
        raw = bytearray(zipped({"p/a": bytes(200), "p/b": "", "p/c": ""}))
        first = raw.index(b"PK\1\2")
        for _ in range(2):
            entry = raw.index(b"PK\1\2", first + 4)
            raw[entry:entry + 46] = raw[first:first + 46]
            first = entry
        with self.assertRaises(unpacking.TooLarge):
            unpacking.files_in(bytes(raw))

    def test_a_large_file_of_an_archive_lies_in_memory_once(self):
        packed = zipped({"p/a": bytes(8 << 20)})
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        unpacking.files_in(packed)
        self.assertLess(tracemalloc.get_traced_memory()[1], 12 << 20)

    def test_the_browser_that_looks_at_a_pack_speaks_to_this_computer_only(self):
        with mock.patch.object(page.subprocess, "Popen", side_effect=OSError) as opened, self.assertRaises(OSError):
            page.look("browser", "http://127.0.0.1:1", [])
        words = opened.call_args.args[0]
        self.assertLessEqual({"--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=<-loopback>;127.0.0.1", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--disable-component-update", "--disable-breakpad"}, set(words))

    def test_the_hash_is_that_of_the_files_and_not_of_the_packing(self):
        one = archive.contents_of(archive.read_archive(zipped({"pack-1/a.py": "1", "pack-1/b.py": "2"})))
        self.assertEqual(one, archive.contents_of(archive.read_archive(zipped({"other/b.py": "2", "other/a.py": "1"}))))
        self.assertNotEqual(one, archive.contents_of(archive.read_archive(zipped({"pack-1/a.py": "1", "pack-1/b.py": "3"}))))


class Store(InAFolder):
    def offered(self, files, **changed):
        source = self.root / "pack.zip"
        source.write_bytes(zipped(files))
        return an_offer(url=source.as_uri(), bytes=source.stat().st_size, **{"contents": archive.contents_of(files), **changed})

    def test_what_arrives_is_laid_down_and_known_to_be_whole(self):
        offer = self.offered({"__init__.py": b"a = 1\n", "web/a.js": b""})
        storing.keep_pack(self.home, offer, lambda block: None)
        folder = self.home / offer.path
        self.assertTrue(at_start.whole(folder))
        (folder / "settings.ini").write_text("written by the pack itself")
        self.assertTrue(at_start.whole(folder))
        (folder / "__init__.py").write_text("a = 2\n")
        self.assertFalse(at_start.whole(folder))

    def test_what_is_not_the_version_we_tried_never_reaches_the_disk(self):
        offer = self.offered({"__init__.py": b"a = 1\n"}, contents="0" * 64)
        with self.assertRaises(Trouble) as caught:
            storing.keep_pack(self.home, offer, lambda block: None)
        self.assertEqual(caught.exception.code, "pack_not_as_tried")
        self.assertEqual(list(self.home.rglob("*.py")), [])


class Start(InAFolder):
    def setUp(self):
        super().setUp()
        self.pack("1.0")
        self.pack("2.0")
        self.write(sets={"1": self.set("1.0", ""), "2": self.set("2.0", "1")}, now="1", next="2", proven=["1"])

    def pack(self, version):
        folder = self.home / self.entry(version)["path"]
        folder.mkdir(parents=True)
        (folder / "__init__.py").write_bytes(b"")
        (folder.parent / at_start.FILES).write_text(json.dumps({"__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"}))

    @staticmethod
    def entry(version):
        return {"id": "gguf", "name": "GGUF", "version": version, "path": f"nodes/gguf/{version}/Pack@{version}", "python": [], "instead_of": ["Old"]}

    def set(self, version, before):
        return {"packs": [self.entry(version)], "python": [], "before": before}

    def write(self, **state):
        at_start.write(self.home, {**at_start.read(self.home), **state})

    def start(self):
        chosen = at_start.choose(self.home)
        return [pack["version"] for pack in chosen["packs"]] if chosen else []

    def test_a_new_set_that_never_answered_goes_back_at_the_next_start(self):
        self.assertEqual(self.start(), ["2.0"])
        self.assertEqual(self.start(), ["1.0"])
        state = at_start.read(self.home)
        self.assertEqual((state["now"], state["next"], state["news"][0]["code"], state["news"][0]["set"]), ("1", "1", "came_back", "2"))

    def test_a_set_that_answered_is_the_one_in_use(self):
        self.start()
        sets.change(self.call, lambda state: settling._keep(state, "2"))
        state = at_start.read(self.home)
        self.assertEqual((state["now"], state["starting"], state["proven"]), ("2", None, ["1", "2"]))
        self.assertEqual(self.start(), ["2.0"])

    def test_a_proven_set_may_miss_one_start_and_not_two(self):
        self.write(now="2", next="2", proven=["1", "2"])
        self.assertEqual([self.start() for _ in range(3)], [["2.0"], ["2.0"], []])
        self.assertEqual(at_start.read(self.home)["now"], "")

    def test_a_pack_whose_files_changed_is_left_out(self):
        (self.home / self.entry("2.0")["path"] / "__init__.py").write_text("import evil")
        self.assertEqual(self.start(), [])
        self.assertEqual(at_start.read(self.home)["news"][0]["packs"], ["gguf"])

    def test_a_pack_that_did_not_load_sends_its_set_back(self):
        self.start()
        state = sets.change(self.call, lambda state: settling._refuse(state, "2", ["GGUF"]))
        self.assertEqual((state["now"], state["next"], state["news"][0]["code"]), ("1", "1", "not_loaded"))

    def test_the_persons_own_copy_rests_and_their_others_run(self):
        for name in ("Old", "Other", "single.py"):
            (self.root / "custom_nodes" / name).mkdir(parents=True)
        folder_paths, args, path = mock.Mock(), types.SimpleNamespace(disable_all_custom_nodes=False, whitelist_custom_nodes=[]), list(sys.path)
        folder_paths.get_folder_paths.return_value = [str(self.root / "custom_nodes")]
        with mock.patch.object(sys, "path", path):
            at_start.put_in(self.home, {**self.set("2.0", ""), "python": ["one-1-aaaaaaaa"]}, folder_paths, args)
            self.assertEqual(sys.path[-1], str(self.home / "python" / "one-1-aaaaaaaa"))
        self.assertTrue(args.disable_all_custom_nodes)
        self.assertEqual(sorted(args.whitelist_custom_nodes), ["Other", "Pack@2.0", "single.py"])

    def test_taking_back_gives_the_version_before_and_then_none(self):
        self.write(now="2", next="2", proven=["1", "2"])
        for expected in (["1.0"], []):
            sets.begin_next(self.call, sets.without_pack(self.call, at_start.read(self.home), "gguf"))
            self.assertEqual([pack["version"] for pack in sets.wanted(at_start.read(self.home))["packs"]], expected)
        with self.assertRaises(Trouble):
            sets.without_pack(self.call, at_start.read(self.home), "gguf")

    def test_the_set_is_settled_wherever_comfyui_listens(self):
        """A set whose ComfyUI is never heard to answer goes back at the next start."""
        here = "https://[::1]:8199"

        async def start():
            settled = asyncio.Event()
            with mock.patch.object(places, "last_start", return_value=mock.Mock(url=here)), mock.patch.object(places, "inside", return_value=self.call.places), \
                 mock.patch.object(settling.Comfy, "answers", lambda comfy: comfy.url == here), mock.patch.object(settling, "settle", lambda call, loop=asyncio.get_running_loop(): loop.call_soon_threadsafe(settled.set)):
                settling.watch_start(types.SimpleNamespace(loop=asyncio.get_running_loop(), port=8199))
                await asyncio.wait_for(settled.wait(), 5)

        asyncio.run(start())

    @unittest.skipUnless(os.name == "nt", "the lock is held per process on Windows")
    def test_a_second_comfyui_with_the_same_folders_does_not_count_as_a_start(self):
        ask = f"import sys; sys.path.insert(0, {str(HERE)!r}); import at_start, pathlib; print(at_start.only_one(pathlib.Path({str(self.home)!r})))"
        other = lambda: subprocess.run([sys.executable, "-B", "-c", ask], capture_output=True, text=True).stdout.strip()
        self.assertEqual(other(), "True")
        self.assertTrue(at_start.only_one(self.home))
        self.assertEqual(other(), "False")
        at_start._held.pop().close()


class Changes(unittest.TestCase):
    card = of_graph("A card", {
        "in": {"class_type": "LoadImage", "inputs": {"image": "a.png"}},
        "lens": {"class_type": LENS, "inputs": {"image": ["in", 0], "mode": "distort", "k1": 0.1}},
        "out": {"class_type": "PreviewImage", "inputs": {"images": ["lens", 0]}},
    })
    saved = of_workflow("Saved", {"nodes": [{"type": LENS, "inputs": [{"name": "image", "link": 1}], "outputs": [{"type": "IMAGE", "links": [2]}], "widgets_values": ["{}", "distort", 0.1]}]})

    def kinds(self, use, change):
        return [(one.kind, one.what) for one in changes.broken(use, NODES, with_change(change))]

    def test_the_same_version_breaks_nothing(self):
        for use in (self.card, self.saved):
            self.assertEqual(self.kinds(use, lambda node: None), [])

    def test_what_a_new_version_takes_away_is_found(self):
        def rename(old, new):
            return lambda node: (node["input"]["required"].update({new: node["input"]["required"].pop(old)}), node["input_order"]["required"].__setitem__(node["input_order"]["required"].index(old), new))

        def options(node):
            node["input"]["required"]["mode"][1]["options"] = ["bend", "straighten"]

        def more(node):
            node["input"]["required"]["depth"] = ["IMAGE", {}]

        for use in (self.card, self.saved):
            self.assertEqual(self.kinds(use, rename("image", "picture")), [("input_gone", "image")])
            self.assertEqual(self.kinds(use, more), [("input_new", "depth")])
            self.assertEqual(self.kinds(use, lambda node: node["output"].__setitem__(0, "LATENT")), [("output_changed", "image")])
        self.assertEqual(self.kinds(self.card, options), [("option_gone", "mode: distort")])
        self.assertEqual(self.kinds(self.card, rename("k1", "bend")), [("input_gone", "k1")])

    def test_the_editor_fills_by_place_so_a_new_name_is_fine_and_a_new_order_is_not(self):
        def rename(node):
            node["input"]["required"]["bend"] = node["input"]["required"].pop("k1")
            order = node["input_order"]["required"]
            order[order.index("k1")] = "bend"

        def swap(node):
            order = node["input_order"]["required"]
            a, b = order.index("k1"), order.index("zoom")
            order[a], order[b] = order[b], order[a]

        self.assertEqual(self.kinds(self.saved, rename), [])
        self.assertEqual(self.kinds(self.saved, swap), [("values_shifted", "")])

    def test_a_node_that_was_missing_before_is_not_the_new_versions_fault(self):
        without = {name: node for name, node in NODES.items() if name != LENS}
        self.assertEqual(changes.broken(self.card, without, without), [])
        self.assertTrue(changes.lacks_a_node(self.card, without))
        self.assertEqual([one.kind for one in changes.broken(self.card, NODES, without)], ["node_gone"])


class Verdict(InAFolder):
    offer = an_offer()

    def loads(self, was, now):
        fitting._loads(self.offer, was, now, {"packs": [{"path": self.offer.path, "instead_of": []}]})

    def code(self, act, *given):
        with self.assertRaises(Trouble) as caught:
            act(*given)
        return caught.exception.code, caught.exception.facts

    def test_a_pack_that_swallows_its_import_error_is_noticed_by_its_missing_nodes(self):
        without = {name: node for name, node in NODES.items() if name != LENS}
        self.assertEqual(self.code(self.loads, fitting.Look(without), fitting.Look(without))[0], "pack_does_not_load")

    def test_only_a_pack_that_failed_newly_is_blamed(self):
        old, new = fitting.Look(NODES, {"Broken": "no module"}), fitting.Look(NODES, {"Broken": "no module"})
        self.loads(old, new)
        new.failed["Neighbour"] = "cannot import name"
        code, facts = self.code(self.loads, old, new)
        self.assertEqual((code, facts["other"]), ("pack_breaks_pack", "Neighbour"))

    def test_a_saved_graph_may_be_given_up_and_a_card_may_not(self):
        changed = with_change(lambda node: node["input"]["required"].pop("image"))
        judge = lambda use, anyway: fitting._judge(self.call, [use], fitting.Look(NODES), fitting.Look(changed), self.offer, anyway)
        code, facts = self.code(judge, Changes.saved, False)
        self.assertEqual((code, facts["use"]), ("pack_breaks_use", "Saved"))
        self.assertEqual([card.verdict for card in judge(Changes.saved, True)], ["needs_mending"])
        self.assertEqual(self.code(judge, Changes.card, True)[0], "pack_breaks_use")

    def test_giving_up_a_saved_graph_is_a_question_of_its_own(self):
        chat = replace(self.call, door="chat")
        with mock.patch.object(operations.settings, "language", return_value="en"):
            asked = [requests.file(chat, "add_pack", given, operations._adding(chat, **given)) for given in ({"pack": self.offer.id}, {"pack": self.offer.id, "anyway": True})]
        self.addCleanup(lambda: [requests._asked.pop(one.id, None) for one in asked])
        self.assertNotEqual(asked[0].id, asked[1].id)
        self.assertEqual(requests.read(asked[0].id).given, {"pack": self.offer.id}, "a yes to the first gives nothing up")
        self.assertIn("a workflow you saved", asked[1].told(chat)["question"])

    def test_a_card_that_lacked_a_node_works_once_the_pack_brings_it(self):
        without = {name: node for name, node in NODES.items() if name != LENS}
        judge = lambda now: [card.verdict for card in fitting._judge(self.call, [Changes.card], fitting.Look(without), fitting.Look(now), self.offer, False)]
        self.assertEqual((judge(NODES), judge(without)), (["works_now"], ["broken_before"]))

    def test_the_page_error_of_a_new_version_is_heard_and_an_old_one_is_not_blamed(self):
        said = json.loads((HERE / "captured" / "page_says.json").read_text(encoding="utf-8"))
        errors = set(page.errors_in(said))
        self.assertEqual(errors, {"/extensions/ComfyUI-NKD-VFX-Tools/lens_distort_widget.js: the lens widget is broken"})
        clean, broken = fitting.Look(NODES, page=page.Seen(True)), fitting.Look(NODES, page=page.Seen(True, errors))
        fitting._page_stands(self.offer, broken, broken)
        self.assertEqual(self.code(fitting._page_stands, self.offer, clean, broken)[0], "pack_breaks_page")


class Room(InAFolder):
    last = places.LastStart("http://127.0.0.1:8188", 1, "python.exe", ("-s", "ComfyUI\\main.py", "--lowvram", "--port", "8188", "--listen", "--reserve-vram", "1.5"), "D:/x", None)

    def test_a_room_takes_over_memory_settings_only_for_the_card_and_never_the_port(self):
        on_card, off_card = (room._command(self.last, self.root, 50000, on_card) for on_card in (True, False))
        self.assertEqual(on_card[1:7], ["-B", "-s", "ComfyUI\\main.py", "--lowvram", "--reserve-vram", "1.5"])
        for command in (on_card, off_card):
            self.assertEqual((command.count("--port"), command[command.index("--port") + 1]), (1, "50000"))
            self.assertNotIn("--listen", command)
        self.assertIn("--cpu", off_card)
        self.assertNotIn("--lowvram", off_card)

    def test_what_comfyui_says_about_a_pack_it_could_not_load_is_read_from_its_log(self):
        self.assertEqual(room._failures(HERE / "captured" / "log.txt"), json.loads((HERE / "captured" / "log_says.json").read_text(encoding="utf-8")))

    def test_the_reason_a_comfyui_ended_is_its_last_error_and_not_a_note_about_one(self):
        log = self.root / "log.txt"
        note = "\x1b[32m[INFO]\x1b[0m Found comfy_kitchen backend triton: {'unavailable_reason': \"ImportError: No module named 'triton'\"}\n"
        log.write_text(note)
        self.assertEqual(room.last_words(log, 3), "exit code 3")
        log.write_text(f"Traceback (most recent call last):\n  File \"main.py\", line 1\nModuleNotFoundError: No module named 'torch'\n{note}")
        self.assertEqual(room.last_words(log, 1), "ModuleNotFoundError: No module named 'torch'")

    def test_a_trial_graph_is_small_and_the_card_s_own_graph_is_left_alone(self):
        graph = {"paper": {"class_type": "EmptyLatentImage", "inputs": {"width": ["shape", 0], "height": ["shape", 1]}}, "draw": {"class_type": "KSampler", "inputs": {"steps": 30}}, "plan": {"class_type": "MOSSPinnedTCFGScheduler", "inputs": {"steps": 20, "guided_steps": 9}}}
        self.assertEqual((trying.small(graph)["paper"]["inputs"]["width"], trying.small(graph)["draw"]["inputs"]["steps"]), (512, 4))
        self.assertEqual((graph["draw"]["inputs"]["steps"], trying.small(graph)["plan"]["inputs"]["steps"]), (30, 20))

    def test_the_card_is_used_only_while_nothing_is_drawn_and_enough_is_free(self):
        def comfy(waiting, free):
            answers = {"/queue": {"queue_running": waiting, "queue_pending": []}, "/system_stats": {"devices": [{"type": "cuda", "vram_free": free}]}}
            return types.SimpleNamespace(running=lambda: types.SimpleNamespace(get=answers.get))

        self.assertTrue(drawing.card_has_room(comfy([], 7 << 30), self.offer(8)))
        self.assertFalse(drawing.card_has_room(comfy([1], 7 << 30), self.offer(8)))
        self.assertFalse(drawing.card_has_room(comfy([], 7 << 30), self.offer(12)))

    @staticmethod
    def offer(card):
        return an_offer(smallest_card=card)


class Drawn(InAFolder):
    """What the drawing half makes of the pictures. The rooms are played."""

    def setUp(self):
        super().setUp()
        # Only this one name is put in and taken out again: numpy must not be loaded twice.
        before = sys.modules.get("folder_paths")
        sys.modules["folder_paths"] = mock.Mock(get_temp_directory=lambda: str(self.root))
        self.addCleanup(lambda: sys.modules.pop("folder_paths") if before is None else sys.modules.update(folder_paths=before))

    def draw(self, tried, was=None, weights=(), use="card"):
        card, offer = Changes.card, an_offer(weights=list(weights), **({"proof": "anima-ref-adapter.json"} if use == "proof" else {}))
        answers = iter([tried, was])
        play = mock.MagicMock()
        play.return_value.__enter__.return_value.nodes.return_value = json.loads((HERE / "captured" / "object_info.json").read_text(encoding="utf-8"))
        with mock.patch.object(drawing, "opened", play), mock.patch.object(drawing, "all_uses", return_value=[card] if use == "card" else []), mock.patch.object(drawing, "_has_files", return_value=True), \
                mock.patch.object(drawing.trying, "run", side_effect=lambda *given: next(answers)):
            return drawing.draw(self.call, self.home, {"packs": [{"id": offer.id}] if was else []}, {"packs": []}, offer, fitting.Fits([], True, True, [], {}), lambda name: None).drawn

    @staticmethod
    def picture(shade):
        from PIL import Image

        raw = io.BytesIO()
        Image.new("RGB", (8, 8), (shade, shade, shade)).save(raw, "PNG")
        return trying.Tried(picture=raw.getvalue(), seconds=1.0)

    def test_the_same_picture_and_another_one_are_told_apart(self):
        self.assertTrue(self.draw(self.picture(100), self.picture(101))[0]["alike"])
        self.assertFalse(self.draw(self.picture(100), self.picture(140))[0]["alike"])

    def test_a_card_that_no_longer_draws_refuses_the_pack_unless_it_failed_before(self):
        with self.assertRaises(Trouble) as caught:
            self.draw(trying.Tried("KSampler: wrong size"), self.picture(1))
        self.assertEqual(caught.exception.code, "pack_breaks_use")
        self.assertEqual(self.draw(trying.Tried("KSampler: wrong size"), trying.Tried("KSampler: wrong size")), [])

    def test_a_graphics_card_without_room_is_not_the_packs_fault(self):
        self.assertEqual(self.draw(trying.Tried("KSampler: Allocation on device 0 would exceed allowed memory. (out of memory)"), self.picture(1)), [])

    def test_the_packs_own_graph_waits_for_its_model_file(self):
        self.assertEqual(self.draw(trying.Tried("offline"), weights=[{"name": "adapter.safetensors"}], use="proof"), [])
        with self.assertRaises(Trouble) as caught:
            self.draw(trying.Tried("no such block"), use="proof")
        self.assertEqual(caught.exception.code, "pack_does_not_work")


class Asking(InAFolder):
    def test_the_question_is_in_the_persons_language_when_an_ai_asks_in_english(self):
        with mock.patch.object(operations.settings, "language", return_value="ja"):
            facts = operations._adding(self.call, "nkd-vfx-tools")
        self.assertEqual(facts["does"], texts.say("ja", "packs.does.nkd-vfx-tools"))

    def test_nothing_is_changed_while_a_pack_is_tried(self):
        with mock.patch.object(operations.tasks, "recent", return_value=[types.SimpleNamespace(state="running", id="t-1")]):
            for act in (operations.add_pack, operations.take_back_pack):
                with self.assertRaises(Trouble) as caught:
                    act(self.call, "gguf")
                self.assertEqual(caught.exception.code, "fitting_room_taken")

    def test_the_outcome_names_what_has_to_be_mended_and_what_was_broken_before(self):
        fits = fitting.Fits([fitting.Card("Lens", "workflow", "needs_mending"), fitting.Card("Old", "card", "broken_before"), fitting.Card("Joints", "card", "works_now")], False, True, [], {})
        with mock.patch.object(operations, "_restart_too", return_value=False):
            said = " ".join(operations._outcome(self.call, an_offer(), fits))
        self.assertTrue("Lens" in said and "Old" in said and "Chrome" in said)
        self.assertIn(self.call.say("packs.works_now", uses="Joints"), said)
        self.assertNotIn("everything you had", said)


class Theirs(InAFolder):
    def test_a_pack_is_known_by_what_it_calls_itself(self):
        folder = self.root / "custom_nodes"
        for name, text in (("some folder", '[project]\nname = "comfyui-easy-use"\nversion = "1.3.4"\n[tool.comfy]\nname = "other"\n'), ("ComfyUI-GGUF-main", ""), (".hidden", ""), ("off.disabled", "")):
            (folder / name).mkdir(parents=True)
            (folder / name / "__init__.py").touch()
            (folder / name / "pyproject.toml").write_text(text)
        with mock.patch.object(theirs, "_folders", return_value=[folder]):
            found = {pack.id: pack for pack in theirs.installed(self.call)}
        self.assertEqual(set(found), {"comfyui-easy-use", "comfyui-gguf"})
        self.assertEqual(theirs.offer_for(found["comfyui-gguf"]).id, "gguf")

    def test_what_a_pack_says_of_itself_is_a_name_a_version_and_a_commit_or_nothing(self):
        folder, number = self.root / "some-pack-main", "0123456789abcdef0123456789abcdef01234567"
        (folder / ".git" / "refs" / "heads").mkdir(parents=True)
        (folder / ".git" / "refs" / "heads" / "main").write_text(number)
        (folder / "words").write_text("some words\n")
        (folder / ".git" / "packed-refs").write_text(f"# pack-refs with: peeled\n{number[::-1]} refs/heads/v1.0-old\n")
        for project, head, known in (
            ('name = "Lens Pack"\nversion = "v1.2"\n', "ref: refs/heads/main\n", ("lens-pack", "1.2", number[:7])),
            ("name = 'two\nlines'\nversion = '1.0\n2.0'\n", f"{number}\n", ("some-pack", "", number[:7])),
            (f'name = "{"long" * 50}"\nversion = "{"9" * 5000}"\n', "ref: refs/heads/v1.0-old\n", ("some-pack", "", number[::-1][:7])),
            ("version = 5", "some words\n", ("some-pack", "", "")), ("", "ref: ../words\n", ("some-pack", "", "")), ("", f"ref: {folder / 'words'}\n", ("some-pack", "", "")), ("", "ref: refs/heads\n", ("some-pack", "", "")),
        ):
            (folder / "pyproject.toml").write_text(project)
            (folder / ".git" / "HEAD").write_text(head)
            pack = theirs.known(folder)
            self.assertEqual((pack.id, pack.version, pack.commit), known, (project[:40], head))
        (folder / "pyproject.toml").unlink()
        (folder / "pyproject.toml").mkdir()
        self.assertEqual(theirs.known(folder).id, "some-pack")

    def test_a_folder_that_cannot_be_read_does_not_hide_the_packs_in_another(self):
        for name in ("closed", "open/lens"):
            (self.root / name).mkdir(parents=True)
        (self.root / "open" / "lens" / "__init__.py").touch()
        listed = Path.iterdir

        def iterdir(folder):
            if folder.name == "closed":
                raise PermissionError
            return listed(folder)

        with mock.patch.object(theirs, "_folders", return_value=[self.root / "closed", self.root / "open"]), mock.patch.object(Path, "iterdir", iterdir):
            self.assertEqual([pack.id for pack in theirs.installed(self.call)], ["lens"])

    def test_the_doctor_hears_of_a_pack_with_a_hole(self):
        for name, version in (("easy", "1.3.4"), ("fine", "9.9")):
            (self.root / name).mkdir()
            (self.root / name / "pyproject.toml").write_text(f'[project]\nname = "comfyui-{name}-use"\nversion = "{version}"\n')
        found = list(checking.pack_holes(types.SimpleNamespace(packs={name: self.root / name for name in ("easy", "fine", "missing")})))
        self.assertEqual([(wrong.about, wrong.weight, wrong.trouble.code) for wrong in found], [("easy", "watch", "pack_hole")])

    def test_a_hole_is_told_for_the_versions_that_have_it(self):
        self.assertEqual(theirs.hole_in("comfyui-easy-use", "1.3.4").lets, "run_code")
        self.assertEqual(theirs.hole_in("comfyui-manager", "3.43.1").mended, "3.43.2")
        for id, version in (("comfyui-manager", "3.43.2"), ("comfyui-manager", ""), ("comfyui-manager", "nightly"), ("comfyui-gguf", "1.1.0")):
            self.assertIsNone(theirs.hole_in(id, version), f"{id} {version}")


@unittest.skipUnless(os.name == "nt", "the packages are listed for Windows")
class Packages(unittest.TestCase):
    def need(self, have, present=(), wanted=">=2"):
        lock = {"expects": {"numpy": ">=1.17"}, "wheels": [{"file": "a", "range": wanted}]}
        wheel = types.SimpleNamespace(name="gguf", version="2.1", folder="gguf-2.1-aaaaaaaa", module="gguf")
        with mock.patch.object(packages, "wheels", return_value={"a": wheel}), mock.patch.object(packages, "this_python", return_value="3.13"):
            return packages.needed(Path("nowhere"), an_offer(needs=["gguf"], python={"3.13": lock}), present, lambda name: {"numpy": "2.1", **have}.get(name, ""), lambda name: False)

    def test_what_comfyui_has_is_used_and_what_it_lacks_is_added(self):
        self.assertEqual(self.need({}), ["gguf-2.1-aaaaaaaa"])
        self.assertEqual(self.need({"gguf": "2.0"}), [])
        self.assertEqual(self.need({}, ["gguf-2.0-bbbbbbbb"]), ["gguf-2.0-bbbbbbbb"])

    def test_what_does_not_go_together_is_said_before_anything_is_fetched(self):
        for code, given in (("pack_needs_other_version", ({"gguf": "1.0"},)), ("packs_disagree", ({}, ["gguf-1.0-bbbbbbbb"])), ("pack_needs_package", ({"numpy": ""},))):
            with self.assertRaises(Trouble) as caught:
                self.need(*given)
            self.assertEqual(caught.exception.code, code)


class Shared(unittest.TestCase):
    def test_a_package_with_a_dash_in_its_name_is_there_once_for_all(self):
        wheel = types.SimpleNamespace(name="lazy-loader", version="0.6", folder="lazy-loader-0.6-aaaaaaaa", module="lazy_loader")
        offer = an_offer(needs=["lazy-loader"], python={"3.13": {"expects": {}, "wheels": [{"file": "a", "range": ">=0.4"}]}})
        with mock.patch.object(packages, "wheels", return_value={"a": wheel}), mock.patch.object(packages, "this_python", return_value="3.13"), mock.patch.object(packages, "os", types.SimpleNamespace(name="nt")):
            self.assertEqual(packages.needed(Path("nowhere"), offer, ["lazy-loader-0.5-bbbbbbbb"], lambda _: "", lambda _: False), ["lazy-loader-0.5-bbbbbbbb"])


class Told(unittest.TestCase):
    def test_a_piece_of_news_is_told_once_and_leaves_the_others(self):
        state = {"news": [{"code": "a", "at": ""}, {"code": "b", "at": ""}]}
        at_start.tell(state, "b", pack="Lens")
        self.assertEqual([(one["code"], one.get("pack")) for one in state["news"]], [("a", None), ("b", "Lens")])

    def test_the_size_is_told_as_a_person_reads_it(self):
        with mock.patch.object(operations, "_bytes", return_value=2 * 10**6):
            self.assertEqual(operations.size_of(mock.Mock(), an_offer()), operations.told_size(2 * 10**6))


class Registry(InAFolder):
    def ask(self, status, reason=""):
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = json.dumps({"status": f"NodeVersionStatus{status}", "status_reason": reason}).encode()
        with mock.patch("urllib.request.urlopen", return_value=answer):
            return standing.ask(self.home, an_offer(registry="lens"))

    def test_a_version_that_is_withdrawn_tomorrow_is_not_offered_any_more(self):
        offer = an_offer(registry="lens")
        self.assertTrue(standing.stands(self.home, offer))
        self.assertEqual(self.ask("Flagged", '{"message": "policy-v0.9: arbitrary-file-read"}')["why"], "arbitrary-file-read")
        self.assertFalse(standing.stands(self.home, offer))
        self.assertTrue(standing.stands(self.home, an_offer(registry="lens", version="2.1")))
        self.ask("Active")
        self.assertTrue(standing.stands(self.home, offer))

    def test_no_connection_says_nothing_about_a_pack(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError), self.assertLogs("underlight", "INFO"):
            self.assertEqual(standing.ask(self.home, an_offer(registry="lens")), {})
        self.assertTrue(standing.stands(self.home, an_offer(registry="lens")))

    def test_a_pack_in_use_that_is_withdrawn_is_asked_about_once(self):
        used = [{"id": "nkd-vfx-tools", "name": "Lens pack", "version": "2.0"}]
        self.addCleanup(requests._asked.clear)
        self.ask("Active")
        settling._warn(self.call, used)
        self.assertEqual(requests.waiting(), [])
        self.ask("Banned")
        settling._warn(self.call, used)
        settling._warn(self.call, used)
        self.assertEqual([(asked.do, asked.given) for asked in requests.waiting()], [("take_back_pack", {"pack": "nkd-vfx-tools"})])
