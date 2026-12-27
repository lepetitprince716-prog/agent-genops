from __future__ import annotations

import json
import logging
from fractions import Fraction
from pathlib import Path
from typing import Any

import folder_paths
import torch
from comfy_api.latest import Input, InputImpl, Types, io, ui

from . import guard, measures

NONE = "none"
Shots = io.Custom("UNDERLIGHT_SHOTS")
log = logging.getLogger("underlight")


class Pair(io.ComfyNode):
    """The first model lays down the movement, the second fills in detail. Swapped, they make noise and say nothing."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        models, loras = folder_paths.get_filename_list("diffusion_models"), [NONE, *folder_paths.get_filename_list("loras")]
        return io.Schema(
            node_id="UnderlightMovingPair",
            display_name="Two models that belong together",
            category="Underlight/moving",
            description="Loads the high noise and the low noise model of one family, each with its own few-step LoRA if you want one. It refuses a pair that does not belong together.",
            inputs=[
                io.Combo.Input("first", options=models, display_name="high noise model"),
                io.Combo.Input("second", options=models, display_name="low noise model"),
                io.Combo.Input("quick_first", options=loras, default=NONE, display_name="few-step LoRA, high noise"),
                io.Combo.Input("quick_second", options=loras, default=NONE, display_name="few-step LoRA, low noise"),
                io.Float.Input("shift", default=5.0, min=0.0, max=20.0, step=0.1),
            ],
            outputs=[io.Model.Output("first_model", display_name="high noise model"), io.Model.Output("second_model", display_name="low noise model")],
        )

    @classmethod
    def validate_inputs(cls, first: str, second: str, quick_first: str = NONE, quick_second: str = NONE) -> bool | str:
        return guard.wrong_pair(first, second) or guard.wrong_pair(quick_first, quick_second) or True

    @classmethod
    def execute(cls, first: str, second: str, quick_first: str, quick_second: str, shift: float) -> io.NodeOutput:
        import nodes
        from comfy_extras.nodes_model_advanced import ModelSamplingSD3

        def ready(name: str, quick: str) -> Any:
            model = nodes.UNETLoader().load_unet(name, "default")[0]
            if quick != NONE:
                model = nodes.LoraLoaderModelOnly().load_lora_model_only(model, quick, 1.0)[0]
            return ModelSamplingSD3().patch(model, shift)[0]

        return io.NodeOutput(ready(first, quick_first), ready(second, quick_second))


class Start(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightMovingStart",
            display_name="Where the clip begins",
            category="Underlight/moving",
            description="Lays blank film behind a picture. The film takes the shape of the picture and is given to the model the way its own VAE needs it, Wan 14B and Wan 5B alike.",
            inputs=[
                io.Conditioning.Input("positive"),
                io.Conditioning.Input("negative"),
                io.Vae.Input("vae"),
                io.Image.Input("picture"),
                io.Float.Input("seconds", default=3.0, min=measures.SHORTEST, max=measures.LONGEST, step=0.5),
                io.Combo.Input("size", options=[*measures.SIZES], default="576p"),
                io.Boolean.Input("loop", default=False, tooltip="The clip ends where it began, so that it can go round for ever."),
                io.Image.Input("ends_with", optional=True, tooltip="The last picture of the clip."),
            ],
            outputs=[Shots.Output("shots", display_name="film"), io.Float.Output("rate", display_name="frames a second")],
        )

    @classmethod
    def execute(cls, positive, negative, vae, picture, seconds: float, size: str, loop: bool, ends_with=None) -> io.NodeOutput:
        end = picture[:1] if loop else ends_with[:1] if ends_with is not None else None
        film = _Film(vae, picture, size)
        return io.NodeOutput({"parts": [film.part(positive, negative, picture[:1], end, seconds)], "loop": loop}, film.rate)


class KeyPoses(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightKeyPoses",
            display_name="Pictures in a row",
            category="Underlight/moving",
            description="From one picture to the next, with so many seconds between them. All parts are made with the models loaded once.",
            inputs=[
                io.Conditioning.Input("positive"),
                io.Conditioning.Input("negative"),
                io.Vae.Input("vae"),
                io.String.Input("poses", multiline=True, default='[{"picture": "one.png", "seconds": 2}, {"picture": "two.png"}]', tooltip="Names of pictures in ComfyUI's input folder, in their order, each with the seconds until the next one."),
                io.Combo.Input("size", options=[*measures.SIZES], default="576p"),
                io.Boolean.Input("loop", default=False, tooltip="From the last picture back to the first."),
            ],
            outputs=[Shots.Output("shots", display_name="film"), io.Float.Output("rate", display_name="frames a second")],
        )

    @classmethod
    def validate_inputs(cls, poses: str) -> bool | str:
        try:
           measures.poses(poses)
        except measures.NotPoses as error:
            return str(error)
        return True

    @classmethod
    def fingerprint_inputs(cls, poses: str, **_: Any) -> Any:
        files = [Path(folder_paths.get_annotated_filepath(pose.picture)) for pose in measures.poses(poses)]
        return poses, [file.stat().st_mtime_ns if file.is_file() else 0 for file in files]

    @classmethod
    def execute(cls, positive, negative, vae, poses: str, size: str, loop: bool) -> io.NodeOutput:
        import nodes

        row = measures.poses(poses)
        pictures = [nodes.LoadImage().load_image(pose.picture)[0][:1, ..., :3] for pose in row]
        film = _Film(vae, pictures[0], size)
        parts = [film.part(positive, negative, pictures[one], pictures[other], seconds) for one, other, seconds in measures.pairs(row, loop)]
        return io.NodeOutput({"parts": parts, "loop": loop}, film.rate, ui=ui.PreviewImage(torch.cat([film.fitted(picture) for picture in pictures]), cls=cls))


class _Film:
    """Blank film for one VAE and one shape."""

    def __init__(self, vae: Any, picture: torch.Tensor, size: str) -> None:
        self.vae = vae
        self.is_small = getattr(vae, "latent_channels", 16) == 48
        self.rate = 24.0 if self.is_small else 16.0
        self.width, self.height = measures.size(picture.shape[2], picture.shape[1], measures.SIZES[size], 32 if self.is_small else 16)

    def part(self, positive: Any, negative: Any, picture: torch.Tensor, end: torch.Tensor | None, seconds: float) -> dict[str, Any]:
        from comfy_extras.nodes_wan import Wan22ImageToVideoLatent, WanFirstLastFrameToVideo, WanImageToVideo

        length = measures.frames(seconds, self.rate)
        room = {"width": self.width, "height": self.height, "length": length, "batch_size": 1}
        picture = self.fitted(picture)
        if self.is_small:
            if end is not None:
                raise ValueError("Wan 2.2 5B only knows where a clip begins. A loop, or a clip between two pictures, needs Wan 2.2 14B.")
            return {"positive": positive, "negative": negative, "latent": Wan22ImageToVideoLatent.execute(self.vae, start_image=picture, **room).args[0], "length": length}
        make = WanImageToVideo if end is None else WanFirstLastFrameToVideo
        wanted, unwanted, latent = make.execute(positive, negative, self.vae, start_image=picture, **room, **({} if end is None else {"end_image": self.fitted(end)})).args
        return {"positive": wanted, "negative": unwanted, "latent": latent, "length": length}

    def fitted(self, picture: torch.Tensor) -> torch.Tensor:
        """ComfyUI's film nodes shrink without smoothing, which breaks thin lines before the model ever sees them."""
        import comfy.utils

        return comfy.utils.common_upscale(picture[..., :3].movedim(-1, 1), self.width, self.height, "lanczos", "center").movedim(1, -1)


