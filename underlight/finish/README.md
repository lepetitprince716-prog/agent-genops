# finish: faces and hands made clear, and the whole picture larger

| File | Holds |
|---|---|
| `onnx_file.py` | runs a small ONNX network with torch. ComfyUI's Python has no ONNX runtime, and the detectors are published as ONNX only |
| `parts.py` | finds faces, hands and eyes on the processor, and tells a drawing from a photo |
| `places.py` | what the desk keeps of a place, and the area it covers |
| `nodes.py` | the nodes |
| `larger.py` | an enlarged picture in the numbers of its file: 8 or 16 bits, transparency, colour profile |
| `sr/` | an unchanged copy of the tiled enlarger from [comfyui-moss-sr](https://github.com/lepetitprince716-prog/comfyui-moss-sr); changes are made there and copied here together with `source.json` |
| `desk.py` | what the cards take, and what a person and an AI see before anything is drawn |
| `../cards/face_and_hands/`, `../cards/enlarge/` | the cards |

## How several places are drawn in one go

```
LoadImage ─► Find faces and hands ─► each place ─► Cut out the marked place ─► any model ─► Put them all back ─► Save, the rest untouched
```

`each place` is a list, and ComfyUI runs what follows once for every entry. So one graph draws one face or twelve, one after the other, and never needs more memory than for one. No pixel belongs to two places: a hand before a face keeps what it covers.

## The networks

| File | Finds | Terms |
|---|---|---|
| `anime_face_detect_v1.4_s` | faces in drawings | MIT, by deepghs |
| `anime_hand_detect_v1.0_s`, `anime_eye_detect_v1.0_n` | hands, eyes | OpenRAIL, by deepghs |
| `face_detection_yunet_2023mar` | faces in photos | MIT, by Shiqi Yu |
| `anime_real_cls_mobilenetv3_v1.4` | drawing or photo | OpenRAIL, by deepghs |

They are downloaded from their authors and are not part of this pack. For another one, add its file to `models/models.json` and its line to `parts.FILES`. A step the reader does not know is named when the file is opened; teach it in `_STEPS`.

## What bites

- A picture is enlarged from the version before it was enlarged, never twice.
- Faces and hands come before enlarging. A small wrong face becomes a large wrong face.
- ComfyUI's own Lanczos goes through eight bits; `Bring to size` does not.
