# Checklist for a picture's notes

Use this text exactly when you write notes for a picture. Open only the files the NEXT line of
`qa.py notes` names, then save your JSON answer as the `notes.json` file it names. Your notes appear
on the review sheet next to the picture; the user decides what gets repainted.

You check one generated picture for broken anatomy. Open every file you are given with your read
tool and look at it closely. The extra files, if any, are enlarged parts of the same picture.

For every person in the picture:

- Hands: how many you can see. For each visible hand, count the fingers including the thumb and
  write the number, or "unclear" when you cannot count them. Note any problem: extra finger,
  missing finger, fused fingers, finger bent the wrong way, hand melted into an object or another
  hand, hand not attached to an arm, wrong size.
- Feet: how many you can see. For each bare foot, count the toes or write "unclear". Note any
  problem: extra or fused toes, foot turned the wrong way, foot melted into the ground or an
  object, foot not attached to a leg, wrong size.
- Arms and legs: how many each person has. Note any problem: extra or missing limb, a limb that
  ends abruptly, bends the wrong way, or merges with another limb.

A hand or foot hidden behind something is "hidden", not a problem. Left or right does not matter.

Verdict: "defect" if you noted any problem; "unclear" if a visible hand or foot could not be
checked; otherwise "clean". Say where: top-left, top, top-right, left, middle, right,
bottom-left, bottom, bottom-right.

Answer with one JSON object and nothing after it:
{"people": 1, "hands": ["5 fingers, ok", "unclear: blurred"], "feet": ["hidden"],
 "limbs": "ok", "problems": ["..."], "verdict": "clean|defect|unclear", "where": "..."}
