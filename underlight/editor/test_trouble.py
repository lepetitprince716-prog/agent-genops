import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
FAST, PLAIN = "moss-turbo", "moss"
STAND_INS = {
    "page.js": "export const app = { refreshComboInNodes: async () => {} }\nconst it = () => ({ classList: { toggle() {} }, replaceChildren(...rows) { this.rows = rows }, rows: [] })\nglobalThis.document = { head: { appendChild: one => one }, createElement: it, querySelector: () => null, querySelectorAll: () => globalThis.ruled.map(textContent => ({ textContent })), documentElement: { dataset: { ulKnobs: '' } } }\nglobalThis.ruled = []\nexport const make = (tag, props, ...rows) => Object.assign(it(), { tag, ...props, rows })\n",
    "hub.js": "export const asked = [], answers = {}, told = []\nexport const ask = async (name, given) => { asked.push([name, given]); const its = answers[name]; if (its?.trouble) throw Object.assign(new Error(), its); return its }\nexport const answer = ask\nexport const hear = act => told.push(act)\nexport const say = key => key\n",
    "moment.js": "export const heard = [], follow = act => heard.push(act)\nexport const now = { phase: 'idle' }, moment = () => now\n",
    "place.js": "export const layAgain = () => {}\n",
    "signs.js": "export { make as h } from './page.js'\n",
    "said.js": "export const heed = () => {}\nexport const look = () => {}\nexport const said = () => ({})\nexport const wordless = () => null\n",
    "sheet.js": f"export const laid = [], mark = {{ card: 'c', sheet: 'a', choice: 'fast' }}\nexport const askAi = () => {{}}\nexport const broughtHere = () => mark.brought ?? []\nexport const byHand = () => mark.held ?? {{}}\nexport const opened = [], open = async (...given) => opened.push(given)\nexport const current = () => mark\nexport const values = () => ({{ words: mark.words }})\nexport const facts = () => ({{ gone: mark.gone, touched: [], kinds: [{{ id: 'fast', model: '{FAST}' }}, {{ id: 'plain', model: '{PLAIN}' }}] }})\nexport const lay = async given => {{ laid.push(given); mark.choice = given.model }}\n",
    "table.js": "export const opened = []\nexport const standing = act => opened.push(act)\n",
}


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Lacking(unittest.TestCase):
    def test_what_was_brought_to_another_value_is_one_quiet_line_until_something_is_wrong(self):
        self.assertEqual(self.played("""
            const { line, leaveToRulers } = await import('./trouble.js'), { mark } = await import('./sheet.js'), { opened } = await import('./table.js'), { answers } = await import('./hub.js')
            const said = () => [line.hidden, line.rows.map(row => row.rows.join(''))], seen = []
            answers.what_is_missing = { files: [] }
            await opened[0]([], 'open')
            seen.push(said())
            mark.brought = [{ say: 'Sampler: euler instead of res_6s.', line: 'euler instead of res_6s.' }]
            await opened[0]([], 'open')
            seen.push(said())
            globalThis.ruled = ['euler instead of res_6s.']
            leaveToRulers()
            seen.push(line.hidden)
            globalThis.ruled = []
            answers.what_is_missing = { files: ['big'], bytes: 9, size: '9 GB' }
            await opened[0]([], 'open')
            seen.push(said())
            console.log(JSON.stringify(seen))
        """), [[True, []], [False, ["Sampler: euler instead of res_6s."]], True, [False, ["editor.lacks", "editor.lacks.where", "Sampler: euler instead of res_6s."]]])

    def test_a_job_without_a_picture_or_words_is_told_in_our_sentence_alone(self):
        self.assertEqual(self.played("""
            const { app } = await import('./page.js'), { line } = await import('./trouble.js'), { opened } = await import('./table.js'), { answers } = await import('./hub.js'), { heard, now } = await import('./moment.js')
            answers.what_is_missing = { files: [] }
            await opened[0]([], 'open')
            app.lastNodeErrors = { 1: { class_type: 'LoadImage', errors: [{ message: 'Custom validation failed for node', details: 'image - Invalid image file: cards.choose.image' }] } }
            now.phase = 'broken'
            for (const act of heard) act(now)
            await new Promise(done => setTimeout(done, 1600))
            console.log(JSON.stringify(line.rows.map(row => row.rows.join(''))))
        """), ["cards.choose.image"])

    def test_a_style_that_is_gone_is_said_at_once_and_left_out_without_letting_go_of_anything(self):
        self.assertEqual(self.played("""
            const { line } = await import('./trouble.js'), { mark, opened: laid } = await import('./sheet.js'), { opened } = await import('./table.js'), { answers, asked } = await import('./hub.js')
            const press = async () => { line.rows.find(({ className }) => className === 'ul-ways').rows[0].onclick(); await new Promise(done => setTimeout(done, 5)) }
            const gone = sheet => ({ code: 'style_gone', say: 'ink is gone', facts: { style: 'ink.safetensors' }, repairs: [{ do: 'make', with: { sheet, idea: '', card: 'c', model: 'fast', settings: { styles: [] } }, say: 'without' }] })
            answers.what_is_missing = { files: [] }
            answers.draw = { sheet: 'a', version: 'v2' }
            Object.assign(mark, { held: { steps: 9 }, words: 'a boat', gone: gone('a') })
            await opened[0]([], 'open')
            const said = line.rows[0].rows.join('')
            await press()
            Object.assign(mark, { sheet: 'elsewhere', gone: { ...gone(''), repairs: [{ do: 'make', with: { sheet: '', card: 'c', model: 'fast', settings: { steps: 4, cfg: 2, styles: [] } }, say: 'without' }] } })
            await opened[0]([], 'open')
            await press()
            console.log(JSON.stringify([said, asked.filter(([name]) => name === 'draw').map(([, { idea, model, settings }]) => [idea, model, settings]), laid]))
        """), ["ink is gone", [["", "", {"steps": 9, "styles": []}], ["a boat", "fast", {"steps": 9, "cfg": 2, "styles": []}]], [["a", "v2"]]])

    def test_a_source_that_cannot_be_reached_offers_the_other_one_and_the_sheet_goes_on_with_it(self):
        self.assertEqual(self.played(f"""
            const {{ line, lack }} = await import('./trouble.js'), {{ answers, asked, told }} = await import('./hub.js'), {{ opened }} = await import('./table.js'), {{ laid }} = await import('./sheet.js')
            const ways = () => line.rows.find(({{ className }}) => className === 'ul-ways')?.rows ?? []
            const wait = () => new Promise(done => setTimeout(done, 5))
            const stopped = model => ({{ code: 'download_stopped', say: 'broke off', repairs: [{{ do: 'get_ready', with: {{ model }}, say: 'go on' }}, ...model === '{FAST}' ? [{{ do: 'get_instead', with: {{ model }}, say: 'the other' }}] : []] }})
            const task = (id, state, trouble) => told.forEach(act => act({{ kind: 'task', task: {{ id, kind: 'download', state, trouble, done: 0, total: 9, facts: {{}} }} }}))
            const seen = []
            answers.what_is_missing = {{ files: ['big'], bytes: 9, size: '9 GB' }}
            await opened[0]([], 'open')
            answers.get_ready = {{ model: '{FAST}', ready: false, task: 't1' }}
            await lack().get({{ type: 'click' }})
            task('t1', 'failed', stopped('{FAST}'))
            await wait()
            seen.push([lack().word, ways().map(way => way.rows[0])])
            answers.get_instead = {{ model: '{PLAIN}', ready: false, task: 't2' }}
            ways()[0].onclick()
            await wait()
            seen.push([Boolean(lack().going), ways().length])
            task('t2', 'failed', stopped('{PLAIN}'))
            await wait()
            seen.push(ways().length)
            answers.get_ready = {{ model: '{PLAIN}', ready: false, task: 't3' }}
            await lack().get({{ type: 'click' }})
            answers.what_is_missing = {{ files: [] }}
            task('t3', 'done')
            await wait()
            seen.push(asked.filter(([name]) => name.startsWith('get_')).map(([name, {{ model }}]) => `${{name}} ${{model}}`), laid, lack())
            console.log(JSON.stringify(seen))
        """), [
            ["go on", ["the other"]], [True, 0], 0,
            [f"get_ready {FAST}", f"get_instead {FAST}", f"get_ready {PLAIN}"], [{"model": "plain"}], None,
        ])

    def test_a_model_that_hardly_runs_here_is_asked_about_before_it_comes(self):
        self.assertEqual(self.played("""
            const { line, lack } = await import('./trouble.js'), { answers, asked } = await import('./hub.js'), { opened } = await import('./table.js')
            answers.what_is_missing = { files: ['big'], bytes: 9, size: '9 GB' }
            answers.get_ready = { asked: 'r-1', question: 'It hardly runs here.' }
            answers.answer_request = { request: { state: 'yes', answer: { ok: true, result: { task: 't1' } } } }
            await opened[0]([], 'open')
            await lack().get()
            const seen = [Boolean(lack().going), line.rows[0].rows.join('')]
            line.rows.find(({ className }) => className === 'ul-ways').rows[0].onclick()
            await new Promise(done => setTimeout(done, 5))
            console.log(JSON.stringify([...seen, asked.at(-1), Boolean(lack().going)]))
        """), [False, "It hardly runs here.", ["answer_request", {"id": "r-1", "yes": True}], True])

    def test_inside_comfyuis_note_goes_only_while_a_part_there_says_what_it_lacks(self):
        self.assertEqual(self.played("""
            await import('./page.js')
            document.head.appendChild = one => globalThis.quiet = one
            await import('./trouble.js')
            const { opened } = await import('./table.js'), { answers } = await import('./hub.js'), seen = []
            answers.what_is_missing = { files: [] }
            for (const lacks of [true, false]) {
              document.querySelector = asked => lacks && asked.startsWith(':root[data-underlight-sheet][data-ul-inside] .lg-node[data-error]') ? {} : null
              await opened[0]([], 'level')
              seen.push(quiet.textContent)
            }
            console.log(JSON.stringify(seen))
        """), [":root[data-underlight-sheet][data-ul-inside] [data-testid=error-overlay] { display: none; }", ""])

    def played(self, code):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "trouble.js").write_text((HERE / "trouble.js").read_text(encoding="utf-8").replace("/scripts/app.js", "./page.js"), encoding="utf-8")
            for name, stand_in in STAND_INS.items():
                Path(folder, name).write_text(stand_in, encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(code, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)
