from __future__ import annotations

import secrets
from collections.abc import Iterable
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, settings, sheets, turned
from ..models import RUNS, arriving, bundle, called, elsewhere, files, fit, fit_told, half_there, missing, standing_in, suits, terms, told_download, told_part, told_size
from ..words import BY, unwritten
from . import beginning, bringing, foreign, holding, laying, shelf, takes, timing, wearing
from .foreign import here_first, reads, surely_reads, takes_it
from .shelf import for_another

_WORDS = ("prompt", "added", "written_by", "wrote")


@operation()
def list_cards(call: Call, card: Annotated[str, "One card's id, to read all about it, also how each of its models wants to be written to."] = "") -> Answer:
    """Start here for pictures with Underlight or ComfyUI, on the person's own computer: list what can be done, or read one card. Pick the card that fits; read it before you write for it."""
    if card:
        wanted = shelf.entries().get(card) or shelf.card(card)
        if isinstance(wanted, shelf.Entry):
            return Answer(shelf.told(call, wanted), Next(wanted.first["do"], wanted.first["with"], call.say(f"card.{card}.next")))
        return Answer(shelf.told(call, wanted), Next("make", {"card": card}, call.say("cards.next.make" if any(choice.writing for choice in wanted.choices) else "cards.next.make_without_words")))
    found = [{key: told[key] for key in ("id", "own", "envelope", "name", "line") if key in told} for told in (shelf.told(call, c) for c in shelf.lying())]
    return Answer({"cards": found}, Next("list_cards", {"card": found[0]["id"]}, call.say("cards.next.read")) if len(found) == 1 else None)


@operation(writes=True, draws=True, anew=("idea", "prompt"))
def make(
    call: Call,
    idea: Annotated[str, "What the person wants, short, in their language: they read it as the title. Leave out for a small change."] = "",
    prompt: Annotated[str, "The finished words for the model. You write them, the way the model's writing card says. With an idea alone you get that writing card back, and nothing is drawn."] = "",
    added: Annotated[str, "One line for the person, in their language: what you imagined into the picture, nothing about settings."] = "",
    card: Annotated[str, "Which card, from list_cards. Empty: that of the sheet, or text_to_picture."] = "",
    model: Annotated[str, "Which of its models, by what the person wants to see. Empty: that of the sheet, or what suits this computer."] = "",
    settings: Annotated[dict[str, Any], "Settings and dials by name, from list_cards, and what else it takes, such as a mark. Only what should differ."] = {},
    sheet: Annotated[str, "Go on with this sheet, or from an older version of it: k7dq/v3. With nothing else it is another try with a new seed. Empty: a new one, or the last one for a card that changes a picture."] = "",
    asked_for: Annotated[list[str], "Names of settings the person asked for. They hold those from now on: change one only when they ask."] = [],
    written_by: Annotated[str, "Your name."] = "",
) -> Answer:
    """Draw a picture with the person's own ComfyUI. Returns at once; the picture arrives with wait."""
    return draw(call, {"idea": idea, "prompt": prompt, "added": added, "card": card, "model": model, "settings": settings, "sheet": sheet, "asked_for": asked_for, "written_by": written_by})


