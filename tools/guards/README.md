# Guards

Everything a machine can find without running the desk, over the whole repository, in about a minute.

```sh
python tools/guards --setup   # once: fetches the pinned tools into this folder. Needs Python 3.12 and Node.js
python tools/guards           # all checks
python tools/guards css docs  # some of them
```

`python underlight/check.py` and `./check changed` run them too, and so does every pull request (`.github/workflows/guards.yml`).

| Check | What it finds |
|---|---|
| `ruff` | names that do not exist, loops that hand their last value to every closure, files opened without an encoding |
| `types` | Python types, with pyright |
| `page_types` | the scripts of the page and the editor, with `tsc`. What the server sends and takes comes from its own dataclasses and operations: `types/served.d.ts` |
| `eslint` | promises nobody waits for, imports nobody uses, code nobody reaches, a sheet used after a wait without looking whether it is still there (`gone.js`), a refusal of the desk that is told to nobody (`heard.js`) |
| `workflows` | mistakes in the workflows, with actionlint |
| `clocks` | tests that depend on how fast a computer is |
| `css` | names nobody gives or nobody uses, classes with two owners |
| `data` | data files that cannot be read or say something twice, and wrong line endings |
| `docs` | links, files, folders, commands, flags and operations that do not exist, and pages that differ between languages |
| `joined` | lists that go into a sentence with a Latin comma |
| `names` | names in `__all__` and in `mock.patch` that lead nowhere |
| `paths` | folders compared by their letters, folders made twice, temporary folders that cannot be cleared |
| `programs` | programs and connections without a time limit or an encoding |
| `reached` | code below a `return`, and tests below the line that runs them |
| `served` | whether `types/served.d.ts` is up to date |
| `signatures` | functions that a page shows with other arguments than they take |
| `skips` | tests that go quiet when a file moves |
| `sweeps` | the tests that go over all texts, letters, cards and layers |
| `ways` | actions and tools that are not pinned, and suites that do not run when a file changes that they read |

## Findings that were there before

`counts.json` holds, by file and rule, what each check found when it came. More than that is red. Fewer is red too until the lower number is written down with `python tools/guards --count`, so a count only falls. A check that is new is counted with `--count --new <check>`. What is never right, a name or a module that does not exist or a file that cannot be read, is not counted and always red (`NEVER` in `__main__.py`).

A finding that is right as it is gets its reason at the end of the line: `# noqa: RULE - why` for ruff, `// eslint-disable-line rule -- why` for eslint, `# guards: why` for the scans.

## A slower computer

`python underlight/check.py --slower 4` runs the desk's tests on a computer that seems four times slower (`busy/sitecustomize.py`), and `--computer large` on one with a large graphics card. For any other Python tests: `BUSY=4 PYTHONPATH=tools/guards/busy python -m unittest ...`.

## A new scan

One file in `scans/` with `found(root)`, which returns file, line and sentence of everything that is wrong. `source.py` gives the files Git knows and their trees. A scan pays when it can find a fault nobody has made yet; a single fault belongs in a test beside its code.

## The desk in a browser

`python -m underlight.cards.tour.sweep` opens the whole desk on a made-up ComfyUI, presses everything it finds up to three presses deep, and looks at each view in five widths, five languages and four looks. `--shots <folder>` keeps a picture of every view. What the desk refuses has to be readable on the page. The tests beside it press and type at random, on a slow line too, and compare the page with one opened just now. Nothing in there names a view or an operation, so what is new takes part from its first day.
