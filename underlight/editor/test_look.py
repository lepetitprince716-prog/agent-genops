import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
CODE = {path.name: path.read_text(encoding="utf-8") for path in HERE.glob("*.*") if path.suffix in (".js", ".css")}
READABLE = 5.5
# ink, and the papers it is written on
WRITTEN = {
    "ink": ("sheet", "well", "bar", "barWell"), "soft": ("sheet", "well", "bar", "barWell"), "litInk": ("lit",), "litSoft": ("lit",),
    "drawInk": ("drawNear", "drawFar"), "youInk": ("you", "youOff"), "keyOffInk": ("keyOff",), "wrongInk": ("wrong",),
}
SKINS = """
import { SKINS } from './skins.js'
import { skinFromPicture } from './from_picture.js'
const SIDE = 96
const picture = colour => ({ getContext: () => ({ drawImage() {}, getImageData: () => ({ data: Array.from({ length: SIDE * SIDE }, (_, at) => [...colour(at % SIDE, at / SIDE | 0), 255]).flat() }) }) })
const made = {}
for (const [name, colour] of Object.entries({
  night: (x, y) => x > 60 && y > 60 ? [250, 190, 80] : [8, 14 + y / 4, 40 + y], snow: (x, y) => x + y > 170 ? [200, 30, 40] : [235, 240, 246], grey: () => [128, 128, 128], loud: (x, y) => [x * 2.6, y * 2.6, 255 - x * 2.6],
})) {
  globalThis.document = { createElement: () => picture(colour) }
  for (const dark of [true, false]) made[`${name} ${dark ? 'dark' : 'lit'}`] = skinFromPicture({}, { dark })
}
console.log(JSON.stringify({ ...SKINS, ...made }))
"""


def contrast(one, other):
    def light(colour):
        parts = [int(colour[at:at + 2], 16) / 255 for at in (1, 3, 5)]
        red, green, blue = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    dark, bright = sorted((light(one), light(other)))
    return (bright + 0.05) / (dark + 0.05)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Look(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json

        with tempfile.TemporaryDirectory() as folder:
            for name in ("skins.js", "from_picture.js", "oklab.js"):
                shutil.copy(HERE / name, folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(SKINS, encoding="utf-8")
            cls.skins = json.loads(subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, timeout=60, check=True).stdout)

    def test_every_skin_has_every_colour(self):
        for name, skin in self.skins.items():
            self.assertEqual(set(skin), set(self.skins["night"]), name)
            self.assertEqual([key for key, value in skin.items() if value is None or "NaN" in str(value)], [], name)

    def test_whatever_is_written_can_be_read_on_its_paper(self):
        for name, skin in self.skins.items():
            for ink, papers in WRITTEN.items():
                for paper in papers:
                    self.assertGreaterEqual(round(contrast(skin[ink], skin[paper]), 2), READABLE, f"{name}: {ink} on {paper}")

    def test_the_style_sheets_use_only_names_that_somebody_gives(self):
        given = {f"--ul-{name.lower()}" for name in self.skins["night"]} | set(re.findall(r"(--ul-[\w-]+)\s*:", "".join(CODE.values())))
        given |= {f"--ul-{name}{what}" for name in ("slot", "hole") for what in ("", "-glow", "-edge")} | {"--ul-tint"}
        given |= {f"--ul-{name}" for name in re.findall(r"\b(dx|dy|nx|ny|fw|fh|dw|dh|by)'", CODE["lamp.js"])} | set(re.findall(r"setProperty\('(--ul-[\w-]+)'", "".join(CODE.values())))
        for name in ("paper.css", "lamp.css", "quiet.css"):
            self.assertEqual(set(re.findall(r"var\((--ul-[\w-]+)", CODE[name])) - given, set(), name)

    def test_a_picture_keeps_its_own_colours(self):
        """Only paper goes dark. The one filter allowed on a picture draws the line around a circled place."""
        for name in CODE:
            if name.endswith(".css"):
                for rule, body in re.findall(r"([^{}]*\bimg\b[^{},]*)\{([^{}]*)\}", CODE[name]):
                    self.assertNotRegex(body, r"opacity|mix-blend-mode|filter: (?!url\(#ul-circled\))", f"{name}: {rule.strip()}")

    def test_nothing_is_dressed_while_the_look_is_off(self):
        """Without the mark on the page a rule may touch only elements of ours."""
        for name in ("paper.css", "lamp.css", "quiet.css"):
            plain = re.sub(r"/\*.*?\*/|@font-face \{.*?\}|@property .*?\}", "", CODE[name], flags=re.S)
            for rule in re.findall(r"(?:^|\n)(?:@media[^{]*\{ )?([^\s@&}][^{}]*)\{", plain):
                for each in re.split(r",\s*(?![^()]*\))", rule.strip()):
                    self.assertRegex(each, r"^:root\[data-u|^\.ul-", f"{name}: {each}")

    def test_every_rule_names_something_of_ours(self):
        """The sheets lie in ComfyUI's own page for everybody, among the nodes and menus of other packs."""
        for name, sheet in CODE.items():
            if name.endswith(".css"):
                for head in re.findall(r"([^{}]+)\{", re.sub(r"/\*.*?\*/|@keyframes ul-[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", sheet, flags=re.S)):
                    head = head.split(";")[-1].strip()
                    for each in re.split(r",\s*(?![^()]*(?:\([^()]*\)[^()]*)*\))", head) if head[0] != "@" and "&" not in head else []:
                        self.assertRegex(each, r"\[data-u(?:l-|nderlight)|\.(?:ul|underlight|knob)-", name)

    def test_no_rule_asks_the_whole_page_what_lies_in_it(self):
        """The browser would look again at every change of the page. ComfyUI warns of such a rule and names the file."""
        for name, code in CODE.items():
            self.assertNotRegex(re.sub(r"/\*.*?\*/", "", code, flags=re.S), r"(?:(?<![\w-])(?:html|body)|:root)(?:\[[^\]]*\]|:(?!has)[\w-]+(?:\([^()]*\))?|[.#][\w-]+)*:has\((?!\s*[>+~])", name)


if __name__ == "__main__":
    unittest.main()