def draw(call: Call, given: dict[str, Any], held: Iterable[str] | None = None) -> Answer:
    """What `make` does. A door that knows everything the person holds says so with `held`; anybody else may only turn what they asked for.
    With `as_drawn` what was turned since the version on top does not count and stays turned."""
    given = {"prompt": "", "added": "", "model": "", "settings": {}, "sheet": "", "asked_for": [], "written_by": "", **given}
    as_drawn = given.pop("as_drawn", False)
    going_on = given["sheet"] or not (given.get("idea") or given["prompt"])  # nothing to draw from but what lies there
    paper = sheets.read(call, given["sheet"]) if going_on else None
    older = given["sheet"].partition("/")[2]
    given |= {"sheet": f"{paper.id}/{older}" if older else paper.id if paper else "", "idea": given.get("idea", "")}
    chosen = shelf.card(given["card"] or shelf.meant_by(call, given["idea"] or given["prompt"]) or holding.card_of(paper, bool(given["idea"] or given["prompt"]), given["model"]))
    if (answer := chosen.draw(call, given, held)) is not None:
        return answer
    paper = paper or (sheets.read(call) if chosen.needs_sheet(call, given) else None)
    given = chosen.asked(call, paper, given)
    before = holding.before(paper, chosen, as_drawn=as_drawn)
    given |= {"card": chosen.id, "settings": {**_place_of(before, chosen, given["idea"]), **given["settings"]}}
    if call.door != "page":
        given = _heeding(before, given)
    if paper and paper.now and takes.needs_sheet(chosen.takes) and shelf.is_wall(paper.version()):
        raise Trouble("one_of_them_first", Repair("pick_one", {"sheet": paper.id, "number": 1}), sheet=paper.title)
    thing = takes.take(call, chosen.takes, paper, given["settings"])
    asked_choice = chosen_for(call, chosen, given, before, _meant(chosen, paper, thing) if paper and thing.kept else None)
    choice = _standing_in(call, chosen, asked_choice)
    given = given if choice is asked_choice else for_another(chosen, choice, given)
    _looks_at_all(call, chosen, choice, given, thing)
    same = before is not None and before.choice.id == choice.id
    written_alike = same or before is not None and bool(choice.writing) and before.choice.writing == choice.writing
    if not choice.writing and not given["idea"] and thing.kept:  # nobody has to say in words what the card does anyway
        said = before.version.idea if before else ""
        given["idea"] = said if said and thing.kept.items() <= before.drew.items() else takes.in_words(settings.to_person(call), chosen.takes, thing.kept) or said or settings.to_person(call).say(f"card.{chosen.id}.name")
    given = _words(given, before if written_alike else None) if "words" in chosen.takes.values() else given
    if thing.says and given["written_by"] in ("", BY) and not given.get("wrote") and before and given["prompt"] == before.version.prompt:
        given["prompt"] = ""
    set_to, hold, brought = _settings(call, chosen, choice, given, before, thing, held)
    words = chosen.plain(given["prompt"]) or _own_words(chosen, choice) or given["idea"]
    if not given["prompt"] and call.door != "page" and choice.writing:
        asked = {name: value for name, value in given.items() if value and name not in ("added", "written_by")}
        now = {"words_now": before.version.prompt} if before else {}
        now |= {"the_person_wrote": before.idea} if before and "idea" in before.turned else {}
        return Answer({"drawn": False, "writing": choice.advice, **now}, Next("make", {**asked, "model": choice.id, "prompt": "..."}, call.say("cards.next.write")))
    by_an_ai = bool(given["prompt"]) and (call.door == "chat" or given["written_by"] not in ("", BY))
    sentence = "" if (reads if by_an_ai or chosen.page else surely_reads)(choice, words) else words.removeprefix(choice.lead)
    if sentence and (call.door == "chat" or chosen.page):  # an AI writes better English itself, and what is drawn elsewhere brings no text encoder
        raise foreign.not_read(call, "words_need_ai", chosen, choice, given)
    if choice.model and (absent := choice.loads(missing(call, choice.model))):
        _runs(call, words, chosen, choice, given)
        raise not_here(call, choice, absent, *_with_less_to_load(call, chosen, choice, given))
    chosen.ready(call, choice)
    set_to |= wearing.fitted(call, choice, set_to, {**_once_more(call, given), "model": choice.id})
    if held is None and same:
        _ask_first(call, chosen, choice, given, before, set_to, wearing.NAMES)
    words = given["prompt"] or _own_words(chosen, choice) or chosen.plainly(choice, given["idea"], thing.says, set_to, paper)
    words = "\n".join(wearing.said(call, one, set_to, given["sheet"]) for one in (chosen.each(words) if given["prompt"] else chosen.spread(words, set_to)))
    if set_to.get("seed", 0) is None:
        set_to["seed"] = _seed(before, choice, words, {**thing.kept, **set_to})
    wanted = {
        "card": chosen.id, "choice": choice.id, "idea": given["idea"], "prompt": words, "written_by": given["written_by"] if given["prompt"] else "", "added": given["added"],
        "settings": {**thing.kept, **set_to}, "touched": hold, "source": thing.source, "wrote": given.get("wrote", "") if given["prompt"] else "", "begun_with": before.turned if before else None,
    }
    if (answer := chosen.lay_out(call, paper, choice, wanted)) is not None:
        return answer
    laid = laying.lay(call, chosen, choice, words, set_to, thing)
    paper = paper or sheets.new(call, given["idea"] or settings.to_person(call).say(f"card.{chosen.id}.name"))
    version = sheets.add(call, paper.id, **wanted)
    several = chosen.several(words, set_to, given["prompt"], paper)
    seconds = timing.expected(call, chosen, choice, *[{**thing.kept, **set_to}] * max(len(several), 1), size=thing.size)
    graph = foreign.in_english(laid.graph, "\n".join(chosen.each(sentence))) if sentence else laid.graph
    jobs.start(call, graph, paper.id, version.id, seconds, laid.of(paper.id, version), several, [laid.node("drafts")] * len(several) if several else ())
    told = {"sheet": paper.id, "version": version.id, **({"model": choice.id} if len(chosen.choices) > 1 else {}), **foreign.letters_told(call, chosen, choice, words), **({"expected_seconds": seconds} if seconds else {}), **bringing.told(call, chosen, brought), **({"past_the_end": {name: f"{set_to[name]}. {why}" for name, why in past.items()}} if (past := bringing.past_the_ends(call, chosen, choice, set_to)) else {}), **_in_vain(chosen, choice, given["settings"], set_to), **({"drawn_with": f"{choice.id}, because {asked_choice.id} is not on this computer"} if choice is not asked_choice else {}), **thing.tells, **({"with_what_was_turned": turned.line(before.turned)} if before and before.turned else {})}
    return Answer(told, Next("wait", {"id": paper.id}, call.say("cards.next.wait")))


