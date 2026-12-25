# artfetch

artfetch finds illustrations on 13 sites, can filter out AI images and sketches, removes duplicates and saves a training set of 1536 px JPEGs. It is a command-line tool written in Rust.

## Install

You need Rust. From this folder:

```bash
cargo install --path .
```

## Quick start

```bash
# 1. Check which sites you can reach
artfetch status

# 2. Find the exact tags and accounts of an artist
artfetch resolve "example_artist"

# 3. Look at what is there; downloads nothing
artfetch probe \
  --source danbooru,gelbooru,yandere \
  --target "example_artist" \
  --training-ready \
  --since 2026-01-01 \
  --limit 40

# 4. Download
artfetch fetch \
  --source danbooru,yandere \
  --target "example_artist" \
  --training-ready \
  --out ./harvest_raw \
  --run

# 5. Remove duplicates and save 1536 px JPEGs for training
artfetch stage \
  --in-dir ./harvest_raw \
  --out-dir ./dataset_1536 \
  --prefix exa26 \
  --trigger "@example_artist" \
  --allow-unverified-sfw \
  --run
```

`fetch`, `stage` and `triage` only print a plan until you add `--run`. The default rating is `sfw`, taken from the tags of each site. `stage` asks for a vision tagger's report (`--tagger-json`) to confirm it; `--allow-unverified-sfw` skips that and marks the set as `sfw_unverified`.

## Commands

| Command | What it does |
|---|---|
| `status` | Checks all 13 sites and your credentials |
| `resolve` | Turns a misspelled name or handle into the right tag, and lists the artist's accounts on other sites |
| `probe` | Lists matching pictures without downloading |
| `fetch` | Downloads them, a few at a time per site, with retries and a SHA-256 for each file. Files over 256 MiB are refused; change it with `--max-download-mib` |
| `stage` | Reads a folder of pictures, drops near-duplicates and writes JPEGs with a manifest and checksums. It also takes pictures you saved from a browser |
| `triage` | Asks Gemini or an OpenRouter model to judge the quality of SFW pictures. It uploads them, and `--max-calls` limits the number of requests |

Useful filters for `probe` and `fetch`:

- `--training-ready` keeps finished illustrations only: no AI images, sketches, line art, monochrome, comics or character sheets.
- `--rating-tier` is `sfw`, `ecchi`, `mature_only` or `all`.
- `--min-long-edge` and `--min-short-edge` set the smallest size, 1024 and 640 pixels by default.
- `--since` takes a date as `YYYY-MM-DD`.

`artfetch <command> --help` lists every option.

## Sites and credentials

These need no account: `danbooru`, `safebooru_org`, `tbib`, `yandere`, `konachan`, `e621`, `bluesky`, `mastodon` and the metadata of `ehentai`.

- `gelbooru` works better with an API key.
- `artstation`, `pixiv` and `ehentai` downloads go through `gallery-dl`, and `twitter` through a `twitter` command on your `PATH`. Install and sign in to those yourself.

Keys come from environment variables or from `~/.config/artfetch/credentials.env` (`ARTFETCH_ENV_FILE` names another file):

```ini
GELBOORU_API_KEY=your_api_key
GELBOORU_USER_ID=your_user_id
GEMINI_API_KEY=your_gemini_key
OPENROUTER_API_KEY=your_openrouter_key
```

## License

Apache License 2.0 ([LICENSE](LICENSE)).
