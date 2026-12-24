import unittest
from unittest import mock

from underlight.hub import private


class Leaving(unittest.TestCase):
    def cleaned(self, text):
        with mock.patch.object(private, "names", return_value={"Mariette Duval", "Duval-PC"}):
            return private.cleaned(text)

    def test_a_path_goes_whole_with_its_spaces_commas_and_apostrophes(self):
        home = "/".join(("", "home", "mariette", ""))
        for start in ("\\".join(("C:", "Users", "Mariette Duval", "")), "D:/", "\\\\nas\\family\\", home, "/mnt/big disk/", "~/", "%USERPROFILE%\\", "$HOME/", "$env:APPDATA\\", "//nas/family/", f"file://{home}"):
            for inside in ("Secret Client Work/notes.txt", "Anna, summer v1.5 try/me at home.png", "Anna's pictures/a b.png", "Secret Client Work"):
                self.assertEqual(self.cleaned(f"a tram, {start}{inside}, green light"), "a tram, , green light", start + inside)

    def test_names_go_before_the_paths_and_keys_of_every_kind_go(self):
        letters = "aB3dE" * 9
        self.assertEqual(self.cleaned("by mariette duval on DUVAL-PC"), "by  on ")
        for key in (f"pst-{letters}", f"sk-{letters}", f"hf_{letters}", f"github_pat_{letters}", f"r8_{letters}", f"AIza{letters}", letters, "0f" * 16, f"Bearer {letters}", "BEARER abc12345"):
            self.assertEqual(self.cleaned(f"see {key} here"), "see  here", key)

    def test_ordinary_words_stay(self):
        for words in ("a tram, 1/2 view, either/or, 16:9, (rain:1.2), it's 12:30:45", "skateboarding_in_the_park with keyframes", "Bearer of light", "r8_anime_style, sketch-like", "https://example.org/a/page"):
            self.assertEqual(self.cleaned(words), words)

    def test_signs_with_a_slash_are_no_path(self):
        for words in ("she hides her face (/ω\\) in the rain, night", "/o\\ a cat on a roof, morning", "output/<sheet>/<version>/a.png, then look"):
            self.assertEqual(self.cleaned(words), words)

    def test_a_path_goes_whole_also_where_it_begins_with_a_name(self):
        for path in ("//Duval-PC/Secret Client Work/notes.txt", "/Duval-PC/Secret Client Work/notes.txt", "Duval-PC/secret/notes.txt"):
            self.assertEqual(self.cleaned(f"a tram, {path}, green light"), "a tram, , green light", path)