def _own_words(card: shelf.Card, choice: shelf.Choice) -> str:
    """What the graph of a card says to its model when the card asks nobody for words."""
    recipe = card.recipe(choice) if choice.graph and "words" not in card.takes.values() else {}
    for place in recipe.get("bind", {}).get("prompt", ()):
        node, _, port = place.rpartition(".")
        return card.graph(choice, {})[node]["inputs"][port]
    return ""


def _once_more(call: Call, given: dict[str, Any]) -> dict[str, Any]:
    """The same call for a repair. Words that came from the sheet, which only they have a `wrote` for, are taken from there again. The page always says the idea."""
    from_the_sheet = (*_WORDS, *(() if call.door == "page" else ("idea",))) if "wrote" in given else ()
    return {name: value for name, value in given.items() if name not in from_the_sheet}


def _place_of(before: holding.Before | None, card: shelf.Card, idea: str) -> dict[str, Any]:
    """The mark or the lamps of the version on top go on until somebody gives others. So does the picture it was made of, until the person wants something else: that begins with what lies there now."""
    another = before is not None and any(choice.writing for choice in card.choices) and idea not in ("", before.version.idea)
    return {name: before.settings[name] for name, what in card.takes.items() if what != "words" and name in before.settings and not (what in ("picture", "traced", "example") and another)} if before and before.on_top else {}


def _heeding(before: holding.Before | None, given: dict[str, Any]) -> dict[str, Any]:
    """An AI that sends words of its own may not have seen that the person rewrote them since."""
    asked = [name for name in given["asked_for"] if name not in turned.WORDS]
    news = {name: its["to"] for name, its in before.turned.items() if name in turned.WORDS and its["held"]} if before else {}
    has_read = "idea" in news and given["idea"] == news["idea"] and "prompt" not in news
    if news and given["prompt"] and given["prompt"] != news.get("prompt") and not has_read and asked == given["asked_for"]:
        again = {name: value for name, value in given.items() if value} | {"idea": before.idea, "prompt": "...", "asked_for": [*asked, "prompt"]}
        raise Trouble("person_wrote", Repair("make", again), words=news.get("prompt") or news["idea"])
    return {**given, "asked_for": asked}


def _meant(card: shelf.Card, paper: sheets.Sheet, thing: takes.Taken) -> shelf.Choice | None:
    """The model that what is given speaks for, or the one that drew the picture it comes from."""
    return next((choice for choice in card.choices if choice.id == thing.choice), None) or card.like(paper.version(thing.source))


