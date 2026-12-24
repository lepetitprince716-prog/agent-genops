# Training

Teaches a model a style, or a character of your own, from pictures you may use. Six steps, one operation each, and each can be left and picked up again:

| Step | Operation | What it does |
|---|---|---|
| Choose | `train_pictures` | copies pictures out of a folder; yours are never changed |
| Look over | `train_check` | shows copies, small and odd ones, with the reason; you decide |
| Describe | `train_words` | your AI looks at a handful at a time and writes; or the describer on this computer |
| Train | `train_run` | starts, pauses, goes on |
| Compare | `train_compare` | the same words and seeds, without the style and with each version |
| Keep | `train_keep` | one clean file in the styles folder, ready for the first card |

`train_status` says where a training stands and what comes next.

`train_again` begins one more attempt with the same pictures and words. A training that has run is never changed.

## The page

`/underlight/training/`, in `desk/page/training/`: one sheet for each step, all on one table, one of them lit. The page asks `open_training` every second and a half and draws only what changed; a click never falls between two drawings, because the lines that grow are changed in place. Each step is one file with `edge` (what its sheet says while it lies beside) and `draw`. `mount.js` is all the desk knows of it.

Descriptions are the text the model learns with, so they stand in English in every language and can be changed there; what they mean may stand below. Somebody who writes a correction in another language gets it kept as a wish, and their AI turns it into words for the model, also an AI that may not see the pictures. Until then the old line counts, and the page says so. Who writes can be changed at any time.

The step Train has one main button. Its line says who trains and for how long (`before.who`); `who.js` opens the others from `train_ways` as strips of paper, `recipe.js` the seven rulers and, below them, every setting with its reason. No script knows a trainer: names, sizes, minutes and reasons all come in the answers. Before the first step `open_training` also tells how a try stands (`tried`); when it says `ended`, the page asks `train_try` once more, which collects what was found. What is missing is fetched with one press that names the size, and the training begins after it.

`guides/watching.md` tells an AI how to judge versions. It comes with `train_status` and `train_compare`.

A question an AI has for the person is shown here as well as on the desk, and can be answered in either place.

`on_the_page.py` holds what only the page needs.

## Who trains, and how

Nobody has to choose: `train_run` takes the first way.

- `train_ways` tells who can do this training on this computer, best first, with minutes where somebody measured them, and who cannot and why. What a trainer has no name for stands in `goes_without`, also in the answers of `train_recipe` and `train_run`. `look` names a folder with a trainer the person has already.
- `train_try` lets it learn for 25 steps in `run/try/` and keeps nothing: seconds, memory, what was given up for it, and whether the file has as many pairs of layers as it should and none of them empty. The training begins with what the try found out.
- `train_recipe` shows every setting with its reason beside the value of the recipe, in our words, and changes them, or takes another trainer. It is open until something was learnt.
- `train_connect` connects a trainer that is not known here with one `about.json`, data only. Called with nothing it answers with `trainers/example.json`, the names of the bases and their files, and what each part means, taken from `about.py`. The person is asked and sees which program runs, from which folder and with which Python; another Python outside that folder is refused. It is kept in `training/connections/`.

## Where things are

One training is one folder, `user/underlight/training/<id>`, and `job.json` in it holds everything there is to know. `keeper.py` runs apart from ComfyUI, so a training goes on when ComfyUI is closed. It ends the trainer when you draw, start a game or pause, and goes on from the saved step. If the keeper is killed, the trainer ends with it.

One start of a trainer may be several programs, one after the other: some prepare the pictures first. When the memory of the card is full before the first version is kept, the keeper takes the next step of the recipe's `ladder` that this copy knows, begins again, and `run.eased` holds what was given up. Windows does not let a card run full, it puts the rest into main memory and everything becomes ten times slower; more than 1.5 GB there, beside the blocks that were put there on purpose, counts as full. A card that somebody else already held is not eased, it is told who. What else goes wrong comes back in kinds (`hearing.py`), each with a way out and the last lines of the log. When nothing was learnt and it fails twice at the same step (`run.failed_at`), the first way out is another trainer. A trainer that cannot save when it is asked goes on from its last kept state, whoever got the card, and the answer says how many steps are done again (`run.lost`).

Trainers live in Python folders of their own (`get_trainer`, `remove_trainer`). Versions, sizes and hashes stand under `fetch` in the `about.json` of each, what all of them share in `trainers/pins.json`, the Python packages in a `wheels.json` beside the list that `fetch.packages` names. A trainer the person has already is used where it lies: it runs with its own Python, and nothing is installed into it or written into its folder. Before its first start the person is asked about exactly this folder, Python and program (`allowing.py`, the gate stands in `running.launch`); taking it on the page is that yes. In a folder the person chose, ours live in `underlight-trainers`, so nothing beside it is ever touched.

