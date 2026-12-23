# Fast MOSS-Image nodes

`accel/` is an unchanged copy of the node files of [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel), so that MOSS cards need nothing else installed. Changes are made there and copied here together with `source.json`. When that pack is installed too, its nodes are used and these stay out of the way.

`steps.py` is ours. MOSS needs its noise levels, its stepper and the steps that read the words twice to fit each other. The node `MOSS steps` takes one number from 10 to 30 and gives all three by the rule written above `rule()`. 10 and 15 are the two that were tuned by hand.
