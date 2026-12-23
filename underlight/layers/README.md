# layers

Reads and writes PSD files with named layers, groups, blend modes and opacity. No package beside numpy and Pillow is needed.

`write_psd(path, size, layers)` takes layers from the bottom up. A `Layer` is straight RGBA with its place on the canvas, a `Group` holds layers. `read_psd` gives a `Document`; what it left out or made simpler is told in `skipped` and `notes`. `flatten` puts the layers together the way Photoshop does.

A new blend mode needs its key in `PSD_KEYS` and its formula in `blend.py`.

What bites:

- Colours under full transparency stay in the file. Programs show them as soon as somebody paints on the mask.
- Photoshop refuses more than 30000 pixels on a side and more than 2 GB. Both are checked before anything is written.
- Letters are pixels, not type. Whoever wants to change the words does it on the desk.

This part alone reads and writes PSD files, as a library for Python.
Nothing else comes along, and there is no page.
`python cli.py take layers --into <ComfyUI>`