def chosen_for(call: Call, card: shelf.Card, given: dict[str, Any], before: holding.Before | None, changed: shelf.Choice | None = None) -> shelf.Choice:
    words = card.plain(given["prompt"]) or given["idea"]
    if given["model"]:
        return card.choice(given["model"])
    if before and before.model:
        return card.choice(before.model)
    if before and "model" in before.version.touched:
        return before.choice
    likely = before.choice if before and takes_it(before.choice, words) else changed or _suiting(call, card, words)
    return likely if given["prompt"] else _for_signs(call, card, likely, words)


def _for_signs(call: Call, card: shelf.Card, choice: shelf.Choice, words: str) -> shelf.Choice:
    """Where a sign is asked for and the model makes strokes of letters, one that writes them draws, if it is here already."""
    other = foreign.writes_them(call, card, words) if unwritten(choice.writing, words) else None
    return other if other and not missing(call, other.model) else choice


def _words(given: dict[str, Any], before: holding.Before | None) -> dict[str, Any]:
    """Without new words the ones on the sheet stay, and with them the name of who wrote them."""
    if before and not given["prompt"] and given["idea"] in ("", before.idea) and before.prompt:
        return {**given, "idea": before.idea, "prompt": before.prompt, "added": given["added"] or ("" if "idea" in before.turned else before.version.added), **before.written}
    if not given["idea"]:
        if before or given["prompt"]:
            return {**given, "idea": before.idea if before else given["prompt"]}
        raise Trouble("argument_missing", operation="make", argument="idea")
    return given


def _settings(
    call: Call, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any], before: holding.Before | None, thing: takes.Taken, held: Iterable[str] | None
) -> tuple[dict[str, Any], tuple[str, ...], list[bringing.Brought]]:
    """Every value the next version is drawn with, what of it the person holds, and what was wanted otherwise."""
    same_place = before is not None and (card.keeps_all and before.on_top or thing.kept.items() <= before.settings.items())
    kept = holding.carried(before, card, choice, same_place) if before else {}
    if before and not given["idea"].startswith(before.version.idea):
        kept.pop(beginning.NAME, None)  # another idea begins on blank paper
    own = {name: value for name, value in given["settings"].items() if name not in card.takes}
    own = own if card.own_dial("strength") else with_strength(own, kept)
    known = card.known(call, choice)
    said = card.spelled_out(own, choice)
    lying = {name: value for name, value in {**kept, **said}.items() if name not in said or before and value in (before.settings.get(name), before.drew.get(name))}
    here, _, swapped = bringing.usable(card, choice, lying, known)
    unread = {name: here[name] for name in swapped if bringing.is_number(here[name])}
    if lacking := [name for name in lying if name in swapped and name not in unread]:
        raise _with_the_tested_ones(call, card, choice, given, {name: (lying[name], here[name]) for name in lacking})
    try:
        drawn = [before.settings, before.drew] if before and before.choice.id == choice.id else []
        set_to = card.settings({**kept, **said, **unread}, choice, known, drawn)
        asked = holding.said(card, choice, given["asked_for"])
    except Trouble as trouble:
        raise with_another_model(call, card, given, trouble) if trouble.code == "dial_not_here" else trouble from None
    if held is None:
        _ask_first(call, card, choice, given, before, set_to, [*(set(set_to) - {*wearing.NAMES}), "model"])
        on_page = [*(name for name in said if name != beginning.NAME), *(["model"] if given["model"] else [])] if call.door == "page" else []
        staying = [name for name in (before.held if before else ()) if name in kept or name == "seed" or name == "model" and before.choice.id == choice.id]
        hold = holding.names(card, choice, [*staying, *asked, *on_page])
    else:
        hold = holding.names(card, choice, held)
    if before and ("seed" in hold or "seed" in before.turned) and set_to.get("seed", 0) is None:
        set_to["seed"] = before.settings.get("seed")
    same = before is not None and before.choice.id == choice.id
    goes_on = {name: value for name, value in kept.items() if same or name in hold}  # another model has values of its own for what nobody holds
    wanted = {**goes_on, **{name: value for name, value in said.items() if value is not None}}
    return set_to, tuple(name for name in hold if name in set_to or name == "model"), bringing.between(card, choice, wanted, set_to, unread)


