# Underlight Sketchiii

A desk for making pictures on your own computer, with ComfyUI. Say an idea to the AI you already use, look at the picture on a page, open the same picture as a node graph.

- What it is, what it needs and how to start: [the first page of this repository](https://github.com/lepetitprince716-prog/agent-genops#readme)
- For an AI that sets it up for somebody: [INSTALL.md](INSTALL.md)
- How the pieces fit, and how to add one: [ARCHITECTURE.md](ARCHITECTURE.md)

## One piece alone

In the ComfyUI you have, with the Python that runs it:

```
python cli.py take poster --into "E:\ComfyUI_windows_portable"
```

| | |
|---|---|
| `poster` | titles, times and places on a picture, in real type |
| `circle` | one circled place is changed, every other pixel stays |
| `light`, `grade` | lamps over a picture, other colours |
| `doctor` | what is wrong with ComfyUI, and the repair |
| `training` | a style of your own from your pictures |
| `moss` | the fast MOSS-Image nodes, without a page, 0.1 MB |

The other parts and what each does stand in [ARCHITECTURE.md](ARCHITECTURE.md#parts). With a page a piece is about 16 MB. More pieces taken later join it, and what you built on it yourself stays.

## Tests

`python check.py` runs the tests, `python check.py doctor desk` those of two parts.
