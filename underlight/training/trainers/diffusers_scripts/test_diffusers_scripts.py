import json
import struct
import unittest

from underlight.training import bringing_back, layers, state
from underlight.training.test_outside import lora, pairs
from underlight.training.test_training import Home
from underlight.training.trainers import about, copies
from underlight.training.trainers.test_trainers import Place

ATTENTION = "attn.to_q attn.to_k attn.to_v attn.to_gate attn.to_out.0"
BLOCKS = [*(f"transformer_blocks.{n}" for n in range(28)), *(f"text_fusion.{which}_blocks.{n}" for which in ("layerwise", "refiner") for n in range(2))]
AROUND = "img_in time_embed.linear_1 time_embed.linear_2 time_mod_proj txt_in.linear_1 txt_in.linear_2 text_fusion.projector final_layer.linear"


class Found(Place):
    def test_the_folder_it_was_cloned_to_and_the_one_of_the_programs_are_the_same_copy(self):
        self.text("diffusers/src/diffusers/__init__.py", '__version__ = "0.38.0"\n')
        programs = self.text("diffusers/examples/dreambooth/train_dreambooth_lora_sdxl.py", "").parent
        for named in (self.base / "diffusers", programs):
            with self.subTest(named=named.name):
                copy, = copies.at(about.everyone(), named)
                self.assertEqual((copy.about.name, copy.version, copy.folder, copy.source), ("diffusers scripts", "0.38.0", self.base / "diffusers", programs))
                self.assertEqual([base for base in copy.about.bases if copy.can(base)], ["illustrious"], "the one for Krea 2 came with 0.39.0")


class Finished(Place):
    def krea2(self, parts: str, around: str = "") -> layers.Layers:
        """What is read from a Krea 2 with these layers in every block, called as the script calls them."""
        names = [*(f"{block}.{part}" for block in BLOCKS for part in parts.split()), *around.split()]
        return layers.read(lora(self.base / "pytorch_lora_weights.safetensors", {name: shape for one in names for name, shape in pairs(f"transformer.{one}", 6144, "lora_A.weight", "lora_B.weight", False).items()}))

    def test_a_krea_2_is_known_by_the_layers_the_script_trains(self):
        for parts, around, count in ((f"{ATTENTION} ff.up ff.down", AROUND, 232), (ATTENTION, "", 160)):
            with self.subTest(count=count):
                found = self.krea2(parts, around)
                self.assertEqual((found.base, found.count), ("krea2", count))
                self.assertEqual(found.names["transformer.transformer_blocks.27.attn.to_out.0.lora_B.weight"], "diffusion_model.transformer_blocks.27.attn.to_out.0.lora_B.weight")

    def test_an_sdxl_whose_reading_was_trained_along_says_so(self):
        """With `--train_text_encoder` the script writes these names for its two readers."""
        drawing = pairs("unet.down_blocks.1.attentions.0.transformer_blocks.0.attn2.to_k", 2048, "lora.down.weight", "lora.up.weight", False)
        for reader in ("text_encoder.encoder", "text_encoder_2.text_model.encoder"):
            with self.subTest(reader=reader):
                found = layers.read(lora(self.base / "a.safetensors", {**drawing, **pairs(f"{reader}.layers.0.self_attn.k_proj", 768, "lora_linear_layer.down.weight", "lora_linear_layer.up.weight", False)}))
                self.assertEqual((found.base, found.count, found.reader), ("illustrious", 1, True))
        self.assertFalse(layers.read(lora(self.base / "b.safetensors", drawing)).reader)


class Back(Home):
    def test_a_krea_2_acts_as_strongly_as_it_was_trained(self):
        """`--rank` and `--lora_alpha` are two words there, and the second one ends in the notes alone, where ComfyUI does not look."""
        layer = pairs("transformer.transformer_blocks.0.attn.to_gate", 6144, "lora_A.weight", "lora_B.weight", False)
        for fill, (said, needed) in enumerate((({"lora_alpha": 32}, True), ({"lora_alpha": 8}, False), ({"lora_alpha": 32, "use_rslora": True}, False), ({"lora_alpha": "32"}, False), ({}, False)), 1):
            with self.subTest(said=said):
                notes = {f"transformer.{name}": value for name, value in {"r": 8, **said}.items()}
                file = lora(self.base / str(fill) / "pytorch_lora_weights.safetensors", layer, {"lora_adapter_metadata": json.dumps(notes)}, fill)
                training = bringing_back.train_bring_back(self.call, [str(file)], trigger="@dots7").result["training"]
                version, = state.read(self.call, training).run.versions
                taken = state.folder(self.call, training) / version.file
                self.assertEqual([name for name in layers.header(taken)[0] if name.endswith(".alpha")], ["diffusion_model.transformer_blocks.0.attn.to_gate.alpha"] if needed else [])
                if needed:
                    self.assertEqual(struct.unpack("<f", taken.read_bytes()[-4:]), (32,))
                again = bringing_back.train_bring_back(self.call, [str(file), str(taken)], training).result
                self.assertEqual(again["same_as_another"], [taken.name, file.name])

    def test_a_kept_state_that_was_named_too_is_not_said_to_be_left_lying(self):
        layer = pairs("unet.down_blocks.1.attentions.0.transformer_blocks.0.attn2.to_k", 2048, "lora.down.weight", "lora.up.weight", False)
        last, five, ten = (lora(self.base / "out" / file, layer, fill=fill) for fill, file in enumerate(("pytorch_lora_weights.safetensors", "checkpoint-5/pytorch_lora_weights.safetensors", "checkpoint-10/pytorch_lora_weights.safetensors"), 1))
        lora(ten.with_name("another.safetensors"), layer, fill=4)
        for named, count, left in (([last.parent], 1, "checkpoint-10, checkpoint-5"), ([last.parent, five.parent], 2, "checkpoint-10"), ([last.parent, five, ten], 3, "checkpoint-10"), ([last.parent, five, ten.parent], 4, "")):
            with self.subTest(named=named):
                told = bringing_back.train_bring_back(self.call, [str(path) for path in named], trigger="@dots7").result
                self.assertEqual(len(told["versions"]), count)
                self.assertEqual([note for note in told["notes"] if "checkpoint-" in note], [self.call.say("training.back.note.deeper", names=left)] if left else [])


if __name__ == "__main__":
    unittest.main()
