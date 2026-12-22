"""Bring the writing cards of the desk into the skill, which has to work without the desk: `python underlight/skills/copy_cards.py`."""
from pathlib import Path

HERE = Path(__file__).resolve().parent

for card in sorted((HERE.parent / "cards" / "writing").glob("*.md")):
    (HERE / "picture-prompt" / "models" / card.name).write_bytes(card.read_bytes())
    print(card.name)