`get_trainer` loads every file itself through `hub/nearest.py` and then lets `uv` put the packages together without the network, with `--require-hashes`. The files come from github.com, files.pythonhosted.org, download.pytorch.org, modelscope.cn and huggingface.co, or from the places `hub/nearest.json` names for them. Nothing else goes online, and nothing before the person said yes. What another trainer with the same Python brought already is linked and not fetched again. `beside` holds packages of plain Python that nobody made a wheel of: they are laid down as they are, and Python is led to them.

After a change to a list of packages run `python underlight/training/trainers/renew.py [folder of the trainer]`. It looks up size and hash of each and writes `wheels.json` anew; without a folder it takes `trainers/python-3.12.txt`. The list of a trainer is what lay in the Python it really trained with, not what its authors allow.

`train_ways(look="everywhere")` looks for trainers somebody has (`trainers/finding.py`): at the top of each disk and one level below, in folders that sound like training, where Stability Matrix and Pinokio keep things, and behind the Python programs of that moment. A start file (`.bat`, `.cmd`, `.ps1`, `.sh`) in or beside the folder tells where a Python lies that is somewhere else. It takes five seconds at most, opens no other folder, and what it finds is remembered.

## Out and back

`train_take_out` writes a training into a folder for a computer with Linux and nothing but a terminal: pictures, descriptions, the settings of one trainer, `README.txt` and `start.sh`. Paths in the settings are seen from the folder; `start.sh` puts the full ones into `result/` and starts the trainer from there. It says what is missing, asks once, and the training goes on when the terminal is closed. What a trainer needs on an empty computer stands as `installs` in its `about.json`; without it, `start.sh` asks for a copy that is there already (`TRAINER=/folder`). `training.json` says which training it is and is copied into `result/`, so that folder alone finds its way home. After an early end only a trainer that finds its last state by itself goes on; for the others `start.sh` says so and begins anew only with `again`, which puts what was there aside as `result-1`.

`train_bring_back` takes finished files of any trainer. `layers.py` reads the base from the names and widths of the layers, `layers.json` holds what each base looks like. Names that ComfyUI passes over in silence are put right, the numbers stay byte for byte, and what the trainer noted in the file is left behind. Who trained it is told only when `training.json` or the file says so, because several trainers give the layers the same names. Six digits at the end of a name are looks at all pictures, more are steps. Only `.safetensors`: opening the older kinds can run a program.

Descriptions beside pictures (`.txt`, `.caption`, `metadata.jsonl`) come in as the person's own, and `10_name` folders with their repeats (`beside.py`). `train_recipe` takes the path of an old settings file as `like`, the page hands over its text (`train_like`); `trainers/old_settings.py` reads the rules of `about.json` backwards, and `also` there names what such files call our words, the name that wins first. What a trainer reads otherwise than it writes today is put right by `as_today(told)` in its `connect.py`. An epoch counts every picture as often as the list or the folder of that time said. What the file is silent about was off, unless it stood in a second file that is gone. The answer says under `like` what was changed, overruled, missing or left to the recipe, and how many steps it was then.

`train_recipe` takes `steps` and `save_every` too, for whoever counts in steps. They are kept as looks with a fraction, so that 1,500 steps stay 1,500. `turned` holds what the person set on the page, which is yellow there; what follows from it is not.

## A new recipe

Add a file to `recipes/`. It names the base, how descriptions are written, and `values` in our words (`words_of_training.json`). `cards` holds what a size of card changes, `ladder` what is given up one after the other when the memory of the card does not do, `own` what one trainer needs besides. Files, terms and what the comparison draws with stand once per base in `bases.json`. `state` stays `trial` until a person has looked at a comparison and said yes; `source` says where the numbers come from.

## A new trainer

Add a folder to `trainers/` with an `about.json`: what the trainer is called and where, how its folder is recognised, which bases it can do with which program, where the words stand that it takes, which files it is handed, what ours are called there, and what its output looks like. `about.py` says what each part means and refuses what it does not know. What data cannot say goes into `connect.py` beside it: any of `counts(total, save_every, look)`, `prepare(plan, files)`, `leaves_out(plan)`, `runs(plan, runs)`, `seen(plan, place, part)`, `ask_to_stop(plan, place, part)`, `put_there(plan)`, `as_today(told)`. The rest of this folder knows no trainer by name, and a test looks.

