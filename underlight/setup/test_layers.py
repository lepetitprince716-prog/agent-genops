"""Every part can be taken alone: what a part imports lies below it, and is something that part gives away.

The layers stand in one table of `ARCHITECTURE.md`. Imports inside functions count too, and those of tests: a part that
is taken alone brings its tests along.
"""
import unittest

from underlight.setup.layers import Pack, is_for_builders


class Layers(unittest.TestCase):
    pack = Pack()

    def test_every_part_has_its_place_in_the_table(self):
        self.assertEqual(self.pack.parts - set(self.pack.layers), set(), "write these into the table of layers in ARCHITECTURE.md, above all they import")

    def test_a_part_imports_only_what_lies_below_it(self):
        heights = self.pack.layers
        up = [
            f"{taken}: {taken.by} imports {taken.part}, which does not lie below it. Let {taken.part} hand it in when it loads (`hub.Handed`), or write this where {taken.part} is"
            for taken in self.pack.imports if not taken.in_a_test and heights.get(taken.part, 0) >= heights.get(taken.by, 0)
        ]
        self.assertEqual(up, [], "\n" + "\n".join(up))

    def test_a_part_takes_only_what_another_gives(self):
        inside = [
            f"{taken}: takes `{taken.name}` from the inside of {taken.part}. Name it in `__all__` of {taken.part}/__init__.py and write `from ..{taken.part} import {taken.name}`"
            for taken in self.pack.imports if not taken.in_a_test and (taken.inner or taken.name and taken.name not in self.pack.given(taken.part))
        ]
        self.assertEqual(inside, [], "\n" + "\n".join(inside))

    def test_a_test_needs_only_what_comes_along_with_its_part(self):
        always = {"desk", *self.pack.below("desk")}
        missing = [
            f"{taken}: this test needs {taken.part}, which does not come along when somebody takes {taken.by} alone. Test it where {taken.part} is"
            for taken in self.pack.imports if taken.in_a_test and not is_for_builders(taken.file) and taken.part not in {*self.pack.below(taken.by), *always}
        ]
        self.assertEqual(missing, [], "\n" + "\n".join(missing))


if __name__ == "__main__":
    unittest.main()
