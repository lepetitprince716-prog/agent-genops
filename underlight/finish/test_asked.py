import unittest

from underlight.finish.asked import by_itself

KEEPS = """Make her laugh happily, with her teeth showing. Keep the same person, the same skin colour and the same light on the skin.
Put a light blue scarf around her neck
Change the shirt to light green
a dark green jumper
She wears a sun hat and sunglasses
Give him a black evening jacket
把毛衣改成红色
让她笑,皮肤颜色保持不变
给他剃个光头
给她戴太阳镜
笑顔にして、肌の色はそのまま
セーターを赤くして
make him laugh
let him wink
make them smile
give him a hat
remove his glasses
whiten his teeth
シャツを白くして
把衬衫换成白色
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
whiten her face
给她美白一下
让她皮肤变白
顔を色白にして
色白にして
月明かりで
얼굴을 하얗게 해 줘
달빛 아래에서
把灯光调暗,变成晚上
给她化个浓妆
让他晒黑一点
把她换成一个老奶奶
黃昏的光照在他臉上
夕日が顔に当たっている
日焼けした顔にして
노을빛이 얼굴에 비치게 해 줘
화장을 진하게 해 줘""".splitlines()

ON_THE_SKIN = """make her blush
Paint her fingernails bright red
give him a moustache
red cheeks
mud on his face
give her red lipstick
a scar across his cheek
a dragon tattoo on his neck
她脸红了
讓她臉紅
口红换成大红色
脸上有泥
她害羞地笑
頬を赤らめて
口紅を赤くして
顔に泥をつけて
볼을 붉혀 줘
빨간 립스틱을 발라 줘
얼굴에 진흙을 묻혀 줘""".splitlines()


class Asked(unittest.TestCase):
    def test_a_wish_about_something_else_does_not_ask_for_another_skin(self):
        for wish in KEEPS:
            with self.subTest(wish):
                self.assertEqual(by_itself(wish), (16, False))

    def test_light_make_up_sunburn_masks_and_other_people_are_asked_for(self):
        for wish in ASKS:
            with self.subTest(wish):
                self.assertEqual(by_itself(wish).most, 0)

    def test_what_lies_on_the_skin_stays_and_the_skin_comes_back(self):
        for wish in ON_THE_SKIN:
            with self.subTest(wish):
                self.assertEqual(by_itself(wish), (16, True))

    def test_where_nobody_can_read_the_wish_only_a_small_shift_counts_as_a_mistake(self):
        for wish in ("сделай её улыбку шире", "que sonría con los dientes", "اجعلها تبتسم"):
            with self.subTest(wish):
                self.assertEqual(by_itself(wish), (8, True))


if __name__ == "__main__":
    unittest.main()
