# Graphs of one's own

For people who work with ComfyUI's nodes, and for a wish that no card fulfils.

## Look before you build

A card may do it already with another setting. Every sheet opens as a graph: `http://127.0.0.1:8188/?underlight=<sheet>` in the browser. There the person can change anything, and what they draw comes back to the same sheet. Often one changed node is all they need.

## Write the graph

Write the API format: one entry per node, `{"class_type": ..., "inputs": {...}}`, and a link is `["<node>", <number of the output>]`. Do not write a canvas file with positions by hand.

Take every node name, input name and allowed value from this ComfyUI, not from memory; they change between versions. `http://127.0.0.1:8188/object_info/<NodeClass>` answers for one node. File names of models must be exactly those in its lists.

- Begin with a graph that runs: a sheet's own, or one of ComfyUI's templates. Change one part, run, go on.
- Prefer nodes that come with ComfyUI. A node pack runs its own program code on the person's computer: name the pack, say what it is needed for, and let the person decide. `read_more` with `node_packs` lists the ones that were tried here and can be taken out again.
- Never touch a workflow of the person's in place. Write a new file beside it.

## Make it readable

A graph for the canvas needs places, sizes and wires that do not cross. The compiler in the pack does that, and checks the graph against real node definitions first:

```
<python> <pack>/canvas/cwc guide
<python> <pack>/canvas/cwc node KSampler
<python> <pack>/canvas/cwc compile graph.json -o out --nodedefs http://127.0.0.1:8188
<python> <pack>/canvas/cwc render out/graph.ui.json -o out/graph.svg --values
```

`guide` explains the format with an example. Repeat `compile` until it says `ok`: every error names its cure. `out/graph.ui.json` is what the person drags into ComfyUI. `<pack>` is the folder `underlight-sketchiii` in `custom_nodes`, `<python>` the one that starts ComfyUI.

## Hand it over

Say what the graph does, which model files and node packs it needs, and what you have not tried. A graph that compiled has not drawn anything yet: it is finished when a picture came out and the person has seen it.
