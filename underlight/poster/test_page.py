"""The two slips of the page in a real browser, with what the server would answer put into their hands."""
import json
import re
import unittest
from pathlib import Path

from underlight.hub.places import ForNow
from underlight.poster import BrowserNotFound, browser, find_browser, read_scene, voices
from underlight.poster.test_poster import block_font, hold_a_browser, poster_picture

PAGE = Path(__file__).resolve().parents[1] / "desk" / "page"
DOT = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='600' height='900'/%3E"
DRAG = """
  const drag = (on, from, by, catcher = on) => {
    const at = (type, x, y) => new PointerEvent(type, { bubbles: true, composed: true, cancelable: true, pointerId: 1, button: 0, clientX: x, clientY: y })
    catcher.setPointerCapture = () => {}
    on.dispatchEvent(at('pointerdown', ...from))
    catcher.dispatchEvent(at('pointermove', from[0] + by[0], from[1] + by[1]))
    catcher.dispatchEvent(at('pointerup', from[0] + by[0], from[1] + by[1]))
    catcher.dispatchEvent(at('lostpointercapture', from[0] + by[0], from[1] + by[1]))
  }
  const until = async done => { for (let n = 0; n < 400; n++) { const found = done(); if (found) return found; await new Promise(next => setTimeout(next, 20)) } throw new Error(`never: ${done}`) }
"""