def with_strength(own: dict[str, Any], kept: dict[str, Any]) -> dict[str, Any]:
    """The strength of the one style a picture wears, without naming the style. One that is only words has none."""
    if "strength" not in own:
        return own
    worn = [one if isinstance(one, dict) else {"id": one} for one in own.get("styles") or kept.get("styles") or []]
    files = [number for number, one in enumerate(worn) if "name" not in one or "strength" in one]
    if len(files) != 1:
        raise Trouble("strength_of_which", count=len(files))
    worn[files[0]] = {**worn[files[0]], "strength": own["strength"]}
    return {**{name: value for name, value in own.items() if name != "strength"}, "styles": worn}


def _ask_first(call: Call, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any], before: holding.Before | None, set_to: dict[str, Any], among: Iterable[str]) -> None:
    """Nobody turns back what the person set: they are asked, and the same call with the name in `asked_for` goes through."""
    if not before or call.door == "page":
        return
    free = holding.said(card, choice, given["asked_for"])
    sent = holding.names(card, choice, given["settings"])
    taken = [name for name in before.held if name in among and name in sent and name not in free and differs(before.settings.get(name), set_to.get(name))]
    if "model" in before.held and "model" in among and "model" not in free and given["model"] not in ("", before.choice.id):
        taken.append("model")
    if taken:
        names = sheets.plainly_named(taken)
        again = {name: value for name, value in _once_more(call, given).items() if value} | {"asked_for": [*dict.fromkeys([*given["asked_for"], *names])]}
        raise Trouble("person_holds", Repair("make", again), Repair("give_back", {"settings": names, "sheet": given["sheet"]}), held=holding.told(call, card, {**before.settings, "model": before.choice.id}, taken), names=", ".join(names))


def differs(one: Any, other: Any) -> bool:
    if isinstance(one, list) and isinstance(other, list):
        return [(style.get("name"), style.get("strength")) for style in one] != [(style.get("name"), style.get("strength")) for style in other]
    return one is not None and one != other


def with_another_model(call: Call, card: shelf.Card, given: dict[str, Any], trouble: Trouble) -> Trouble:
    """A setting that only another model has. Words written for this one do not suit that one."""
    facts = trouble.facts
    other = card.choice(facts["other"])
    plain = {name: value for name, value in for_another(card, other, given).items() if value and name not in ("prompt", "added", "written_by")}
    repairs = [Repair("make", plain)] if not other.model or not missing(call, other.model) else []
    return Trouble("dial_not_here", *repairs, model=call.say(f"card.{card.id}.model.{facts['model']}"), setting=holding.name_of(call, card, facts["setting"]), other=call.say(f"card.{card.id}.model.{other.id}"))


def _with_the_tested_ones(call: Call, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any], lacking: dict[str, tuple[Any, Any]]) -> Trouble:
    """The sheet comes from a ComfyUI with more to choose from, or a node pack went since. `lacking` has what stands there and what is tested, by name."""
    from_the_sheet = _WORDS if call.door == "page" else ()  # the page's own door takes them from there
    again = {name: value for name, value in _once_more(call, given).items() if value and name not in from_the_sheet} | {"settings": {**given["settings"], **{name: tested for name, (_, tested) in lacking.items()}}}
    standing, between = {name: bringing.short(was) for name, (was, _) in lacking.items()}, call.say("words.between")
    tested = between.join(str(tested) for _, tested in lacking.values())
    if len(lacking) > 1:
        return Trouble("choices_not_here", Repair("make", again), given=holding.told(call, card, standing, standing), tested=tested)
    (name, was), = standing.items()
    return Trouble("choice_not_here", Repair("make", again), setting=holding.name_of(call, card, name), given=was, tested=tested)


def _looks_at_all(call: Call, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any], thing: takes.Taken) -> None:
    """A picture somebody gave on purpose, for which this model's graph has no place, would be left out without a word."""
    for name in thing.values.keys() & takes.given_on_purpose(card.takes):
        if name in card.recipe(choice)["bind"]:
            continue
        if other := next((one for one in card.choices if name in card.recipe(one)["bind"]), None):
            again = {key: value for key, value in for_another(card, other, given).items() if value and key not in ("prompt", "added", "written_by")}
            raise Trouble("no_place_for_picture", Repair("make", again), model=called(choice.model), other=called(other.model))


