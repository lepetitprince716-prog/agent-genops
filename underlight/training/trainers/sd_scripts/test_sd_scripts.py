import unittest
from dataclasses import replace

from underlight.training import recipes, trainers
from underlight.training.trainers import handing
from underlight.training.trainers.test_trainers import Place, plan_of


class SdScripts(Place):
    def plan(self, recipe: str = "anima-style", size: int = 16, **values):
        plan = plan_of(self.place, recipes.recipes()[recipe], "sd-scripts", size)
        return trainers.begin(replace(plan, shows=[], values={**plan.values, **values}), self.place, 1)

    def left_out(self, **values):
        return set(handing.hand(self.plan(**values)).left_out)

    def test_a_word_that_does_not_count_beside_this_way_to_draw_a_step_is_told(self):
        """Its log: discrete_flow_shift=3.0 (IGNORED for timestep_sampling='sigmoid'; only 'sigma', 'shift' and 'truncated_logit_normal' use it)."""
        self.assertEqual(self.left_out(shift=3), {"shift"})
        self.assertEqual(self.left_out(shift=3, timesteps="flux_shift"), {"shift"})
        self.assertEqual(self.left_out(shift=3, timesteps="shift"), set())
        self.assertEqual(self.left_out(shift=3, timesteps="sigma"), {"timestep_scale"})
        self.assertEqual(self.left_out(shift=1, timestep_scale=1, timesteps="uniform"), set())
        for weighting in ("logit_normal", "mode"):
            self.assertEqual(self.left_out(weighting=weighting), {"weighting"})
            self.assertEqual(self.left_out(weighting=weighting, timesteps="sigma", timestep_scale=1), set())
        for weighting in ("sigma_sqrt", "cosmap", "none"):
            self.assertEqual(self.left_out(weighting=weighting), set())


if __name__ == "__main__":
    unittest.main()