class Slips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            find_browser()
        except BrowserNotFound:
            raise unittest.SkipTest("no Edge or Chrome on this computer") from None
        holder = ForNow(prefix="slips ")
        cls.addClassCleanup(holder.cleanup)
        cls.addClassCleanup(browser.finish_clearing, 30)
        hold_a_browser(cls, Path(holder.name))

    def seen(self, script, **files):
        """What `script` finds out in a page of 700 by 800."""
        parts = {str(path.relative_to(PAGE)).replace("\\", "/"): path for path in [*(PAGE / name for name in ("dom.js", "sign.js", "icons.js", "pens.js")), *(path for folder in ("lettering", "saving", "knobs", "tool") for path in (PAGE / folder).glob("*.*"))] if path.suffix in (".js", ".css") and path.name != "mount.js"}
        parts |= {f"underlight/fonts/{name}": PAGE.parents[1] / "fonts" / name for name in ("speaks.js", "roles.css")}
        html = '<!doctype html><meta charset="utf-8"><style>body{margin:0}#place{height:800px;width:700px}</style><div id="place"></div>'
        with browser.open_page(html, browser.Viewport(700, 800, 1), assets={**parts, **files}, work_dir=None, browser=None, timeout=60) as page:
            return json.loads(page.evaluate("(async () => {" + DRAG + script + "})().then(found => JSON.stringify(found))"))

    def test_words_are_written_a_poster_is_taken_and_a_line_is_typed_over_and_dragged(self):
        picture, _ = poster_picture(600, 400)
        faces = [{"id": f"{voice}-latin", "voice": voice, "scripts": ["latin"], "weight": 0, "url": "font.ttf", "ready": True, "bytes": 1} for voice in ("plain", "loud", "book")]
        taken = {"scene": read_scene(picture), "cutout": "", "voices": voices(), "faces": faces, "poster": None, "picture": DOT}
        found = self.seen(f"""
          const {{ lettering }} = await import('./lettering/lettering.js')
          let kept = null, gone = 0
          const host = lettering({{ language: 'en', say: key => key, size: String, away: () => gone++, take: async () => ({json.dumps(taken)}), fetchFonts: async () => true, keep: poster => {{ kept = poster }} }})
          document.getElementById('place').append(host)
          const root = host.shadowRoot, $ = id => root.querySelector(id)
          await until(() => $('.slip').matches(':not([hidden])') && root.styleSheets.length)
          const type = (field, words) => {{ field.value = words; field.dispatchEvent(new Event('input', {{ bubbles: true }})) }}
          await new Promise(next => setTimeout(next, 300))
          type($('.slip .title'), 'Night'); type($('.slip .when'), 'Friday')
          const cards = await until(() => root.querySelectorAll('.wall .card').length && [...root.querySelectorAll('.wall .card')])
          const words = cards.map(card => card.textContent)
          cards[0].click()
          const line = n => $(`.stage [data-number="${{n}}"]`), number = [...root.querySelectorAll('.stage .letters')].findIndex(one => one.textContent.includes('Friday'))
          const box = line(number).firstElementChild.getBoundingClientRect(), frame = $('.poster .frame').getBoundingClientRect()
          drag(line(number).firstElementChild, [box.left + 5, box.top + 5], [0, -3000], $('.stage'))
          const high = line(number).firstElementChild.getBoundingClientRect()
          type($('.hand textarea'), 'Sunday')
          await until(() => line(number).textContent.includes('Sunday'))
          const before = [$('.type').className, $('.inks').className]
          $('.inks button:nth-child(2)').click()
          type($('.inks input[type=color]'), '#ffd84a')
          $('#done').click()
          return {{ words, moved: box.top - high.top, over: frame.top - high.top, before, after: $('.inks').className, kept, gone, tall: $('.foot').getBoundingClientRect().bottom }}
        """, **{"lettering/font.ttf": block_font("NightFridaySun"), "font.ttf": block_font("NightFridaySun")})
        self.assertGreaterEqual(len(found["words"]), 1)
        for words in found["words"]:
            self.assertIn("Friday", words)
        self.assertGreater(found["moved"], 10)
        self.assertLess(found["over"], 1, "a line can be dragged off the picture")
        self.assertEqual((found["before"], found["after"]), (["type", "inks"], "inks yours"))
        self.assertIn("Sunday", found["kept"]["words"])
        self.assertIn("#ffd84a", json.dumps(found["kept"]).lower(), "a colour the picture does not have can be taken")
        self.assertEqual([len(found["kept"]["shown"]), found["gone"]], [1, 0])
        self.assertLessEqual(found["tall"], 801)

    def test_a_line_let_go_on_another_one_slides_beside_it(self):
        picture, _ = poster_picture(600, 400)
        faces = [{"id": f"{voice}-latin", "voice": voice, "scripts": ["latin"], "weight": 0, "url": "font.ttf", "ready": True, "bytes": 1} for voice in ("plain", "loud")]
        line = lambda role, words, size, y: {"role": role, "words": words, "voice": "loud", "way": "across", "align": "left", "loud": False, "ink": "#ffffff", "rows": [{"text": words, "size": size, "x": 100, "y": y}]}
        shown = {"look": "open", "voice": "loud", "script": "latin", "canvas": [1000, 1500], "at": [0, 0], "tall": 1500, "paper": "", "blocks": [line("title", "Night", 200, 400), line("when", "Friday", 60, 900), line("where", "Quay", 60, 1100)]}
        taken = {"scene": read_scene(picture), "cutout": "", "voices": voices(), "faces": faces, "poster": {"words": "title: Night\nwhen: Friday\nwhere: Quay", "shown": [shown]}, "picture": DOT}
        letters = block_font("NightFridayQuay")
        found = self.seen(f"""
          const {{ lettering }} = await import('./lettering/lettering.js')
          let kept = null
          const host = lettering({{ language: 'en', say: key => key, size: String, away: () => {{}}, take: async () => ({json.dumps(taken)}), fetchFonts: async () => true, keep: poster => {{ kept = poster }} }})
          document.getElementById('place').append(host)
          const root = host.shadowRoot, $ = id => root.querySelector(id)
          const typed = await until(() => $('.hand textarea'))
          const line = n => $(`.stage [data-number="${{n}}"] > span`).getBoundingClientRect()
          const from = line(2), to = line(1)
          drag($('.stage [data-number="2"] > span'), [from.left + 5, from.top + 5], [0, to.top + 12 - from.top], $('.stage'))
          $('#done').click()
          return {{ kept, unchecked: [...root.querySelectorAll('textarea')].every(field => !field.spellcheck) }}
        """, **{"lettering/font.ttf": letters, "font.ttf": letters})
        when, where = (found["kept"]["shown"][0]["blocks"][n]["rows"][0] for n in (1, 2))
        self.assertLess(where["y"], 1050)
        self.assertGreaterEqual(abs(where["y"] - when["y"]), 40, "a line lies on another one")
        self.assertTrue(found["unchecked"], "a red line under a name looks like a mistake on the poster")

    def test_the_first_word_about_the_lamp_covers_nobody(self):
        css = (PAGE / "lamp" / "lamp.css").read_text(encoding="utf-8").replace(":host", "body")
        room = re.search(r"hasRoomAbove = (.*)", (PAGE / "lamp" / "lamp.js").read_text(encoding="utf-8"))[1]
        html = f"<!doctype html><style>{css}\n.stage {{ width: 400px; height: 600px; aspect-ratio: auto }}</style><div class='stage'><p class='told beside'>Drag the lamp</p></div>"
        with browser.open_page(html, browser.Viewport(700, 800, 1), assets={}, work_dir=None, browser=None, timeout=60) as page:
            for y in (0.05, 0.12, 0.3, 0.6, 0.9):
                top, bottom = json.loads(page.evaluate(f"""(() => {{
                  const told = document.querySelector('.told'), stage = document.querySelector('.stage'), room = {room}
                  told.style.setProperty('--x', .2); told.style.setProperty('--y', {y})
                  told.classList.toggle('above', room({y}, stage.clientHeight))
                  const [one, all] = [told, stage].map(each => each.getBoundingClientRect())
                  return JSON.stringify([one.top - all.top, one.bottom - all.top])
                }})()"""))
                self.assertTrue(top >= 0 and (bottom < y * 600 or top > 480), f"{y}: {top} to {bottom}")

    def test_a_tail_never_touches_the_letter_below_it(self):
        file = PAGE.parents[1] / "poster" / "files" / "loud-latin.woff2"
        close, clear, title = self.seen("""
          const { clearing, learn, load, stackOf } = await import('./lettering/type.js'), { compose } = await import('./lettering/compose.js')
          const face = { id: 'loud-latin', voice: 'loud', scripts: ['latin'], weight: 0, url: new URL('loud.woff2', document.baseURI).href, ready: true, bytes: 1 }
          learn([face]); await load(face)
          const stack = stackOf('loud', 'latin')
          const posters = compose({ scene: SCENE, voices: VOICES, language: 'en', words: { title: 'Night\\nBakery', line: '', when: '', where: '', by: '' }, count: 9 })
          const rows = posters.flatMap(({ blocks }) => blocks).filter(({ role, rows }) => role === 'title' && rows.length === 2).map(({ way, rows: [one, two] }) => (way === 'up' ? two.x - one.x : two.y - one.y) / one.size)
          return [clearing('Night', 'Bakery', stack), clearing('Moon', 'Bakery', stack), rows]
        """.replace("SCENE", json.dumps(read_scene(poster_picture(600, 400)[0]))).replace("VOICES", json.dumps(voices())), **{"loud.woff2": file})
        self.assertGreater(close, 0.9)
        self.assertEqual(clear, 0)
        self.assertTrue(title)
        self.assertGreaterEqual(min(title), close - 0.001)

    def test_posters_stand_in_a_typeface_of_this_computer_and_more_come_only_when_asked_for(self):
        picture, _ = poster_picture(600, 400)
        faces = [{"id": f"{voice}-latin", "voice": voice, "scripts": ["latin"], "weight": 0, "url": "font.ttf", "ready": False, "bytes": 1} for voice in ("plain", "loud", "book")]
        taken = {"scene": read_scene(picture), "cutout": "", "voices": voices(), "faces": faces, "poster": None, "picture": DOT}
        found = self.seen(f"""
          const {{ lettering }} = await import('./lettering/lettering.js')
          let told, came
          const fetchFonts = (script, tell) => {{ told = tell; return new Promise(done => {{ came = done }}) }}
          const host = lettering({{ language: 'en', say: key => key, size: String, away: () => {{}}, take: async () => ({json.dumps(taken)}), fetchFonts, keep: () => {{}} }})
          document.getElementById('place').append(host)
          const root = host.shadowRoot, $ = id => root.querySelector(id), cards = () => root.querySelectorAll('.wall .card').length
          const rest = () => new Promise(next => setTimeout(next, 200))
          await until(() => $('.slip textarea') && root.styleSheets.length); await rest()
          const field = $('.slip textarea')
          field.value = 'Night Light'; field.dispatchEvent(new Event('input', {{ bubbles: true }}))
          const first = await until(cards); await rest()
          const by_itself = Boolean(told), offered = $('#faces').textContent, voice = () => $('.wall .letters').style.fontFamily
          const own = voice()
          $('#faces').click(); await until(() => told)
          const going = $('.told').classList.contains('going')
          told(.2, ['plain-latin', 'loud-latin'])
          await until(() => voice() !== own)
          const better = voice()
          came(false); await rest()
          return {{ by_itself, first, offered, own, better, going, said: $('.told').textContent, still: cards(), again: !$('#faces').hidden }}
        """, **{"lettering/font.ttf": block_font("Night Light"), "font.ttf": block_font("Night Light")})
        self.assertEqual((found["by_itself"], found["offered"], found["going"], found["said"], found["again"]), (False, "lettering.more_fonts", True, "", True))
        self.assertIn("letters-here", found["own"])
        self.assertIn("letters-loud-latin", found["better"])
        self.assertEqual((found["first"], found["still"]), (3, 3))

    def test_words_written_before_the_picture_was_read_stand_on_it_when_it_was(self):
        picture, _ = poster_picture(600, 400)
        faces = [{"id": f"{voice}-latin", "voice": voice, "scripts": ["latin"], "weight": 0, "url": "font.ttf", "ready": True, "bytes": 1} for voice in ("plain", "loud", "book")]
        block = {"role": "title", "words": "Old", "voice": "loud", "way": "across", "align": "left", "loud": True, "ink": "#ffffff", "rows": [{"text": "Old", "size": 200, "x": 60, "y": 300}]}
        shown = {"look": "tower", "voice": "loud", "script": "latin", "canvas": [1000, 1500], "at": [0, 0], "tall": 1500, "paper": "", "blocks": [block]}
        taken = {"scene": read_scene(picture), "cutout": "", "voices": voices(), "faces": faces, "poster": {"words": "title: Old", "shown": [shown]}, "picture": DOT}
        found = self.seen(f"""
          const {{ lettering }} = await import('./lettering/lettering.js')
          const wrong = [], old = {json.dumps(shown)}
          addEventListener('unhandledrejection', event => wrong.push(String(event.reason)))
          const tried = async had => {{
            let read = null
            const host = lettering({{ language: 'en', say: key => key, size: String, away: () => {{}}, take: () => new Promise(done => {{ read = () => done({json.dumps(taken)}) }}), fetchFonts: async () => true, keep: () => {{}}, begun: {{ had, keep() {{}} }} }})
            document.getElementById('place').replaceChildren(host)
            const root = host.shadowRoot, field = await until(() => root.querySelector('.slip .title'))
            const stood = field.value
            field.focus(); field.value = 'Night'; field.dispatchEvent(new Event('input', {{ bubbles: true }}))
            await new Promise(next => setTimeout(next, 200))
            const early = root.querySelectorAll('.wall .card').length
            read()
            const cards = await until(() => root.querySelectorAll('.wall .card').length && [...root.querySelectorAll('.wall .card')])
            return [stood, early, field.value, root.activeElement === field, [...new Set(cards.map(card => card.textContent))]]
          }}
          return {{ first: await tried(null), again: await tried({{ words: {{ title: 'Old', line: '', when: '', where: '' }}, one: old, before: null, byHand: false, voiceByHand: false }}), wrong }}
        """, **{"lettering/font.ttf": block_font("NightOld"), "font.ttf": block_font("NightOld")})
        self.assertEqual(found, {"first": ["", 0, "Night", True, ["Night"]], "again": ["Old", 0, "Night", True, ["Night"]], "wrong": []})

    def test_a_download_that_was_stopped_leaves_the_posters_and_can_go_on(self):
        picture, _ = poster_picture(600, 400)
        faces = [{"id": f"{voice}-latin", "voice": voice, "scripts": ["latin"], "weight": 0, "url": "font.ttf", "ready": False, "bytes": 1} for voice in ("plain", "loud")]
        taken = {"scene": read_scene(picture), "cutout": "", "voices": voices(), "faces": faces, "poster": None, "picture": DOT}
        found = self.seen(f"""
          const {{ lettering }} = await import('./lettering/lettering.js')
          let asked = 0
          const host = lettering({{ language: 'en', say: key => key, size: String, away: () => {{}}, take: async () => ({json.dumps(taken)}), fetchFonts: async () => ++asked > 1, keep: () => {{}} }})
          document.getElementById('place').append(host)
          const root = host.shadowRoot, $ = id => root.querySelector(id)
          await until(() => $('.slip textarea') && root.styleSheets.length); await new Promise(next => setTimeout(next, 200))
          const field = $('.slip textarea')
          field.value = 'Night Light'; field.dispatchEvent(new Event('input', {{ bubbles: true }}))
          const cards = () => root.querySelectorAll('.wall .card').length
          await until(cards)
          $('#faces').click(); await until(() => asked === 1 && !$('#faces').hidden)
          const stopped = [cards(), $('.told').textContent]
          $('#faces').click(); await until(() => asked === 2 && $('#faces').hidden)
          return {{ stopped, cards: await until(cards) }}
        """, **{"lettering/font.ttf": block_font("Night Light"), "font.ttf": block_font("Night Light")})
        self.assertEqual((found["stopped"], found["cards"]), ([3, ""], 3))

    def test_a_title_typed_over_in_another_script_is_set_anew_and_lies_on_nothing(self):
        picture, _ = poster_picture(600, 400)
        faces = [{"id": f"{voice}-{script}", "voice": voice, "scripts": [script], "weight": 0, "url": "font.ttf", "ready": True, "bytes": 1} for voice in ("plain", "tin", "loud") for script in ("latin", "hans")]
        line = lambda role, words, way, size, x, y: {"role": role, "words": words, "voice": "tin", "way": way, "align": "left", "loud": False, "ink": "#ffffff", "rows": [{"text": words, "size": size, "x": x, "y": y}]}
        shown = {"look": "tower", "voice": "tin", "script": "latin", "canvas": [1000, 1500], "at": [0, 0], "tall": 1500, "paper": "", "blocks": [line("title", "Night", "up", 240, 300, 1400), line("when", "Friday", "across", 60, 420, 1390)]}
        taken = {"scene": read_scene(picture), "cutout": "", "voices": voices(), "faces": faces, "poster": {"words": "title: Night\nwhen: Friday", "shown": [shown]}, "picture": DOT}
        letters = block_font("NightFriday周五音乐夜")
        found = self.seen(f"""
          const {{ lettering }} = await import('./lettering/lettering.js')
          let kept = null
          const host = lettering({{ language: 'zh-Hans', say: key => key, size: String, away: () => {{}}, take: async () => ({json.dumps(taken)}), fetchFonts: async () => true, keep: poster => {{ kept = poster }} }})
          document.getElementById('place').append(host)
          const root = host.shadowRoot, $ = id => root.querySelector(id)
          const field = await until(() => $('.hand textarea')), title = () => $('.stage [data-number="0"]').textContent
          const type = (words, isComposing) => {{ field.value = words; field.dispatchEvent(new InputEvent('input', {{ bubbles: true, isComposing }})) }}
          const samples = [$('.type').textContent], yours = $('.ruler').classList.contains('yours')
          type('zhouwu', true); await new Promise(next => setTimeout(next, 200))
          const meanwhile = title()
          type('周五音乐夜')
          await until(() => title() !== meanwhile)
          samples.push($('.type').textContent)
          const frame = $('.poster .frame').getBoundingClientRect()
          const boxes = [...root.querySelectorAll('.stage .letters')].flatMap((one, n) => [...one.children].filter(row => row.tagName === 'SPAN').map(row => {{ const box = row.getBoundingClientRect(); return [n, box.left - frame.left, box.top - frame.top, box.right - frame.left, box.bottom - frame.top] }}))
          const same = field.isConnected
          $('#done').click()
          return {{ meanwhile, samples, yours, boxes, same, kept, wide: document.documentElement.scrollWidth, frame: [frame.width, frame.height] }}
        """, **{"lettering/font.ttf": letters, "font.ttf": letters})
        self.assertEqual((found["meanwhile"], found["yours"]), ("Night", False))
        self.assertEqual(found["samples"], ["Night" * 3, "周五" * 3], "a typeface is shown with a whole word, or with two letters of a script without gaps")
        self.assertTrue(found["same"], "the field a person types in was replaced")
        self.assertEqual(found["wide"], 700)
        title = found["kept"]["shown"][0]["blocks"][0]
        self.assertEqual((title["words"], title["way"], found["kept"]["shown"][0]["script"]), ("周五音乐夜", "down", "hans"))
        for one, left, top, right, bottom in found["boxes"]:
            self.assertTrue(left > -1 and top > -1 and right < found["frame"][0] + 1 and bottom < found["frame"][1] + 1)
            for other, *box in found["boxes"]:
                if other != one:
                    self.assertFalse(min(right, box[2]) - max(left, box[0]) > 1 and min(bottom, box[3]) - max(top, box[1]) > 1, "lines lie on each other")

    def test_the_place_is_chosen_the_frame_moved_and_the_file_saved(self):
        places = [{"id": name, "kind": kind, "wide": wide, "high": high} for name, kind, wide, high in (("mine", "mine", 0, 0), ("square", "screen", 1080, 1080), ("a4", "paper", 210, 297))]
        found = self.seen(f"""
          const {{ saving }} = await import('./saving/saving.js')
          const asked = [], kept = [], shown = [], enlarged = []
          const all = {{ places: {json.dumps(places)}, folder: 'C:/Pictures', enlarge: 'enlarge' }}
          const look = async ({{ place, at = [0.5, 0.5] }}) => {{
            asked.push([place, at])
            if (!place) return {{ ...all, place: 'mine', kind: 'mine', picture: '', window: null, only_places: true }}
            if (place === 'mine') return {{ ...all, place, kind: 'mine', picture: '', window: null }}
            if (place === 'a4') return {{ ...all, place, kind: 'paper', picture: `{DOT}`, size: [210, 297], unit: 'mm', soft: true, clear_m: 1.3, lettered: true, printed: true, at, room: [0, 0], window: [0, 0.03, 1, 0.94] }}
            return {{ ...all, place, kind: 'screen', picture: `{DOT}`, size: [1080, 1080], unit: 'px', soft: false, at, room: [0, 0.5], window: [0, at[1] / 3, 1, 2 / 3] }}
          }}
          const host = saving({{ picture: `{DOT}`, ratio: 2 / 3, say: (key, facts) => key + JSON.stringify(facts ?? ''), language: 'en', look, keep: async given => {{ kept.push(given); return {{ file: 'C:\\\\Pictures\\\\a b.pdf' }} }}, reveal: file => shown.push(file), enlarge: card => enlarged.push(card), away: () => {{}} }})
          document.getElementById('place').append(host)
          const root = host.shadowRoot, $ = id => root.querySelector(id)
          await until(() => $('.places label')); await until(() => $('img').complete && $('.view').clientHeight > 100)
          await until(() => !host.classList.contains('busy'))
          const told = [$('.told p').textContent], choose = async place => {{ $(`[value="${{place}}"]`).click(); await until(() => !host.classList.contains('busy')); told.push($('.told p').textContent) }}
          await choose('square')
          const free = $('.view').classList.contains('free'), window = () => $('.window').style.top
          const begun = window()
          drag($('.view'), [100, 100], [0, 4000])
          await until(() => asked.length === 4 && !host.classList.contains('busy'))
          const moved = window()
          await choose('a4')
          const offered = !$('#enlarge').hidden
          $('#enlarge').click()
          $('.folder input').value = 'D:/Prints'
          $('#keep').click()
          await until(() => $('.kept').textContent)
          $('#reveal').click()
          await until(() => $('.foot').getBoundingClientRect().bottom <= 801)
          return {{ asked, told, free, begun, moved, stuck: $('.view').classList.contains('free'), offered, enlarged, kept, said: $('.kept').textContent, shown }}
        """)
        self.assertEqual([place for place, _ in found["asked"]], ["", "mine", "square", "square", "a4"])
        self.assertEqual(found["asked"][3][1], [0.5, 1])
        self.assertTrue(found["free"] and not found["stuck"])
        self.assertLess(float(found["begun"].rstrip("%")), float(found["moved"].rstrip("%")))
        self.assertIn("saving.sharp", found["told"][1])
        self.assertIn("1.3", found["told"][2])
        self.assertIn("saving.sharp_words", found["told"][2])
        self.assertTrue(found["offered"])
        self.assertEqual((found["enlarged"], found["kept"], found["shown"]), (["enlarge"], [{"place": "a4", "folder": "D:/Prints"}], ["C:\\Pictures\\a b.pdf"]))
        self.assertIn("a b.pdf", found["said"])

    def test_nothing_lies_beside_the_print_before_its_size_is_known(self):
        things = [{"id": "poster", "sizes": [{"place": "a4", "wide": 210, "high": 297}], "ways": ["press"]}]
        found = self.seen(f"""
          const {{ paper }} = await import('./saving/paper.js')
          const {{ scene, begin, show }} = paper({{ things: {json.dumps(things)}, say: key => key, language: 'en', turn: () => {{}}, hands: new Set() }})
          scene.style.cssText = 'position: relative; width: 600px; height: 500px'
          document.getElementById('place').append(scene)
          const lying = () => [...scene.children].filter(one => !one.hasAttribute('hidden')).map(one => one.getAttribute('class'))
          begin('')
          const before = lying()
          show({{ size: [210, 297], picture: `{DOT}` }})
          const small = lying()
          show({{ size: [594, 841], picture: `{DOT}` }})
          return {{ before, small, large: lying() }}
        """)
        self.assertEqual((found["before"], found["small"], found["large"]), ([], ["print", "pencil"], [None, "print"]))


if __name__ == "__main__":
    unittest.main()
