# finish: faces and hands made clear, and the whole picture larger

| File | Holds |
|---|---|
| `onnx_file.py` | runs a small ONNX network with torch. ComfyUI's Python has no ONNX runtime, and the detectors are published as ONNX only |
| `parts.py` | finds faces, hands and eyes on the processor, tells a drawing from a photo, and grain from flat colour |
| `keeping.py` | where a picture is finer than what the model made of it, so that it stays there |
| `places.py` | what the desk keeps of a place, and the area it covers |
| `nodes.py` | the nodes |
| `skin.py`, `asked.py` | the last step of every card that draws a face anew: `keep.skin_back` with the faces and hands of the picture before, unless the wish names light, make-up, sunburn, a mask or somebody else. A blush, lipstick or mud stays, and the skin beside it comes back |
| `asked.json` | the words for that, one pattern for each language: `another_shade` for all of the skin, `on_the_skin` for what lies on it. A wish in another language is taken as unread: a shift of up to 8 counts as a mistake, and what stands out on the skin stays |
| `broken.py` | a file of a network that cannot be read: it is put beside itself as `.damaged`, and the desk offers to fetch it again, also when somebody asks a second time |
| `larger.py` | an enlarged picture in the numbers of its file: 8 or 16 bits, transparency, colour profile |
| `sr/` | an unchanged copy of the tiled enlarger from [comfyui-moss-sr](https://github.com/lepetitprince716-prog/comfyui-moss-sr); changes are made there, `python setup/renew_copy.py finish/sr` brings the newest version here |
| `desk.py` | what the cards take, and what a person and an AI see before anything is drawn |
| `../cards/face_and_hands/`, `../cards/enlarge/` | the cards |
| `../desk/page/finish/` | the tools on the page: numbered rings that can be moved and pulled larger, the size before and after, the magnifier on an enlarged picture |

## How several places are drawn in one go

```
LoadImage ─► Find faces and hands ─► each place ─► Cut out the marked place ─► any model ─► Put them all back ─► Save, the rest untouched
```

`each place` is a list, and ComfyUI runs what follows once for every entry. So one graph draws one face or twelve, one after the other, and never needs more memory than for one. No pixel belongs to two places: a hand before a face keeps what it covers.

## Which model does what, and why

| Card | Choice | Model | Tried |
|---|---|---|---|
| faces and hands | `clear` | SeedVR2 on the piece at one megapixel, seven tenths of it blended in | 18 faces, 48 to 301 pixels wide, 13 drawn and 5 photographed: 17 clearer with the same look, in one a nearly closed eye opened a little. In the photos the likeness by a face network was 0.95 on average and never below 0.90; different people reach 0.45. Then 22 pictures with 36 faces and 45 hands, old and new side by side, judged without knowing which was which: of the faces 29 were better, 3 the same, 4 worse; of the hands 23, 17 and 5 |
| | `redraw` | Anima Inpainting | the same faces at 0.35 to 0.7: green eyes became teal, a closed eye opened, a straight mouth smiled. So it is for faces that are broken, with words for what must stay |
| enlarge | `drawing` | Real-ESRGAN Anime | clean lines, flat colour stays flat; paper and grain are smoothed away |
| | `photo` | SeedVR2 in tiles, six tenths blended in | skin, cloth, paint and paper stay. All of it is too hard: freckles become spots |
| | `quick` | Nomos2 | thirty megabytes, good for photos too; it makes coloured dots out of watercolour grain |

Not used, although it was the first plan: Nomos2 followed by SeedVR2 for drawings. It drew worm-like patterns into a watercolour and gave a cartoon figure new eyelashes. The round at half size first (`prepass`) makes skin and eyes harder still.

Hands: `clear` makes them clearer and mends none: a wrong hand stays wrong. The small ones gain most; of the hands above 45 pixels half look the same afterwards. `redraw` at 0.45 made three of twenty better and two worse, and from 0.55 on fingers go missing. So hands are found and left out until somebody takes them.

## The networks

| File | Finds | Terms |
|---|---|---|
| `anime_face_detect_v1.4_s` | faces in drawings | MIT, by deepghs |
| `anime_hand_detect_v1.0_s`, `anime_eye_detect_v1.0_n` | hands, eyes | OpenRAIL, by deepghs |
| `face_detection_yunet_2023mar` | faces in photos | MIT, by Shiqi Yu |
| `anime_real_cls_mobilenetv3_v1.4` | drawing or photo | OpenRAIL, by deepghs |

A photo is searched by the network for photos alone, because the one for drawings also finds faces in folds of cloth. They are downloaded from their authors and are not part of this pack. For another one, add its file to `models/models.json` and its line to `parts.FILES`. A step the reader does not know is named when the file is opened; teach it in `_STEPS`.

## What bites

- In a drawing whose faces and hands are large and clear already, SeedVR2 smooths paper, strokes and freckles away: five of the nine that came out worse. `keep_finer` of `Put them all back` leaves the picture's own pixels wherever they hold more fine detail than the piece. It does nothing to a place under 70 pixels, where the fine detail is the edge of the pixels.
- A large face is often clear already, and then the model still changes a little: a ring in the iris, darker lashes, fewer freckles. Of the faces from 170 pixels on 7 of 12 came out better, below 100 it was 18 of 20. So the page and a chat say it beside a large one (`LARGE_FACE`).
- Three things it still does: broken teeth in a small open mouth, another expression on a drawn face under 40 pixels (a wink opened with each of five seeds), and a stray bit of finger where hands lie over each other (gone with each of four other seeds). A piece of half a megapixel gave better teeth and worse faces, strings and glasses, so it stays at one.
- A picture is enlarged from the version before it was enlarged, never twice.
- Words that were set on a picture do not grow with it, and no model may touch them. The picture under them is enlarged, or its faces and hands are made clear, the version keeps the poster as its `picture`, and when it is finished `set_letters_again` sets the same words on it. So there are two new versions: the picture that was changed and its poster. `jobs.follows` holds whoever waits between the two.
- Faces and hands come before enlarging. A small wrong face becomes a large wrong face. `small_faces` tells other parts how many there are, so that saving for paper proposes them first.
- ComfyUI's own Lanczos goes through eight bits; `Bring to size` does not.
- A chat program and a terminal load the pack without ComfyUI. A part whose steps they should know has to stand in `underlight/__init__.py`, not only in `nodes.py`.

This part alone enlarges a picture and makes its faces and hands clearer.
Along come the page and the chat with Text to image, and what it leans on: `circle`, `keep`, `poster`.
`python cli.py take finish --into <ComfyUI>`
