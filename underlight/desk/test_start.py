"""How much stands before the first view of the desk. Every page a person opens waits for this, so it may shrink and not grow by the way."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    from underlight.hub.http_door import front_of
except ImportError:
    front_of = None

PAGE = Path(__file__).with_name("page")
FONTS = PAGE.parents[1] / "fonts"
SCRIPTS, KILOBYTES = 190, 1110
"""Just above the 186 scripts and 1060 KB of today."""
ROOM = "Bring in what only one tool needs with `import()` when that tool opens, as `desk/page/outside.js` does. Raise the number only for what every first view shows."


def file_of(address: str) -> Path:
    found = re.fullmatch(r"/underlight/(page|fonts)(?:@\w+)?/(.+)", address)
    assert found, address
    folder, name = found.groups()
    return {"page": PAGE, "fonts": FONTS}[folder] / name


def first(pattern: str, text: str, flags: re.RegexFlag) -> re.Match[str]:
    found = re.search(pattern, text, flags)
    assert found, f"there is no {pattern} any more"
    return found


@unittest.skipUnless(front_of, "needs aiohttp")
class Start(unittest.TestCase):
    def ahead(self, page: str) -> set[Path]:
        assert front_of
        return {file_of(address).resolve() for address in re.findall(r'<link rel="modulepreload" href="([^"]+)"', front_of(PAGE / page).text or "")}

    def test_every_script_of_the_start_is_named_in_the_head(self):
        """Without that a browser finds them one layer after the other, and there are nine."""
        for page in ("index.html", "training/index.html"):
            ahead = self.ahead(page)
            named = {file_of(address).resolve() for address in re.findall(r'<script type="module" src="([^"]+)"', (PAGE / page).read_text("utf-8"))}
            wanted = named | {
                (file_of(told) if told.startswith("/") else script.parent / told).resolve()
                for script in ahead for told in re.findall(r"""^(?:import|export)\s[^;'"=]*?['"]([^'"]+\.js)['"]""", script.read_text("utf-8"), re.M)
            }
            self.assertEqual({path.name for path in wanted - ahead}, set(), f"{page}: `scripts_of` in hub/http_door.py does not find these, so the browser asks for them late")
            self.assertEqual({path.name for path in ahead - wanted}, set(), f"{page}: named ahead and used by nobody")

    def test_the_start_does_not_grow(self):
        ahead = self.ahead("index.html")
        size = sum(len(path.read_bytes().replace(b"\r\n", b"\n")) for path in ahead) / 1024
        self.assertLessEqual(len(ahead), SCRIPTS, f"the desk begins with {len(ahead)} scripts. {ROOM}")
        self.assertLessEqual(size, KILOBYTES, f"the desk begins with {size:.0f} KB of scripts. {ROOM}")

    def test_the_letters_named_ahead_are_there(self):
        from underlight.desk import door
        from underlight.hub import texts

        assert front_of

        for language in texts.LANGUAGES:
            _, letters = door.ahead(None, language)  # type: ignore[arg-type]
            page = front_of(PAGE / "index.html", language, letters).text or ""
            self.assertIn(f'<html lang="{language}"', page)
            self.assertIn(f'href="/underlight/texts/{language}"', page)
            for name in letters:
                self.assertRegex(page, rf"/files/{name}\.woff2", "this typeface is called otherwise now, and the words of the first view wait for it")

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_one_round_of_questions_stands_before_the_first_view(self):
        """All answers come at once and only when nobody has anything left to ask, so every round is a question that waited for the answer of another."""
        html = (PAGE / "index.html").read_text("utf-8")
        head = first(r"<script>(\{\n.*?)</script>", html, re.S)[1]
        fetched = re.findall(r'<link rel="preload" href="([^"]+)" as="fetch"', html)
        desk, cast = (PAGE / "desk.js").read_text("utf-8"), (PAGE / "cast" / "cast.js").read_text("utf-8")
        parts = [first(rf"^(?:export )?async function {name}\(\) \{{.*?^\}}", text, re.M | re.S)[0].removeprefix("export ") for name, text in (("open", desk), ("askQuestions", desk), ("people", cast))]
        code = """
            const PAGE = { language: 'en', cards: [{ id: 'a', takes: { idea: 'words' } }], guest: {}, asks: [], sheets: [], sheet: null, tasks: [], drawing: [], models: [] }
            const says = path => path.includes('/texts/') ? { language: 'en', texts: { a: 'a' } } : path.endsWith('/operations') ? [{ name: 'list_cast' }] : { ok: true, result: path.includes('open_page') ? PAGE : { requests: [], cast: [] } }
            const rounds = [], ahead = {}
            let waiting = []
            globalThis.location = { hash: '', search: '', href: 'http://127.0.0.1:8188/underlight/' }
            const classes = new Set(['opening'])
            globalThis.document = { documentElement: { lang: 'en' }, getElementById: () => null, body: { classList: { remove: name => classes.delete(name) } } }
            const goes = path => new Promise(done => waiting.push([path, () => done({ ok: true, json: async () => says(path) })]))
            globalThis.fetch = path => { const its = ahead[path]; delete ahead[path]; return its ?? goes(path) }
            for (const path of FETCHED) ahead[path] = goes(path)
            globalThis.window = globalThis
            new Function(HEAD)()
            const [server, soon] = [await import('./server.js'), await import('./soon.js')]
            const known = { ...server, ...soon, desk: { cards: [], offers: new Set(), heard: {} }, openings: 0, seen: new Map(), known: [], names: [], onlyWords: () => true, followTop() {} }
            const all = new Proxy(known, { has: (_, name) => typeof name === 'string' && !(name in globalThis), get: (its, name) => name === Symbol.unscopables ? undefined : name in its ? its[name] : () => null })
            const opened = new Function('all', `with (all) { ${PARTS}; return open() }`)(all)
            let failed = null
            opened.catch(error => { failed = error })
            while (classes.has('opening') && !failed && rounds.length < 9) {
                await new Promise(done => setTimeout(done, 20))
                if (!classes.has('opening')) break
                const now = waiting
                waiting = []
                rounds.push(now.map(([path]) => path.split('?')[0].split('/').slice(-2).join('/')))
                for (const [, answer] of now) answer()
            }
            if (failed) throw failed
            console.log(JSON.stringify(rounds.filter(round => round.length)))
        """
        for name, value in (("HEAD", head), ("FETCHED", fetched), ("PARTS", "\n".join(parts))):
            code = code.replace(f"({name})", f"({json.dumps(value)})").replace(f"of {name})", f"of {json.dumps(value)})").replace(f"${{{name}}}", f"${{{json.dumps(value)}}}")
        with tempfile.TemporaryDirectory() as folder:
            for script in ("server.js", "soon.js"):
                shutil.copy(PAGE / script, folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(code, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, encoding="utf-8", timeout=60, check=False)
        self.assertEqual(done.stderr, "")
        rounds = json.loads(done.stdout)
        self.assertEqual(len(rounds), 1, f"questions stand one behind the other before the desk is seen: {rounds}. Send them ahead in the head of index.html and take them with `sentAhead`")
        self.assertIn("do/open_page", rounds[0])

    def test_what_is_sent_ahead_is_what_the_page_takes(self):
        sent = set(re.findall(r"\bsent\('(\w+)'", (PAGE / "index.html").read_text("utf-8")))
        taken = {name for script in PAGE.rglob("*.js") for name in re.findall(r"\bsentAhead\('(\w+)'\)", script.read_text("utf-8"))}
        self.assertEqual(sent, taken, "a question sent ahead and never taken is asked twice")
        self.assertIn("list_drawn", sent, "the pictures of the first view are known only once this is answered")


if __name__ == "__main__":
    unittest.main()
