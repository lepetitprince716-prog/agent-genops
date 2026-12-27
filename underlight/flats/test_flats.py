import unittest
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from underlight.flats import areas_redrawn, paint, regions, shade, split, stack
from underlight.flats.paper import most_frequent

SKIN, CLOTH, HAIR, SKY = (
    np.array(colour, np.float32) / 255
    for colour in ((250, 224, 208), (70, 96, 150), (226, 130, 72), (232, 240, 250))
)


@dataclass(frozen=True)
class Drawing:
    truth: np.ndarray
    lines: np.ndarray
    colours: np.ndarray

    @property
    def painted(self) -> np.ndarray:
        return self.colours[self.truth]

    @property
    def rgba(self) -> np.ndarray:
        ink = np.full(self.lines.shape + (3,), 0.1, np.float32)
        return np.dstack([ink, self.lines])


def drawing(side: int = 768, stroke: float = 4.0, openings: int = 0) -> Drawing:
    unit = side / 768
    y, x = np.mgrid[:side, :side] / unit
    head = np.hypot(y - 250, x - 440) - 150
    body = np.maximum(np.abs(y - 580) - 130, np.abs(x - 480) - 200 + 0.09 * (y - 450))
    left = np.hypot(y - 260, x - 380) - 34
    right = np.hypot(y - 260, x - 500) - 34
    truth = np.zeros((side, side), int)
    outline = np.full((side, side), np.inf)
    colours = [SKY]
    shapes = [(body, CLOTH), (head, SKIN), (left, CLOTH), (right, CLOTH)]
    for index in range(5):
        centre = 60 + 32 * index + 18 * np.sin(y / 60)
        width = 9 * np.clip((640 - y) / 300, 0, 1)
        strand = np.maximum(np.abs(x - centre) - width, np.maximum(120 - y, y - 640))
        shapes.append((strand, HAIR))
    for index, (shape, colour) in enumerate(shapes, 1):
        inside = shape < 0
        truth[inside] = index
        outline = np.where(inside, -shape, np.minimum(outline, shape))
        colours.append(colour)
    lines = np.clip((stroke / 2 - outline) * unit + 0.5, 0, 1).astype(np.float32)
    generator = np.random.default_rng(5)
    centres = np.argwhere(outline * unit < 0.6)
    rows, columns = np.mgrid[:side, :side]
    for row, column in centres[generator.choice(len(centres), openings, replace=False)]:
        radius = generator.uniform(3, 8) * unit / 2
        lines[np.hypot(rows - row, columns - column) < radius] = 0
    return Drawing(truth, lines, np.array(colours, np.float32))


def rand_index(one: np.ndarray, two: np.ndarray) -> float:
    one = np.unique(one, return_inverse=True)[1].ravel()
    two = np.unique(two, return_inverse=True)[1].ravel()
    table = np.bincount(one * (two.max() + 1) + two).astype(float)

    def couples(counts: np.ndarray) -> float:
        return float((counts * (counts - 1)).sum() / 2)

    both, first, second = couples(table), couples(np.bincount(one)), couples(np.bincount(two))
    expected = first * second / couples(np.array([one.size]))
    return (both - expected) / ((first + second) / 2 - expected)


def away(lines: np.ndarray, distance: float) -> np.ndarray:
    return ndimage.distance_transform_edt(lines < 0.1) > distance


