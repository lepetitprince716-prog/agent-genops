import unittest

from underlight.finish.asked import by_itself

KEEPS = """Make her laugh happily, with her teeth showing. Keep the same person, the same skin colour and the same light on the skin.
Put a light blue scarf around her neck
Change the shirt to light green
a dark green jumper
She wears a sun hat and sunglasses
Give him a black evening jacket
Paint her fingernails bright red
把毛衣改成红色
让她笑,皮肤颜色保持不变
给他剃个光头
给她戴太阳镜
口红换成大红色
笑顔にして、肌の色はそのまま
セーターを赤くして
활짝 웃게 해 줘
피부색은 그대로 두고 안경을 씌워 줘""".splitlines()
ASKS = """Warm orange evening light falls on her face from the left. Keep everything else unchanged.
make it night
She has a red sunburn on her face
His face is painted white like a clown
Give her heavy make-up
Replace her with a young woman with short curly hair
turn him into a robot
make her skin darker
in the style of a watercolour
把灯光调暗,变成晚上
给她化个浓妆
让他晒黑一点
把她换成一个老奶奶
黃昏的光照在他臉上
夕日が顔に当たっている
日焼けした顔にして
노을빛이 얼굴에 비치게 해 줘
화장을 진하게 해 줘""".splitlines()


class Asked(unittest.TestCase):
    def test_a_wish_about_something_else_does_not_ask_for_another_skin(self):
        for wish in KEEPS:
            with self.subTest(wish):
                self.assertEqual(by_itself(wish), 16)

    def test_light_make_up_sunburn_masks_and_other_people_are_asked_for(self):
        for wish in ASKS:
            with self.subTest(wish):
                self.assertEqual(by_itself(wish), 0)

    def test_where_nobody_can_read_the_wish_only_a_small_shift_counts_as_a_mistake(self):
        for wish in ("сделай её улыбку шире", "que sonría con los dientes", "اجعلها تبتسم"):
            with self.subTest(wish):
                self.assertEqual(by_itself(wish), 8)


if __name__ == "__main__":
    unittest.main()
