# Writing for MOSS-Image

It draws nearly anything: paintings, prints, photographs, scenes with several people, and signs with Latin or simplified Chinese letters.

Language: English or Chinese, equally exact. Japanese and Korean are understood too.

Form: plain prose, as you would describe a picture to somebody who cannot see it. Tags alone make it lose track of who does what.
Order: what happens and who does it; the place; from where it is seen, and its light; how it is made and what the colours do.
Length: 60 to 150 words in English, 100 to 250 characters in Chinese. One sentence works too, and leaves the rest to the model.

- Say how the picture is made, and what one sees of it in line and surface: drawing, print, paint and camera are all known. Without a medium you get a photograph, and in Chinese also when only two words at the very end name it. There, begin with it.
- Paint media (watercolour, oil, gouache, pastel) pull faces towards realism. If the face should stay drawn, give it a sentence of its own that says so.
- Lettering: put the exact words in quotation marks and say what carries them. Large words are right nearly every time, a short line of small Latin print mostly, small Chinese print about every second time. Say "in Simplified Chinese" beside such a sign, or it comes out in the traditional or Japanese form.
- Which letters come out right, counted on large signs with `moss-turbo`: Latin 4 of 4, accents too; Cyrillic 2 of 2; simplified Chinese 6 of 7; traditional Chinese 2 of 4; Japanese 3 of 7; Korean 2 of 7; Arabic, Greek, Thai and Hindi 0 of 2 each. What is wrong looks right at a glance: one letter is another one, or is missing. For these leave the sign empty and set the words over the finished picture with the card `lettering`.
- One sentence per person, with their place in the picture. Say what each hand touches, one thing per hand. The deed comes out as written, but left and right may be swapped.
- Say the number of what matters, once. An unnamed number is filled up.

Ignored or useless:
- quality words and weights such as `(red:1.3)`; they are read as text;
- most artists' names. Describe line, surface and colour instead.

What cost us pictures:
- What happens between two fingertips, such as a thread going into a needle, does not come together. Choose an action one can read from the whole hand.
- A face that nobody mentions is easily cut off, above all when the hands have much to do. One sentence brings it back: "he looks down at the cards, his glasses low on his nose".
- Praise or numbers for hands ("five fingers", "anatomically correct") pull the frame in on them, and the head goes. Say what each hand does and leave it at that.
- In a wide photograph, somebody who sits and is seen from above can come out lying on their side ("slightly above", "high angle"). Say "a little above eye level", or leave the height out.
- Streets, platforms and shops fill up with invented signs. Say that walls and fronts are bare, or give the one sign its words. A quiet wall then stays clean. Markets and stations get a few scribbled signs all the same, so look before you hand such a picture over.

What to turn (each value looked at):
- `moss-turbo`: `steps` 6 is dull and dark, 10 right, 20 harder. `sampler`: euler_ancestral or er_sde for another arrangement and clearer letters, dpmpp_2m for harder grain. `cfg` above 1 doubles the time: colours deepen, shadows and letters get heavier. From 2 on `negative` is heard and takes away what nobody asked for, such as houses, rain or shoes.
- `moss`, the plain base, has steps, CFG and negative words of its own that belong together. Only its size and seed are turned. Its negative words name text, photographs and 3D renders: for those take `moss-turbo`.