class Regions(unittest.TestCase):
    def test_openings_are_closed(self) -> None:
        picture = drawing(openings=40)
        labels = regions(picture.lines)
        self.assertGreaterEqual(rand_index(labels, picture.truth), 0.97)
        self.assertLess(rand_index(regions(picture.lines, gap=0), picture.truth), 0.97)
        owners = [np.bincount(labels[picture.truth == part]) for part in range(10)]
        self.assertEqual(len({int(count.argmax()) for count in owners}), 10)
        self.assertGreater(min(count.max() / count.sum() for count in owners), 0.8)

    def test_every_pixel_has_a_label_and_areas_meet_mid_stroke(self) -> None:
        picture = drawing(stroke=9.0)
        labels = regions(picture.lines)
        self.assertEqual(labels.dtype, np.int32)
        self.assertGreaterEqual(labels.min(), 1)
        covered = picture.lines > 0.9
        wrong = np.zeros(labels.shape, bool)
        for label in np.unique(labels):
            inside = labels == label
            wrong |= inside & (picture.truth != np.bincount(picture.truth[inside]).argmax())
        deep = ndimage.distance_transform_edt(picture.truth == ndimage.minimum_filter(picture.truth, 3)) > 2
        self.assertLess((wrong & covered & deep).sum() / covered.sum(), 0.03)

    def test_thin_strands_survive_and_specks_do_not(self) -> None:
        lines = np.zeros((600, 600), np.float32)
        lines[100:500, 298:300] = lines[100:500, 303:305] = 1
        lines[100:102, 298:305] = lines[498:500, 298:305] = 1
        lines[50:57, 50:57] = 1
        lines[52:54, 52:54] = 0
        labels = regions(lines)
        self.assertNotEqual(labels[300, 301], labels[300, 200])
        self.assertTrue((labels[110:490, 301] == labels[300, 301]).all())
        self.assertEqual(labels[53, 53], labels[20, 20])

    def test_sizes(self) -> None:
        for side in (512, 1500):
            with self.subTest(side=side):
                picture = drawing(side, openings=20)
                self.assertGreaterEqual(rand_index(regions(picture.lines), picture.truth), 0.97)

    def test_blank_and_solid(self) -> None:
        for value in (0.0, 1.0):
            self.assertEqual(np.unique(regions(np.full((64, 80), value, np.float32))).size, 1)

    def test_bad_input(self) -> None:
        with self.assertRaises(ValueError):
            regions(np.zeros((8, 8, 3), np.float32))
        with self.assertRaises(TypeError):
            regions(np.zeros((8, 8), np.uint8))


class Paint(unittest.TestCase):
    def test_messy_guide_gives_the_true_colours(self) -> None:
        picture = drawing()
        ink = picture.lines[..., None]
        noise = np.random.default_rng(1).normal(0, 0.012, picture.painted.shape)
        guide = picture.painted * (1 - ink) + 0.1 * ink
        guide = np.roll(ndimage.gaussian_filter(guide, (1.5, 1.5, 0)), (2, -3), (0, 1)) + noise
        labels = regions(picture.lines)
        for lines in (None, picture.lines):
            flat = paint(labels, guide.clip(0, 1), lines=lines)
            clear = away(picture.lines, 1)
            error = np.abs(flat - picture.painted).max(2)[clear]
            self.assertLess(np.quantile(error, 0.995), 0.03)

    def test_same_material_is_one_exact_colour(self) -> None:
        picture = drawing()
        guide = picture.painted.copy()
        for index in range(5, 10):
            guide[picture.truth == index] += 0.004 * (index - 7)
        flat = paint(regions(picture.lines), guide)
        hair = away(picture.lines, 1) & (picture.truth >= 5)
        self.assertEqual(len(np.unique(flat[hair], axis=0)), 1)
        self.assertEqual(len(np.unique(flat.reshape(-1, 3), axis=0)), 4)

    def test_base_is_the_lit_colour(self) -> None:
        labels = np.ones((300, 300), np.int32)
        guide = np.full((300, 300, 3), CLOTH)
        guide[:, :165] = CLOTH * 0.7
        guide[100:120, 200:220] = 1.0
        self.assertLess(np.abs(paint(labels, guide)[0, 0] - CLOTH).max(), 0.01)

    def test_region_in_full_shadow_keeps_its_material(self) -> None:
        labels = np.ones((300, 300), np.int32)
        labels[:, 200:] = 2
        labels[:, 260:] = 3
        guide = np.full((300, 300, 3), HAIR)
        guide[150:] = HAIR * np.array([0.78, 0.7, 0.8])
        guide[:, 200:] = HAIR * np.array([0.78, 0.7, 0.8])
        guide[:, 260:] = CLOTH
        flat = paint(labels, guide.astype(np.float32))
        self.assertTrue((flat[0, 230] == flat[0, 0]).all())
        self.assertLess(np.abs(flat[0, 0] - HAIR).max(), 0.01)
        self.assertLess(np.abs(flat[0, 280] - CLOTH).max(), 0.01)

    def test_palette_is_exact(self) -> None:
        picture = drawing()
        palette = np.array([[0.9, 0.5, 0.3], [0.25, 0.4, 0.6], [1, 0.9, 0.8], [0.9, 0.95, 1]], np.float32)
        flat = paint(regions(picture.lines), picture.painted, palette=palette)
        used = np.unique(flat.reshape(-1, 3), axis=0)
        self.assertTrue(all((colour == palette).all(1).any() for colour in used))
        self.assertTrue((flat[20, 20] == palette[3]).all())
        self.assertTrue((flat[600, 380] == palette[1]).all())


