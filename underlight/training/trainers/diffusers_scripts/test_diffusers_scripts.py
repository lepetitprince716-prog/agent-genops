import unittest

from underlight.training import layers
from underlight.training.test_outside import lora, pairs
from underlight.training.trainers.test_trainers import Place

ATTENTION = "attn.to_q attn.to_k attn.to_v attn.to_gate attn.to_out.0"
BLOCKS = [*(f"transformer_blocks.{n}" for n in range(28)), *(f"text_fusion.{which}_blocks.{n}" for which in ("layerwise", "refiner") for n in range(2))]
AROUND = "img_in time_embed.linear_1 time_embed.linear_2 time_mod_proj txt_in.linear_1 txt_in.linear_2 text_fusion.projector final_layer.linear"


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


if __name__ == "__main__":
    unittest.main()
