import json

from underlight.training import recipes, trainers
from underlight.training.trainers.test_trainers import Place, plan_of


class MossThinCore(Place):
    def plan(self, **more) -> trainers.Plan:
        return plan_of(self.place, recipes.recipes()["moss-style"], "moss-thin-core", 16, **more)

    def rows(self, steps, **more) -> None:
        """What it writes down of every step."""
        with open(self.place / "run" / "all" / "progress.jsonl", "a", encoding="utf-8") as file:
            file.writelines(json.dumps({"step": step, "loss": 0.1, "grad_norm": 0.2, "elapsed_s": 1.5 * step, **more}) + "\n" for step in steps)

    def test_a_second_start_is_loading_until_its_own_first_step(self):
        plan = self.plan()
        trainers.commands(plan, self.place, 1)
        self.assertFalse(trainers.ask_to_stop(plan, self.place, 1))
        self.rows(range(1, 31))
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.phase, seen.step, seen.seconds_per_step), ("training", 30, 1.5))
        trainers.commands(plan, self.place, 2, "auto", 24)
        self.assertEqual((trainers.seen(plan, self.place, 2).phase, trainers.seen(plan, self.place, 2).step), ("starting", 0))
        self.assertFalse(trainers.ask_to_stop(plan, self.place, 2), "it has nothing to save yet, so nobody waits for it")
        self.rows(range(25, 27))
        seen = trainers.seen(plan, self.place, 2)
        self.assertEqual((seen.phase, seen.step, seen.seconds_per_step), ("training", 26, 1.5))
        self.assertTrue(trainers.ask_to_stop(plan, self.place, 2))

    def test_the_loss_is_told_and_a_training_that_throws_every_step_away_has_lost_its_numbers(self):
        plan = self.plan()
        trainers.commands(plan, self.place, 1)
        self.rows(range(1, 5), loss=0.2)
        self.rows(range(5, 14), loss=None, grad_norm=None)
        self.rows(range(14, 16), loss=0.5)
        seen = trainers.seen(plan, self.place, 1)
        self.assertAlmostEqual(seen.loss, 0.3)
        self.assertEqual(seen.error, "", "it came back")
        self.rows(range(16, 26), loss=None, grad_norm=None)
        self.assertEqual(trainers.seen(plan, self.place, 1).error, "not a number")