class Split(unittest.TestCase):
    def test_undrawn_material_edge_divides_but_shade_does_not(self) -> None:
        labels = np.ones((400, 400), np.int32)
        guide = np.full((400, 400, 3), HAIR)
        guide[:, 300:] = 0.97
        guide[200:, :300] *= 0.8
        parts = split(labels, guide)
        self.assertEqual(parts.max(), 2)
        self.assertGreater(rand_index(parts, np.arange(400)[None].repeat(400, 0) >= 300), 0.97)

    def test_gradient_stays_whole(self) -> None:
        ramp = np.linspace(0, 1, 400, dtype=np.float32)[:, None, None]
        guide = np.broadcast_to(HAIR * (1 - ramp) + CLOTH * ramp, (400, 400, 3))
        self.assertEqual(split(np.ones((400, 400), np.int32), guide).max(), 1)


class Shading(unittest.TestCase):
    def setUp(self) -> None:
        self.drawing = drawing()
        height, width = self.drawing.truth.shape
        flat = self.drawing.painted
        cel = np.ones((height, width, 1), np.float32)
        cel[560:640] = 0.72
        soft = np.linspace(0.75, 1, width, dtype=np.float32)[None, :, None]
        glow = np.zeros_like(cel)
        glow[480:520, 300:460] = 0.3
        self.surface = 1 - (1 - flat * cel * soft) * (1 - glow)
        ink = self.drawing.lines[..., None]
        self.coloured = self.surface * (1 - ink) + 0.1 * ink
        self.layers = shade(self.coloured, flat, self.drawing.lines)

    def test_layers_rebuild_the_picture(self) -> None:
        nothing = np.zeros_like(self.drawing.rgba)
        rebuilt = stack(self.drawing.painted, self.layers, nothing)
        error = np.abs(rebuilt - self.surface).mean(2)
        self.assertLess(error[away(self.drawing.lines, 3)].mean(), 1 / 255)
        self.assertLess(error[self.drawing.lines > 0.5].mean(), 12 / 255)
        full = stack(self.drawing.painted, self.layers, self.drawing.rgba)
        self.assertLess(np.abs(full - self.coloured).mean(), 3 / 255)

    def test_flat_picture_leaves_empty_layers(self) -> None:
        ink = self.drawing.lines[..., None]
        for shift in ((0, 0), (2, 3)):
            drawn = self.drawing.painted * (1 - ink) + 0.1 * ink
            drawn = np.roll(ndimage.gaussian_filter(drawn, (0.8, 0.8, 0)), shift, (0, 1))
            layers = shade(drawn, self.drawing.painted, self.drawing.lines)
            self.assertGreater(np.quantile(layers.shadow, 0.005), 0.9)
            self.assertLess(np.quantile(layers.light, 0.995), 0.1)

    def test_cel_edge_stays_crisp_and_gradient_soft(self) -> None:
        column = self.layers.shadow[540:580, 380, 0]
        self.assertGreater(np.abs(np.diff(column)).max(), 0.2)
        row = self.layers.shadow[540, 240:520, 0]
        self.assertLess(np.abs(np.diff(row)).max(), 0.01)

    def test_stack_order(self) -> None:
        rgba = np.zeros_like(self.drawing.rgba)
        rgba[..., 3] = 1
        self.assertEqual(stack(self.drawing.painted, self.layers, rgba).max(), 0)



