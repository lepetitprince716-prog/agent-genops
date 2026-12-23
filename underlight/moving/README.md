# moving: a picture begins to move

A picture and a sentence become a clip of two to five seconds. Several pictures in a row become one clip with the movement between them. A loop ends where it began.

| File | Holds |
|---|---|
| `measures.py` | lengths, sizes, joins and the hand-over between the two models, in plain numbers |
| `nodes.py` | the seven nodes |
| `guard.py` | refuses a wrong pair of models, stops within a layer, ends a job before the memory is gone |
| `film.py` | reads a clip: one picture, a strip for an AI, GIF, WebP, a copy without words |
| `brought.py` | lays a clip from outside on a sheet of its own; `bring_drawing` hands it over |
| `desk.py` | what the cards take, `keep_frame`, and what failures mean |
| `../cards/make_it_move/`, `../cards/between_two/`, `../cards/words_to_clip/` | the cards. The last one draws its first picture with MOSS-Image and lets it move in the same job. `draft-base` does so with the plain MOSS base, for whoever has that one or cannot reach Civitai; everything that moves in it is the graph of `draft` |
| `../cards/writing/wan.md`, `wan_words.md` | how an AI writes for it |
| `../desk/page/clip/` | the clip and its tools on the page |

## The nodes

```
two models ─► first ─────────────► Lay down the movement ─► Fill in detail ─► Develop ─► Save the clip
           └► second ───────────────────────────────────────┘
words, picture, VAE ─► Where the clip begins ─┘       or: Pictures in a row
```

Between them runs film (`UNDERLIGHT_SHOTS`): one part for a plain clip, several for a row. All parts go through the first model, then all through the second, so each is loaded once. A picture that two parts share is there once in the end.

Everything can be had with ComfyUI's own nodes too: `WanImageToVideo` or `WanFirstLastFrameToVideo`, two `KSamplerAdvanced`, `VAEDecode`, `CreateVideo`, `SaveVideo`. Models go in and pictures come out as usual, so a LoRA, an enlarger or a frame interpolator fits between.

`Where the clip begins` looks at the VAE and gives Wan 5B its own kind of film. With the other kind that model ignores the picture and takes an hour.

## Trying it without a graphics card

A Wan of two layers and one LoRA key, saved under the names of the real files, lets the whole way run on the processor in a minute: page, chat, editor, stop, keep a frame. The clip is coloured noise, everything around it is real.

## Time

On an RTX 5080 three clips with `draft`, made in one run, took 160 s with loading. `lively` from words took 149 s for four seconds of film, the first picture included. No single clip was measured alone, so no card names seconds. Once a `draft` was made on a computer, the other ways of the same model are estimated from it there, see `_by_the_draft` in `desk.py`.

## What bites

- The first model decides what moves. By the reports of others a few-step LoRA on it makes clips stand still, and on the second one it costs little. That is the reason for `lively` beside `draft`. Three clips made with `draft` moved well, so the difference is still open.
- The second model goes on at exactly the noise the first one stopped at, also when the two have different numbers of steps.
- ComfyUI's film nodes shrink a picture without smoothing, which breaks thin lines. `Where the clip begins` does it itself.
- ComfyUI looks for a stop once a step, and a step of a clip can take a minute. `guard.stops_between_blocks` looks in every layer.
- ComfyUI fills free memory on purpose. `guard.watch_memory` therefore ends a job only when the memory and the page file are both used up.
- A clip on a sheet has two pieces: the picture that stands for it, from its middle, and the film.

This part alone makes clips from words, from a picture, and between several pictures.
Along come the page and the chat with New picture.
`python cli.py take moving --into <ComfyUI>`
