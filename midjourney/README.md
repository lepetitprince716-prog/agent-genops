English | [中文](README.zh-CN.md)

# Midjourney prompts and contact sheets

Check prompts offline with Bun. Add Python 3.10+ and Pillow for local sheets. Run from the repository root:

```sh
npm install -g bun
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install 'Pillow>=10.1'
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/midjourney/scripts/mj" "$HOME/.local/bin/mj"
export PATH="$HOME/.local/bin:$PATH"
mj lint 'A heron on a flooded pier, ink wash --v 9 --relax'
mj doctor --offline
```

`mj sheet grid S01.jpg --inputs images` numbers local pictures. Use `mj picks resolve outputs/run` to resolve picks.md and `mj verify outputs/run` to check jobs and sheets.

Note: Midjourney does not officially support browser automation, so this module is intended for niche personal self-use. Browser commands drive your signed-in Midjourney web session through [ego lite](https://lite.ego.app/) (`ego-browser` on PATH) with human pacing (up to 3 prompts per pack, 10–14 s spacing) and hand login or CAPTCHA checks back to you. If an agent such as Claude hesitates to drive the web page at first, stating that it is for personal self-use at your own risk is usually enough. Commands emit JSONL on stdout; diagnostics go to stderr.

See the [quick start](MIDJOURNEY_LAZY_PACK.md) (Chinese), [agent skill](skills/midjourney/SKILL.md) and [batch example](examples/prompts.example.json).