- **The copy is asked, not the calendar.** `knowing.py` reads out of the source text which words a copy takes, without running it. What it does not know is left out and told; what stands in `needs` and is missing refuses the copy.
- `handing.py` turns our values into its files and commands, `hearing.py` its log and files into `Seen`. `seen` counts in steps of the whole training, also for a trainer that begins at zero after a pause.
- `houses` are the roofs under which people have it. The one with the most `marks` counts, so a package around a trainer names what the bare trainer lacks; whoever names the folder of the programs gets the house around it. `called` is how its folder is named where that is not the name of the house.
- `cannot` on a base says that the trainer knows it, only not with the files people have (`form`), or that ComfyUI passes over what comes out (`names`).
- `tried` holds only what ran on a real card, with its name, version and house. Another version, or the same under another roof, counts as not tried.
- `captured/` holds what a real run wrote, with every path made neutral.
- `program` of a base is the file by which its copy is known to have that base. A trainer with one program for all bases names the file that describes the base.
- `apart` stands in for all of the above where a trainer is known and not started from here, with its reason: drawing comes first, and one that trains inside ComfyUI holds its queue until it is done.

## Good to know

- An exit code of 0 does not mean that the trainer finished. `seen` reads what it wrote.
- After a pause sd-scripts counts from zero, with or without `skip_until_initial_step`, and the step in its state is the one of that start alone. It is handed the whole length, so that the pace of learning goes on where it was, and the keeper ends it when the steps are done.
- A stop sent before the first step is thrown away by the trainer. The keeper waits, then ends it.
- Fizgig counts in looks at all pictures, not in steps. Its looks are spread evenly over ours. It saves only at the end of a look, so it is asked to stop when that end is less than 25 seconds away; otherwise it is ended at once and goes on from the last version. It asks Hugging Face for the word lists of Anima, SDXL and MOSS-Image. ComfyUI has those of Anima and the others are fetched with the model, so they are laid into the training's folder and nothing goes online.
- Pictures on the way come from the trainer itself, for recipes with `shows` and cards with a size for them. Where nobody has tried whether they fit into the card, there is none, and the page waits for the comparison.
- Krea 2 learns on its raw base and is drawn with the quick one: the makers of musubi-tuner advise it so. We have not looked at a finished style on the quick one yet. Both files are needed, 35 GB to train and 19 GB to draw.
- musubi-tuner prepares pictures and words with two programs of their own before it trains; after a pause they are not run again. It asks Hugging Face for a word list that ComfyUI has too, so the list is laid into the training's folder and nothing goes online.
- AnimaLoraStudio takes the text encoder as a folder with its word list, and ComfyUI's file is the model alone. Its own window fetches that folder into its `models`: fetch the model there once. It was run through with small stand-ins for the models on a processor, and never on a card.
- diffusion-pipe needs Linux. It is started without the launcher of DeepSpeed, as one process, so that ending it ends everything. It writes what it prepares into the folder of the pictures, which is our copy. It was read and never run.
- The time before a training is this computer's own once it has trained the same recipe on the same card. Before that it is told only if somebody measured that card. `measured.json` beside the trainings holds what this computer measured.
- The trainers that are fetched are pinned for Windows. A real card was only tried there; the keeper is tested on Linux too.

## Rehearsing

`UNDERLIGHT_PRACTICE=1` walks the whole way with a stand-in for trainer and model, without a graphics card. `UNDERLIGHT_PRACTICE_PACE` is its seconds per step, `UNDERLIGHT_PRACTICE_HOLD=20` lets the first start learn no further than step 20 until somebody stops it, `UNDERLIGHT_PRACTICE_FULL=2` lets the first two starts end with a full card, `UNDERLIGHT_PRACTICE_GUEST=<name>` puts somebody else on it, `UNDERLIGHT_PRACTICE_OLD=1` makes a trainer that takes no orders, `UNDERLIGHT_PRACTICE_SILENT=1` one that ends without a word. The stand-in plays every trainer, also one the person named: nobody's own program is started in a rehearsal. The page and every answer say that it is a rehearsal, and nothing goes into the styles folder. The describer on this computer has a stand-in too, whose words say that nobody looked. `practice/painting.py <folder> 60 --odd` draws a set of pictures nobody else owns, with copies and odd ones among them.

For a real training on the card, with ComfyUI running:

    python underlight/training/practice/painting.py <folder> 60
    python underlight/training/practice/walk.py http://127.0.0.1:8188 <folder>

It fetches what is missing, describes the pictures truthfully, trains, draws the comparison, prints the time of every step, and says what to look at.

Tests: `python underlight/check.py training`.

This part alone teaches a model a style or a character from your own pictures.
Along come the page and the chat with New picture, and what it leans on: `circle`, `poster`.
`python cli.py take training --into <ComfyUI>`