class OpenOutline(unittest.TestCase):
    def test_an_animal_whose_outline_stays_open_does_not_take_the_colour_of_the_sky(self):
        from scipy.ndimage import gaussian_filter
        from underlight.flats.areas import find_areas

        down, across = np.mgrid[0:600, 0:800]
        body = ((across - 400) / 210) ** 2 + ((down - 300) / 130) ** 2
        marks = np.zeros((600, 800, 4), np.float32)
        marks[..., 3] = (np.abs(np.sqrt(body) - 1) < 0.012) & (across < 480)
        guide = np.where((down > 330)[..., None], (0.70, 0.76, 0.38), (0.75, 0.87, 0.95)).astype(np.float32)
        guide[230:330] = (0.70, 0.83, 0.86)
        guide[290:330] = (0.70, 0.80, 0.62)
        guide[body < 1] = (0.55, 0.22, 0.05)
        guide[(body < 1) & (down > 350)] = (0.30, 0.16, 0.06)
        guide = gaussian_filter(guide, (1.6, 1.6, 0))
        painted = find_areas(marks, guide).picture((600, 800))
        for (y, x), wanted in (((300, 400), (0.55, 0.22, 0.05)), ((60, 60), (0.75, 0.87, 0.95)), ((560, 60), (0.70, 0.76, 0.38))):
            self.assertLess(np.abs(painted[y, x] - wanted).max(), 0.05)



class EmptyPaper(unittest.TestCase):
    """What a model puts around a figure after a second picture: a sea, a rock, a flower."""

    def setUp(self) -> None:
        down, across = np.mgrid[0:600, 0:800]
        away = np.hypot(down - 300, across - 400)
        self.marks = np.zeros((600, 800, 4), np.float32)
        self.marks[..., 3] = np.abs(away - 150) < 2.5
        self.inside, self.outside = away < 140, away > 160
        self.guide = np.where((down > 200)[..., None], SKY, HAIR).astype(np.float32)
        self.guide[500:560, 60:200] = CLOTH
        self.guide[away < 150] = SKIN
        self.guide[self.marks[..., 3] > 0] = 0.1

    def painted(self, guide: np.ndarray) -> np.ndarray:
        return areas_redrawn(self.marks, guide)[0].picture((600, 800))

    def cleared(self, guide: np.ndarray | None = None) -> np.ndarray:
        return areas_redrawn(self.marks, self.guide if guide is None else guide, ground=False)[0].picture((600, 800))

    def colours(self, painted: np.ndarray, where: np.ndarray) -> int:
        return len(np.unique(painted[where], axis=0))

    def test_it_gets_the_colour_it_has_most_often_and_the_figure_keeps_its_own(self) -> None:
        self.assertGreater(self.colours(self.painted(self.guide), self.outside), 1)
        painted = self.cleared()
        self.assertEqual((self.colours(painted, self.outside), self.colours(painted, self.inside)), (1, 1))
        self.assertLess(np.abs(painted[20, 20] - SKY).max(), 0.01)
        self.assertLess(np.abs(painted[300, 400] - SKIN).max(), 0.01)

    def test_a_lighter_shape_beside_it_does_not_make_it_lighter(self) -> None:
        self.guide[(np.mgrid[0:600, 0:800][1] > 400) & self.inside] = SKIN * 0.7
        self.guide[self.outside] = SKIN * 0.7
        painted = self.cleared()
        self.assertLess(np.abs(painted[20, 20] - SKIN * 0.7).max(), 0.01)

    def test_white_paper_stays_as_white_as_it_was_painted(self) -> None:
        self.assertEqual(most_frequent(np.ones((9, 3), np.float32)).tolist(), [1, 1, 1])
        self.guide[self.outside] = 1
        self.assertEqual(self.cleared()[20, 20].tolist(), [1, 1, 1])

    def test_a_fold_across_the_paper_does_not_make_two_of_it(self) -> None:
        self.marks[298:301, :250, 3] = self.marks[298:301, 550:, 3] = 1
        painted = self.cleared()
        self.assertEqual(self.colours(painted, self.outside), 1)

    def test_gaps_between_strokes_on_the_paper_go_with_it(self) -> None:
        self.marks[508:552, 70:190:12, 3] = self.marks[508:552, 71:190:12, 3] = self.marks[[508, 509, 550, 551], 70:180, 3] = 1
        painted = self.cleared()
        self.assertEqual(self.colours(painted, self.outside), 1)

    def test_a_part_of_the_figure_with_an_open_outline_keeps_its_colour(self) -> None:
        down, across = np.mgrid[0:600, 0:800]
        away, ear = np.hypot(down - 300, across - 400), np.hypot(down - 200, across - 510)
        self.marks[..., 3] = (np.abs(away - 150) < 1) | (np.abs(ear - 70) < 1) & (down < 200) & (away > 150)
        self.guide[:] = SKY
        self.guide[(away < 150) | (ear < 70)] = HAIR
        painted = self.cleared()
        self.assertLess(np.abs(painted[170, 540] - HAIR).max(), 0.02)
        self.assertLess(np.abs(painted[20, 20] - SKY).max(), 0.01)

    def test_a_drawn_room_stays_as_it_was_painted(self) -> None:
        self.marks[[200, 201], :, 3] = 1
        self.assertEqual(self.cleared().tolist(), self.painted(self.guide).tolist())

    def test_a_guide_smaller_than_the_drawing_and_a_blank_sheet(self) -> None:
        painted = self.cleared(self.guide[::2, ::2])
        self.assertEqual(self.colours(painted, self.outside), 1)
        self.marks[:] = 0
        self.assertEqual(self.cleared().shape, (600, 800, 3))