def _seed(before: holding.Before | None, choice: shelf.Choice, words: str, set_to: dict[str, Any]) -> int:
    """The seed stays while something else changes, so that only that changes in the picture. Nothing new to draw means another try."""
    was = before.drew.get("seed") if before else None
    if before and isinstance(was, int):
        other = words != before.version.prompt or choice.id != before.choice.id
        if other or any(differs(before.drew.get(name), value) for name, value in set_to.items() if name != "seed") or any(value and not set_to.get(name) for name, value in before.drew.items() if name != "seed"):
            return was
    return secrets.randbelow(2**48)


def _in_vain(card: shelf.Card, choice: shelf.Choice, asked: dict[str, Any], set_to: dict[str, Any]) -> dict[str, Any]:
    """What was asked for and does nothing with these values."""
    idle = {control.id: "needs {} above {:g}".format(*control.above) for control in card.own_controls(choice) if asked.get(control.id) and not control.acts(set_to)}
    return {"without_effect": idle} if idle else {}


def _standing_in(call: Call, card: shelf.Card, choice: shelf.Choice) -> shelf.Choice:
    other = standing_in(call, choice.model) if choice.model else ""
    return next((one for one in card.choices if other and one.model == other), choice)


def _with_less_to_load(call: Call, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any]) -> tuple[Repair, ...]:
    """The same wish with the model that does the same work, when that one or more of it is on this computer."""
    other = next((one for one in card.choices if one.model and one.model == bundle(choice.model).get("instead") and len(missing(call, one.model)) < len(missing(call, choice.model))), None)
    return (Repair("make", {name: value for name, value in for_another(card, other, _once_more(call, given)).items() if value}),) if other else ()


def not_here(call: Call, choice: shelf.Choice, absent: list[dict[str, Any]], *instead: Repair) -> Trouble:
    ready, facts = Repair("get_ready", {"model": choice.model}), {"model": called(choice.model), "files": ", ".join(file["name"] for file in absent)}
    if half := half_there(call, choice.model):
        return Trouble("model_half_here", ready, *instead, **facts, size=told_download(call, sum(file["bytes"] for file in absent)), **told_part(*half))
    whole, lying = files(choice.model), elsewhere(call, absent)
    lacks, load = sum(file["bytes"] for file in absent), sum(file["bytes"] for file in absent if file.get("id") not in lying)
    if not load:
        return Trouble("model_elsewhere", ready, *instead, **facts)
    if lacks * 2 > sum(file["bytes"] for file in whole):
        return Trouble("model_missing", ready, *instead, **facts, size=told_download(call, load), terms=terms(choice.model))
    how = {"text": f"models.ask.{'download' if load == lacks else 'some_here'}", "download": told_download(call, load), "here": told_size(lacks - load)}
    return Trouble("model_incomplete", ready, *instead, **facts, count=len(absent), whole=len(whole), how=how)


def _suiting(call: Call, card: shelf.Card, words: str) -> shelf.Choice:
    """The model that suits this computer, or one that is here and reads these words when that one does not. One that works without words is only for who asks for it."""
    best = suits(call, [choice for choice in card.choices if choice.writing] or card.choices)
    if takes_it(best, words):
        return best
    return next((c for c in card.choices if bool(c.writing) == bool(best.writing) and takes_it(c, words) and bool(c.model) == bool(best.model) and not (c.model and missing(call, c.model))), best)


def _runs(call: Call, words: str, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any]) -> None:
    """Nobody is offered a model that this computer cannot run. One that the person wants all the same is waited for."""
    if fit(call, choice.model) in RUNS or arriving(choice.model):
        return
    other = here_first(call, [c for c in card.choices if c.model and reads(c, words) and fit(call, c.model) in RUNS])
    again = (Repair("make", {name: value for name, value in for_another(card, other, given).items() if name not in ("prompt", "added", "written_by")}),) if other else ()  # words written for one model do not suit another
    raise Trouble("model_too_large", *again, model=called(choice.model), why=fit_told(call, choice.model))
