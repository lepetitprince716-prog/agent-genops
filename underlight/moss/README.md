# Fast MOSS-Image nodes

`accel/` is an unchanged copy of the node files of [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel), so that MOSS cards need nothing else installed. Changes are made there; `python setup/renew_copy.py moss/accel` brings the newest version here, and the tests say whether the cards still draw with it. When that pack is installed too, its nodes are used and these stay out of the way.

`steps.py` is ours. The cards draw with one of two files.

- MOSS-Image Turbo was made for ten steps that read the words once. `MOSS steps, fast model` turns the number of steps into the noise levels it was made with. Everything around it are ComfyUI's own nodes, also for styles.
- MOSS-Image Base reads the words twice. Its noise levels, its stepper and the steps that read twice have to fit each other. `MOSS steps` takes one number from 10 to 30 and gives all three by the rule written above `rule()`. 10 and 15 were tuned by hand, 20 draws letters better and is where the cards begin. The saved calls of `accel/` belong only here.

This part alone is the MOSS nodes in ComfyUI's own menu.
Nothing else comes along, and there is no page.
`python cli.py take moss --into <ComfyUI>`