class Redrawn(unittest.TestCase):
    """What a model that edits pictures gives back: its own lines, closed where the drawing leaves them open."""

    def setUp(self) -> None:
        self.down, self.across = np.mgrid[0:600, 0:800]
        self.marks = np.zeros((600, 800, 4), np.float32)
        self.guide = np.full((600, 800, 3), SKY, np.float32)

    def add(self, shape: np.ndarray, colour: np.ndarray, undrawn: np.ndarray | bool = False) -> None:
        """A shape, below 0 inside, that the model closes with its own line where the drawing has none."""
        self.guide[shape < 0] = colour
        self.guide[np.abs(shape) < 2] = 0.1
        self.marks[..., 3] = np.where((np.abs(shape) < 2) & ~np.asarray(undrawn), 1, self.marks[..., 3])

    def half_in_shadow(self, shape: np.ndarray, tint: np.ndarray | float) -> None:
        self.add(shape, CLOTH)
        self.guide[(shape < -2) & (self.across > 420)] = CLOTH * tint

    def box(self, top: int, left: int, bottom: int, right: int) -> np.ndarray:
        return np.maximum(np.maximum(top - self.down, self.down - bottom), np.maximum(left - self.across, self.across - right))

    def test_an_open_leg_keeps_its_colour_on_an_open_floor(self) -> None:
        self.guide[:] = (0.80, 0.78, 0.76)
        self.add(self.box(60, 300, 300, 500), CLOTH)
        self.add(self.box(300, 370, 540, 420), SKIN, undrawn=self.down > 440)
        for ground in (False, True):
            painted = areas_redrawn(self.marks, self.guide, ground=ground)[0].picture((600, 800))
            self.assertLess(np.abs(painted[[330, 420, 500, 530], 395] - SKIN).max(), 0.02)
            self.assertLess(np.abs(painted[500, [100, 340, 450, 700]] - self.guide[500, 100]).max(), 0.02)

    def test_a_light_head_beside_white_teeth_stays_as_light_as_it_was_painted(self) -> None:
        green = np.array((0.66, 0.78, 0.62), np.float32)
        self.add(self.box(100, 200, 400, 600), green)
        self.add(self.box(300, 300, 340, 500), np.ones(3, np.float32))
        self.half_in_shadow(self.box(420, 200, 560, 600), green)
        painted = areas_redrawn(self.marks, self.guide, ground=False)[0].picture((600, 800))
        self.assertLess(np.abs(painted[[150, 250, 380], 400] - green).max(), 0.02)

    def test_a_stick_between_two_lines_has_its_own_colour(self) -> None:
        wood = np.array((0.45, 0.30, 0.20), np.float32)
        self.add(self.box(200, 100, 420, 300), wood)
        self.add(self.box(300, 300, 309, 700), wood)
        painted = areas_redrawn(self.marks, self.guide, ground=False)[0].picture((600, 800))
        self.assertLess(np.abs(painted[304, 350:650] - wood).max(), 0.02)

    def test_a_flower_the_model_set_beside_the_figure_goes_and_a_drawn_one_stays(self) -> None:
        self.add(self.box(60, 300, 540, 500), SKIN)
        self.add(np.hypot(self.down - 200, self.across - 120) - 30, HAIR, undrawn=True)
        self.add(np.hypot(self.down - 200, self.across - 680) - 30, HAIR)
        painted = areas_redrawn(self.marks, self.guide, ground=False)[0].picture((600, 800))
        self.assertLess(np.abs(painted[200, 120] - SKY).max(), 0.02)
        self.assertLess(np.abs(painted[200, 680] - HAIR).max(), 0.02)

    def test_two_shades_on_both_sides_of_a_drawn_line_stay_apart(self) -> None:
        wall = np.array((0.86, 0.84, 0.80), np.float32)
        ground = wall * 0.75
        self.guide[:] = np.where((self.down < 330)[..., None], wall, ground)
        self.marks[329:332, :, 3] = 1
        self.guide[329:332] = 0.1
        self.half_in_shadow(self.box(200, 300, 500, 500), 0.75)
        painted = areas_redrawn(self.marks, self.guide, ground=False)[0].picture((600, 800))
        self.assertLess(np.abs(painted[100, [100, 700]] - wall).max(), 0.02)
        self.assertLess(np.abs(painted[550, [100, 700]] - ground).max(), 0.02)

    def test_what_the_other_picture_does_not_have_takes_its_colours_and_the_rest_stays(self) -> None:
        orange, violet, lilac, skin = (np.array(colour, np.float32) for colour in ((0.92, 0.50, 0.10), (0.35, 0.33, 0.60), (0.72, 0.68, 0.88), (0.93, 0.76, 0.66)))
        like = np.zeros((90, 120, 3), np.float32)
        like[:45], like[45:] = violet, lilac
        self.add(self.box(100, 100, 300, 300), orange)
        self.add(self.box(100, 300, 300, 500), orange * 0.55)
        self.add(self.box(100, 500, 300, 700), violet)
        self.add(self.box(300, 300, 400, 500), skin)
        self.add(self.box(120, 120, 150, 180), np.ones(3, np.float32))
        areas, guide = areas_redrawn(self.marks, self.guide, ground=False, like=like)
        painted = areas.picture((600, 800))
        light, dark = painted[200, 200], painted[200, 400]
        self.assertLess(min(np.abs(light - violet).max(), np.abs(light - lilac).max()), 0.02)
        self.assertGreater(np.abs(light - dark).max(), 0.2)
        for at, colour in (((200, 600), violet), ((350, 400), skin), ((135, 150), np.ones(3)), ((550, 100), SKY)):
            self.assertLess(np.abs(painted[at] - colour).max(), 0.02)
        self.assertLess(np.abs(guide[200, 200] - light).max(), 0.05)


if __name__ == "__main__":
    unittest.main()