class LayMovement(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        import comfy.samplers

        return io.Schema(
            node_id="UnderlightLayMovement",
            display_name="Lay down the movement",
            category="Underlight/moving",
            description="The first part of the steps, with the high noise model. What moves, and where to, is decided here. A model that comes alone, such as Wan 5B, draws the whole way when it hands over at 0.",
            inputs=[
                io.Model.Input("model"),
                Shots.Input("shots", display_name="film"),
                io.Int.Input("seed", default=0, min=0, max=2**53 - 1, control_after_generate=True),
                io.Int.Input("steps", default=20, min=2, max=100, tooltip="Of the whole way. This part stops where the other model takes over."),
                io.Float.Input("cfg", default=3.5, min=1.0, max=20.0, step=0.1),
                io.Combo.Input("sampler", options=comfy.samplers.KSampler.SAMPLERS, default="euler"),
                io.Combo.Input("scheduler", options=comfy.samplers.KSampler.SCHEDULERS, default="simple"),
                io.Float.Input("hand_over", default=0.9, min=0.0, max=0.99, step=0.01, tooltip="How much noise is left when the other model takes over. Wan was trained for 0.9."),
            ],
            outputs=[Shots.Output("shots", display_name="film")],
        )

    @classmethod
    def execute(cls, model, shots: dict[str, Any], seed: int, steps: int, cfg: float, sampler: str, scheduler: str, hand_over: float) -> io.NodeOutput:
        way = {"seed": seed, "steps": steps, "cfg": cfg, "sampler": sampler, "scheduler": scheduler}
        noise = _noise(model, way)
        noise = noise[: measures.hand_over(noise, hand_over) + 1] if hand_over else noise
        return io.NodeOutput({**_drawn(model, shots, noise, way, fresh=True), "way": way, "noise": noise[-1]})


class FillDetail(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightFillDetail",
            display_name="Fill in detail",
            category="Underlight/moving",
            description="The rest of the way, with the low noise model. Seed and sampler stay what they were, and so do steps and CFG unless you set others: a few-step LoRA here wants 4 steps and a CFG of 1.",
            inputs=[
                io.Model.Input("model"),
                Shots.Input("shots", display_name="film"),
                io.Int.Input("steps", default=0, min=0, max=100, tooltip="Of the whole way, also what is done of it already. 0: as before."),
                io.Float.Input("cfg", default=0.0, min=0.0, max=20.0, step=0.1, tooltip="0: as before."),
            ],
            outputs=[Shots.Output("shots", display_name="film")],
        )

    @classmethod
    def execute(cls, model, shots: dict[str, Any], steps: int, cfg: float) -> io.NodeOutput:
        if not shots.get("noise"):
            raise ValueError("This film is finished, or nobody drew on it yet. Lay down the movement first, and let it hand over above 0.")
        way = {**shots["way"], **({"steps": steps} if steps else {}), **({"cfg": cfg} if cfg else {})}
        return io.NodeOutput({**_drawn(model, shots, measures.rest(_noise(model, way), shots["noise"]), way, fresh=False), "way": way, "noise": 0.0})


def _noise(model: Any, way: dict[str, Any]) -> list[float]:
    import comfy.samplers

    return comfy.samplers.calculate_sigmas(model.get_model_object("model_sampling"), way["scheduler"], way["steps"]).tolist()


def _drawn(model: Any, film: dict[str, Any], noise: list[float], way: dict[str, Any], fresh: bool) -> dict[str, Any]:
    """All parts of the film one after the other, so that a model is loaded once."""
    import comfy.model_management
    import comfy.sample
    import comfy.samplers
    import comfy.utils
    import latent_preview

    steps, parts = len(noise) - 1, film["parts"]
    show = latent_preview.get_previewer(model.load_device, model.model.latent_format)
    told = comfy.utils.ProgressBar(steps * len(parts))
    model = guard.stops_between_blocks(model)

    def one(place: int, part: dict[str, Any]) -> dict[str, Any]:
        latent = comfy.sample.fix_empty_latent_channels(model, part["latent"]["samples"])

        def step(number: int, clean: torch.Tensor, *_: Any) -> None:
            guard.watch_memory()
            told.update_absolute(place * steps + number + 1, steps * len(parts), show and show.decode_latent_to_preview_image("JPEG", clean))

        begins = comfy.sample.prepare_noise(latent, way["seed"] + place) if fresh else torch.zeros_like(latent, device="cpu")
        drawn = comfy.sample.sample_custom(
            model, begins, way["cfg"], comfy.samplers.sampler_object(way["sampler"]), torch.tensor(noise), part["positive"], part["negative"], latent,
            noise_mask=part["latent"].get("noise_mask"), callback=step, disable_pbar=not comfy.utils.PROGRESS_BAR_ENABLED, seed=way["seed"] + place,
        )
        return {**part, "latent": {**part["latent"], "samples": drawn}}

    guard.watch_memory()
    return {**film, "parts": [one(place, part) for place, part in enumerate(parts)]}


class Develop(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightDevelopFilm",
            display_name="Develop the film",
            category="Underlight/moving",
            description="Film becomes pictures. Where two parts meet, and where a loop closes, the picture both have is there once.",
            inputs=[Shots.Input("shots", display_name="film"), io.Vae.Input("vae")],
            outputs=[io.Image.Output("frames", display_name="pictures")],
        )

    @classmethod
    def execute(cls, shots: dict[str, Any], vae) -> io.NodeOutput:
        made = []
        for part, stays in zip(shots["parts"], measures.kept([part["length"] for part in shots["parts"]], shots["loop"])):
            guard.watch_memory()
            pictures = vae.decode(part["latent"]["samples"])
            made.append(pictures.reshape(-1, *pictures.shape[-3:])[stays])
        return io.NodeOutput(torch.cat(made) if len(made) > 1 else made[0])


class SaveClip(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightSaveClip",
            display_name="Save the clip",
            category="Underlight/moving",
            description="Writes an MP4 that plays everywhere, almost without loss, and the picture that stands for it.",
            inputs=[
                io.Image.Input("frames", display_name="pictures"),
                io.Float.Input("rate", default=16.0, min=1.0, max=120.0, step=1.0, display_name="frames a second"),
                io.String.Input("filename_prefix", default="underlight/clip"),
            ],
            outputs=[io.Video.Output("video")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, frames: Input.Image, rate: float, filename_prefix: str) -> io.NodeOutput:
        import numpy as np
        from PIL import Image

        height, width = frames.shape[1] // 2 * 2, frames.shape[2] // 2 * 2
        frames = frames[:, :height, :width]
        folder, name, number, inside, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory(), width, height)
        cover, clip = f"{name}_{number:05}_.png", f"{name}_{number:05}_.mp4"
        middle = frames[len(frames) // 2]
        Image.fromarray((middle.clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)).save(Path(folder) / cover, pnginfo=ui.ImageSaveHelper._create_png_metadata(cls), compress_level=4)
        video = InputImpl.VideoFromComponents(Types.VideoComponents(images=frames, audio=None, frame_rate=Fraction(rate)))
        known = {**({"prompt": cls.hidden.prompt} if cls.hidden.prompt else {}), **(cls.hidden.extra_pnginfo or {})}
        video.save_to(str(Path(folder) / clip), format=Types.VideoContainer.MP4, codec=Types.VideoCodec.H264, crf=12, metadata=json.loads(json.dumps(known)) or None)
        fact = {"frames": len(frames), "rate": rate}
        return io.NodeOutput(video, ui={
            "images": [{"filename": clip, "subfolder": inside, "type": "output"}], "animated": (True,), "cover": [{"filename": cover, "subfolder": inside, "type": "output"}], "underlight_facts": [fact],
        })
