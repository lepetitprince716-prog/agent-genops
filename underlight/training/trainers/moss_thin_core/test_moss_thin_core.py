import json

from underlight.training import recipes, trainers
from underlight.training.trainers.test_trainers import Place, plan_of


class MossThinCore(Place):
    def plan(self, **more) -> trainers.Plan:
        return plan_of(self.place, recipes.recipes()["moss-style"], "moss-thin-core", 16, **more)

    def rows(self, steps, **more) -> None:
        """What it writes down of every step, with the clock of this start."""
        with open(self.place / "run" / "all" / "progress.jsonl", "a", encoding="utf-8") as file:
            for place, step in enumerate(steps, 1):
                file.write(json.dumps({"step": step, "loss": 0.1, "grad_norm": 0.2, "skipped": 0, "elapsed_s": round(1.5 * place, 1), **more}) + "\n")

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
