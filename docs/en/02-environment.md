English | [中文](../zh/02-environment.md)

# Environment: machines and what runs where

This page names the machine roles that the other chapters use, says which work goes to which
machine, and lists what to write down about your own machines before an agent uses them.

> **TL;DR**
> - Three roles: a controller that runs the agents, a GPU box for finals and training, and a GPU box for drafts and tests. One computer can play all three.
> - Record the ComfyUI version, launch flags and rollback path of every instance.
> - Probe the ComfyUI queue endpoint before every run. Ping and a cached status are no proof.
> - If a person also uses the GPU, their work comes first.

## Roles

| Name in these docs | Role |
|---|---|
| Controller | Runs the agents and the review pages. Renders nothing. |
| Box A | A 16 GB GPU box for finals (upscale plus detailers), large models and LoRA training. A person may be using it too. |
| Box B | A 16 GB GPU box for drafts, test renders, A/B arms and datasets. |

A few timings come from a fourth machine, UMA Box, which has 128 GB of memory shared by CPU and GPU.
[`07-performance.md`](07-performance.md) names the card behind each measured number.

With one computer, it is the controller and both boxes. Probe before every render, and keep agent
work from competing with a running job.

## What runs where

| Work | Where | Why |
|---|---|---|
| Finals, large DiT models | Box A | They take the most GPU time and memory. |
| LoRA training | Box A first, Box B possible | Measure seconds per step on each box; an estimate from one does not hold on the other. |
| Drafts, test renders, A/B arms, datasets | Box B | Box A stays free for finals. |
| A model line that needs its own ComfyUI version | A sidecar instance on Box A | It cannot disturb the main instance. |
| Agents, review pages | Controller | They need no GPU. |

If a model or detector exists on one box only, its work goes there. If both boxes qualify, probe Box A
first and use Box B when Box A is busy or unreachable.

## Each ComfyUI instance

- **Pin and record the version.** Write down the ComfyUI and torch versions, the launch flags and
  the date.
- **Back up the database before an upgrade.** ComfyUI 0.42.1 migrates it to a schema that 0.33.1
  cannot open, so a rollback starts with restoring the backup.
- **Give a sidecar its own port, model root and custom-node whitelist, and let it listen on loopback
  only.** Reach it by running a script on its host. Keep it stopped when idle, because it shares the
  GPU with the main instance.
- **Check whether a sidecar's venv is layered on the main one.** If it is, upgrading the main venv in
  place changes the sidecar too.
- **Judge a package per venv.** Triton in the ComfyUI venv says nothing about the training venv.
- **Test autostart with a real reboot.** Starting the service by hand does not prove it.

## Reaching a box

1. Use the direct local network when it works, and a VPN or tunnel otherwise.
2. Measure a slow render before you blame the GPU: compare the time on the GPU with the wall clock. A route that silently fell back to a slow path can turn a render of 8 s into minutes.
3. Probe `GET /queue`. Ping is often blocked, SSH stays up when ComfyUI is down, and `/system_stats` has returned 500 while the queue answered.
4. Pass the full URL to every request helper. A short alias in its place becomes a wrong hostname.
5. Keep addresses in private config, not in a file you share.

[Working with ComfyUI on another computer](../../comfyui/skills/comfyui/references/remote.md) has the setup steps.

## Sharing a GPU with a person

1. **Treat low free VRAM, a non-empty queue or no answer as busy.** Wait or use the other box.
2. **No 4x model upscale while the person may be using the GPU.** The large intermediate image can run
   a 16 GB card out of memory. Render at a higher native resolution in one pass instead.
3. **Keep models resident and free VRAM after an idle period, not after every image.** Freeing each
   time reloads the weights for the next image.
4. **Set the busy threshold with models resident.** An idle box that keeps its models loaded shows much
   less free VRAM than an empty GPU, and a threshold taken from an empty GPU calls it busy.
5. **Count open desktop apps in the VRAM budget** and set `--reserve-vram` from what they hold.
6. **Agree which changes need a yes.** Launch flags on a test box can be the agent's to change; the
   shared box, the network and anything that is not test data stay with the person.

## Before an agent uses your machines

Copy [`templates/fleet.example.yaml`](../../templates/fleet.example.yaml) and fill it in.

- [ ] Name each machine by role, not by hostname. Mark which one runs agents and renders nothing.
- [ ] Record GPU, VRAM, RAM and OS per box, and the date you recorded them.
- [ ] Record the ComfyUI version per instance, its rollback path, and whether the database was migrated.
- [ ] Mark which box is shared with a person, and how much VRAM their apps hold.
- [ ] List the lines each box may run, and which ones are pinned to one box by resources.
- [ ] Write the order in which to try routes, in words.
- [ ] Write the health probe per box (the queue endpoint) and the busy thresholds with models resident.
- [ ] State which changes the agent may make on each box and which need a person's yes.
- [ ] Record which model hosts and package indexes each box can reach, with the date checked.

## See also

- [`01-architecture.md`](01-architecture.md): the two planes and the layers.
- [`04-model-bringup.md`](04-model-bringup.md): adopting a new model or ComfyUI version.
- [`05-debugging.md`](05-debugging.md): Windows remote traps, restarts that do not restart.
- [`06-render-discipline.md`](06-render-discipline.md): smoke first, queues, cleanup.
- [`07-performance.md`](07-performance.md): A/B method and measured numbers.
- [`11-safety-and-privacy.md`](11-safety-and-privacy.md): managed wrappers and gates.
