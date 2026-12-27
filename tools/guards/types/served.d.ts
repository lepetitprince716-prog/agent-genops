// Written by tools/guards/served.py from the dataclasses and operations of the desk. Do not edit.
declare namespace Served {
  interface Piece {
    file: string
    kind: "picture" | "clip" | "model" | "sound" | "other"
    facts: Record<string, any>
  }
  interface Version {
    id: string
    card: string
    choice: string
    idea: string
    prompt: string
    written_by: string
    wrote: string
    added: string
    settings: Record<string, any>
    touched: (string)[]
    source: string
    state: "waiting" | "drawing" | "done" | "failed" | "stopped" | "yours"
    picture: string
    width: number
    height: number
    seconds: number
    trouble: Record<string, any> | null
    made_at: string
    pieces: (Piece)[]
    given_back: Record<string, any>
    turned: Record<string, Record<string, any>>
    rating: Record<string, any>
    by: Record<string, string>
    before: string
    batch: Record<string, any>
  }
  interface Sheet {
    id: string
    title: string
    now: string
    versions: (Version)[]
    note: string
    made_at: string
    changed_at: string
    outside: (string)[] | null
    turns: number
    highest: number
  }
  interface Operations {
    about_thing: { id: string }
    about_words: { sheet: string, version: string }
    add_pack: { pack: string, anyway?: boolean }
    add_to_comfyui: { folder: string, start_file_too?: boolean, shortcut_in?: string, speaks?: string }
    answer_request: { id: string, yes?: boolean, choice?: number, words?: string }
    ask_ai: { kind: "imagine" | "tune" | "mend", idea?: string, sheet?: string, number?: number, card?: string, model?: string, settings?: Record<string, any>, beside?: string }
    ask_for_light: { wish: string }
    bring_cube: { name: string, text: string }
    bring_drawing: { file: string, title?: string, whole?: boolean }
    bring_from_blender: { sheet?: string }
    bring_picture: { file: string, title?: string, sheet?: string }
    bring_solid_from_blender: { sheet?: string }
    change_card: { card?: string, outside?: (string)[], inside?: (string)[], always?: Record<string, any>, models?: Record<string, any>, styles?: (Record<string, any>)[], then?: Record<string, any>, drop_step?: number, called?: Record<string, any>, envelope?: string, writing?: string }
    change_set: { id: string, name?: string, before?: string }
    change_words: { training: string, number: number, text: string }
    check_computer: { report?: boolean }
    choose: { language?: string, depth?: "" | "first" | "more" | "all", begun?: boolean, skin?: "" | "handmade" | "glass", theme?: "" | "underlight" | "darkroom" | "cyanotype" | "graphite" | "vermilion" | "own", when?: "" | "night" | "day" | "system", colours?: Record<string, any>, theme_name?: string, wallpaper?: string, dim?: number, blur?: number }
    close_comfyui: {}
    colour_areas: { colours?: Record<string, any>, close?: (((number)[])[])[], idea?: string, sheet?: string, version?: string }
    colours_like: { sheet: string, version: string, other: Record<string, any> }
    connect_ai: { program: string }
    disconnect_ai: { program: string }
    draw: { idea?: string, card?: string, model?: string, settings?: Record<string, any>, sheet?: string, exactly?: boolean, gone?: boolean, anything?: boolean, once_more?: boolean, number?: number, views?: (string)[], like?: string }
    draw_again: { sheet?: string, version?: string }
    draw_at_once: { on: boolean }
    draw_from_here: { sheet: string, version: string, camera: Record<string, any>, lamp?: Record<string, any>, size?: (number)[], pose?: string }
    draw_when_ready: { do: "draw" | "take_answer", given: Record<string, any> }
    explain: { word: "cfg" | "sampler" | "lora" }
    find_layers: { things?: (Record<string, any>)[], sheet?: string, version?: string, wait?: boolean }
    find_parts: { sheet?: string, version?: string }
    find_things: { what: "style" | "base" | "picture", words?: string, model?: string, after?: number }
    for_anyone: { document: Record<string, any> }
    forget_addon: { addon: string }
    forget_person: { name: string }
    forget_set: { id: string }
    forget_waiting: {}
    get_fonts: { script: "hans" | "hant" | "ja" | "ko" }
    get_instead: { model: string }
    get_ready: { model?: string }
    get_trainer: { name: string, folder?: string }
    give_back: { settings?: (string)[], sheet?: string }
    give_card: { card?: string, by?: string, terms?: string, model?: string }
    keep_frame: { at?: string, sheet?: string, version?: string, frame?: number }
    keep_person: { name: string, picture?: string, signs?: string, was?: string }
    keep_set: { name?: string, model?: string, settings?: Record<string, any>, sheet?: string, before?: string }
    keep_stage: { stage: Record<string, any>, sheet?: string, title?: string, since?: string }
    keep_steps: { name: string, promise?: string, sheet?: string, version?: string, envelope?: string }
    knobs_of: { sheet?: string, card?: string, model?: string, settings?: Record<string, any> }
    lamps_in_answer: { answer: string }
    lay_again: { document: Record<string, any> }
    lay_paper: { paper?: Record<string, any>, sheet?: string, version?: string }
    lay_sheet: { sheet?: string, version?: string, model?: string, settings?: Record<string, any>, words?: string, empty_for?: string, standing?: Record<string, any> }
    let_ai_read_pictures: { yes: boolean }
    like: { sheet: string, version: string, number?: number, on?: boolean }
    list_addons: {}
    list_ai: {}
    list_cards: { card?: string }
    list_cast: {}
    list_comfyui: { folder?: string }
    list_drawn: { before?: string, count?: number, liked?: boolean }
    list_hearts: {}
    list_loved: {}
    list_models: {}
    list_own_cards: {}
    list_packs: { find?: string }
    list_put_away: {}
    list_requests: {}
    list_sets: {}
    list_sheets: {}
    list_tasks: {}
    list_trainings: {}
    look: { sheet?: string, version?: string, beside?: string, part?: string, number?: number }
    look_at_card: { card: string }
    love: { kind: "base" | "style", name: string, on?: boolean }
    make: { idea?: string, prompt?: string, added?: string, card?: string, model?: string, settings?: Record<string, any>, sheet?: string, asked_for?: (string)[], written_by?: string, views?: (string)[], number?: number }
    make_card: { name: string, workflow?: string, promise?: string, outside?: (string)[], envelope?: string, models?: Record<string, any>, writing?: string }
    mark_drawn: { drawing: string, sheet?: string, version?: string }
    mark_place: { change: ((number)[])[], keep?: ((number)[])[], sheet?: string, version?: string }
    may_sell: { sheet?: string }
    midjourney_copied: { sheet: string, version: string }
    midjourney_reads: { prompt: string, model?: string, settings?: Record<string, any>, held?: (string)[] }
    midjourney_take_in: { sheet: string, version: string, file: string }
    name_light: { lamps: (Record<string, any>)[] }
    name_thing: { id: string, name?: string, strength?: number }
    near_ai: { beside?: string, sheet?: string }
    novelai_ask_again: {}
    novelai_draw: { sheet: string, version: string, told: number, about?: string }
    novelai_forget_key: {}
    novelai_keep_key: { typed: string }
    novelai_says: { sheet?: string, model?: string, settings?: Record<string, any> }
    open_ai: { ask: string }
    open_colours: { sheet: string, version: string, close?: ((number)[])[] }
    open_desk: { sheet?: string, beside?: boolean }
    open_drawer: { what: "style" | "base" | "picture", sheet?: string, model?: string, card?: string, worn?: (string)[], shelf?: string, words?: string, after?: number, narrow?: boolean, among?: (string)[], model_file?: string, style_file?: string }
    open_in_blender: { sheet?: string }
    open_page: { sheet?: string, language?: string }
    open_solid_in_blender: { sheet?: string, version?: string, pose?: string }
    open_stage: { sheet?: string, version?: string, begins?: string }
    open_strokes: { sheet: string, version: string }
    open_training: { training?: string, known?: string, blank?: boolean }
    open_turntable: { sheet: string, version?: string }
    open_workflow: { document?: Record<string, any>, job?: Record<string, any>, title?: string, workflow?: string }
    page_in_front: {}
    page_shows: { page: string, sheet?: string, says?: string, buttons?: (Record<string, any>)[] }
    pick_one: { number: number, sheet?: string, version?: string, prompt?: string, denoise?: number, written_by?: string }
    propose_setup: { likes?: (string)[] }
    put_away_cards: {}
    put_card_away: { card: string }
    put_on_top: { sheet: string, version: string }
    rate_wall: { rating?: Record<string, any>, take_back?: Record<string, any>, sheet?: string, version?: string }
    read_answer: { answer: string, card?: string, kind?: "imagine" | "tune", sheet?: string }
    read_card: { card?: string }
    read_sheet: { sheet?: string }
    read_workflow: { file?: string, workflow?: string, open_now?: boolean }
    remove_trainer: { name: string }
    remove_underlight: {}
    repair: { id: string, undo?: boolean }
    restart_comfyui: {}
    save_as: { sheet?: string, version?: string, place?: string, folder?: string, number?: number, cut_is_right?: boolean }
    save_cube: { sheet?: string, version?: string, said?: Record<string, any>, folder?: string }
    save_solid: { sheet?: string, version?: string, kind?: "glb" | "stl", folder?: string, pose?: string }
    save_the_pictures: { folder: string }
    see_solid: { sheet?: string, version?: string, turn?: string, pose?: string }
    see_stage: { sheet?: string }
    set_stage: { stage: Record<string, any>, sheet?: string, asked_for?: (string)[], idea?: string }
    share_of_place: { sheet: string, version: string, place: string, only_there?: boolean }
    shine: { sheet: string, version: string, lamps: (Record<string, any>)[], background?: boolean }
    show_cube: { cube: string }
    show_in_folder: { id?: string }
    show_save: { sheet: string, version?: string, place?: string, number?: number, at?: (number)[] }
    show_saved: { file: string }
    size_solid: { centimetres: number, sheet?: string, version?: string }
    skip_step: { sheet?: string }
    stage_words: { stage: Record<string, any> }
    start_setup: { base: string, styles?: (string)[] }
    steps_on: { sheet: string }
    stop: { id?: string }
    stop_trying: { training: string }
    switch_addon: { addon: string, on: boolean }
    take_answer: { answer: string, idea?: string, card?: string, model?: string, written_for?: string, settings?: Record<string, any>, sheet?: string, kind?: "imagine" | "tune", ask?: string }
    take_back_pack: { pack: string }
    take_card_out: { put_away?: string }
    take_colours: { sheet: string, version?: string }
    take_lamp: { sheet: string, version?: string, wait?: boolean }
    take_layers: { sheet: string, version: string }
    take_letters: { sheet: string, version?: string }
    take_pose: { picture: string, person?: string, sheet?: string }
    take_stage_answer: { answer: string, idea?: string, stage?: Record<string, any>, sheet?: string }
    time_to_move: { card: string, model: string, settings?: Record<string, any> }
    train_again: { training?: string, base?: string }
    train_bring_back: { files: (string)[], training?: string, base?: string, name?: string, trigger?: string, aim?: "style" | "character" }
    train_call: { training: string, name: string }
    train_check: { training?: string, leave_out?: (number)[], keep?: (number)[], done?: boolean, all?: boolean, page?: number }
    train_compare: { training?: string, looks_like?: Record<string, any>, strength_of?: string, ideas?: (string)[] }
    train_connect: { about?: Record<string, any>, folder?: string, training?: string }
    train_dropped: { batch: string, name?: string, aim?: "style" | "character", training?: string }
    train_keep: { training?: string, version?: string, strength?: number, name?: string, picture?: boolean, cover?: string }
    train_let_see: { training: string, yes: boolean }
    train_like: { training: string, files: Record<string, any> }
    train_pictures: { folder: string, name: string, aim?: "style" | "character", base?: string, may_see?: boolean, training?: string, trigger?: string, trainer_folder?: string }
    train_recipe: { training?: string, change?: Record<string, any>, trainer?: string, folder?: string, like?: string }
    train_run: { training?: string, do?: "start" | "pause" | "finish" }
    train_status: { training?: string, wait?: boolean }
    train_take_out: { training?: string, trainer?: string, folder?: string, card_gb?: number }
    train_try: { training?: string, again?: boolean }
    train_ways: { training?: string, look?: string }
    train_words: { training?: string, write?: Record<string, any>, means?: Record<string, any>, shared?: string, show?: (number)[], describer?: boolean, written_by?: string }
    try_pack_again: { pack: string }
    try_values: { setting: string, values?: (string)[], sheet?: string, style?: string }
    turn_by_hand: { sheet: string, settings?: Record<string, any>, card?: string, still?: boolean, hand?: string, exactly?: boolean, rulers?: (string)[] }
    turn_values: { settings?: Record<string, any>, why?: string, rulers?: (string)[], prompt?: string, asked_for?: (string)[], sheet?: string, written_by?: string }
    undo_change: { card?: string }
    use_thing: { id: string, do: "again" | "carry_on" | "share" | "put_away" | "bring_back", same?: boolean, with_words?: boolean, anyway?: boolean }
    wait: { id?: string }
    way_to_lines: { sheet: string, version: string }
    ways_to_change: { sheet?: string, version?: string }
    ways_to_enlarge: { sheet: string, version: string }
    what_goes: { folder: string }
    what_is_missing: { model: string }
    what_moved: { places?: Record<string, any>, sheet?: string, version?: string, beside?: string }
    who_is_this: { who: (string)[], sheet?: string }
    withdraw_ask: { id: string }
    workflow_document: { workflow: string }
    write_letter: { idea?: string, card?: string, model?: string, sheet?: string, kind?: "imagine" | "tune", settings?: Record<string, any>, ask?: string }
    write_stage_letter: { idea: string, stage?: Record<string, any>, model?: string }
  }
  /** What `python cli.py` takes. The documents are held against it. */
  interface InATerminal {
    add_pack: { pack: string, anyway?: boolean }
    add_to_comfyui: { folder: string, start_file_too?: boolean, shortcut_in?: string, speaks?: string }
    ask_person: { question: string, choices?: (Record<string, any>)[] }
    bring_drawing: { file: string, title?: string, whole?: boolean }
    bring_from_blender: { sheet?: string }
    bring_picture: { file: string, title?: string, sheet?: string }
    bring_solid_from_blender: { sheet?: string }
    change_card: { card?: string, outside?: (string)[], inside?: (string)[], always?: Record<string, any>, models?: Record<string, any>, styles?: (Record<string, any>)[], then?: Record<string, any>, drop_step?: number, called?: Record<string, any>, envelope?: string, writing?: string }
    check_computer: { report?: boolean }
    choose: { language?: string, depth?: "" | "first" | "more" | "all", begun?: boolean, skin?: "" | "handmade" | "glass", theme?: "" | "underlight" | "darkroom" | "cyanotype" | "graphite" | "vermilion" | "own", when?: "" | "night" | "day" | "system", colours?: Record<string, any>, theme_name?: string, wallpaper?: string, dim?: number, blur?: number }
    close_comfyui: {}
    colour_areas: { colours?: Record<string, any>, close?: (((number)[])[])[], idea?: string, sheet?: string, version?: string }
    connect_ai: { program: string }
    disconnect_ai: { program: string }
    draw_again: { sheet?: string, version?: string }
    explain: { word: "cfg" | "sampler" | "lora" }
    find_layers: { things?: (Record<string, any>)[], sheet?: string, version?: string, wait?: boolean }
    find_parts: { sheet?: string, version?: string }
    find_things: { what: "style" | "base" | "picture", words?: string, model?: string, after?: number }
    forget_person: { name: string }
    get_fonts: { script: "hans" | "hant" | "ja" | "ko" }
    get_instead: { model: string }
    get_ready: { model?: string }
    get_trainer: { name: string, folder?: string }
    give_back: { settings?: (string)[], sheet?: string }
    give_card: { card?: string, by?: string, terms?: string, model?: string }
    how_to_remove: { show?: "" | "everything" | "pictures" | "sheets" | "models" | "itself" }
    keep_frame: { at?: string, sheet?: string, version?: string, frame?: number }
    keep_person: { name: string, picture?: string, signs?: string, was?: string }
    keep_set: { name?: string, model?: string, settings?: Record<string, any>, sheet?: string, before?: string }
    keep_steps: { name: string, promise?: string, sheet?: string, version?: string, envelope?: string }
    lay_paper: { paper?: Record<string, any>, sheet?: string, version?: string }
    list_ai: {}
    list_cards: { card?: string }
    list_cast: {}
    list_comfyui: { folder?: string }
    list_models: {}
    list_own_cards: {}
    list_packs: { find?: string }
    list_sets: {}
    list_trainings: {}
    listen: { chat?: string, written_by?: string }
    look: { sheet?: string, version?: string, beside?: string, part?: string, number?: number }
    make: { idea?: string, prompt?: string, added?: string, card?: string, model?: string, settings?: Record<string, any>, sheet?: string, asked_for?: (string)[], written_by?: string, views?: (string)[], number?: number }
    make_card: { name: string, workflow?: string, promise?: string, outside?: (string)[], envelope?: string, models?: Record<string, any>, writing?: string }
    mark_place: { change: ((number)[])[], keep?: ((number)[])[], sheet?: string, version?: string }
    may_sell: { sheet?: string }
    open_desk: { sheet?: string, beside?: boolean }
    open_in_blender: { sheet?: string }
    open_solid_in_blender: { sheet?: string, version?: string, pose?: string }
    pick_one: { number: number, sheet?: string, version?: string, prompt?: string, denoise?: number, written_by?: string }
    put_card_away: { card: string }
    rate_wall: { rating?: Record<string, any>, take_back?: Record<string, any>, sheet?: string, version?: string }
    read_card: { card?: string }
    read_sheet: { sheet?: string }
    read_workflow: { file?: string, workflow?: string, open_now?: boolean }
    remove_trainer: { name: string }
    remove_underlight: {}
    repair: { id: string, undo?: boolean }
    restart_comfyui: {}
    save_as: { sheet?: string, version?: string, place?: string, folder?: string, number?: number, cut_is_right?: boolean }
    save_cube: { sheet?: string, version?: string, said?: Record<string, any>, folder?: string }
    save_solid: { sheet?: string, version?: string, kind?: "glb" | "stl", folder?: string, pose?: string }
    see_solid: { sheet?: string, version?: string, turn?: string, pose?: string }
    see_stage: { sheet?: string }
    set_stage: { stage: Record<string, any>, sheet?: string, asked_for?: (string)[], idea?: string }
    size_solid: { centimetres: number, sheet?: string, version?: string }
    skip_step: { sheet?: string }
    stop: { id?: string }
    take: { parts: (string)[], into: string, tests?: boolean }
    take_back_pack: { pack: string }
    take_card_out: { put_away?: string }
    take_pose: { picture: string, person?: string, sheet?: string }
    train_again: { training?: string, base?: string }
    train_bring_back: { files: (string)[], training?: string, base?: string, name?: string, trigger?: string, aim?: "style" | "character" }
    train_check: { training?: string, leave_out?: (number)[], keep?: (number)[], done?: boolean, all?: boolean, page?: number }
    train_compare: { training?: string, looks_like?: Record<string, any>, strength_of?: string, ideas?: (string)[] }
    train_connect: { about?: Record<string, any>, folder?: string, training?: string }
    train_keep: { training?: string, version?: string, strength?: number, name?: string, picture?: boolean, cover?: string }
    train_pictures: { folder: string, name: string, aim?: "style" | "character", base?: string, may_see?: boolean, training?: string, trigger?: string, trainer_folder?: string }
    train_recipe: { training?: string, change?: Record<string, any>, trainer?: string, folder?: string, like?: string }
    train_run: { training?: string, do?: "start" | "pause" | "finish" }
    train_status: { training?: string, wait?: boolean }
    train_take_out: { training?: string, trainer?: string, folder?: string, card_gb?: number }
    train_try: { training?: string, again?: boolean }
    train_ways: { training?: string, look?: string }
    train_words: { training?: string, write?: Record<string, any>, means?: Record<string, any>, shared?: string, show?: (number)[], describer?: boolean, written_by?: string }
    try_values: { setting: string, values?: (string)[], sheet?: string, style?: string }
    turn_values: { settings?: Record<string, any>, why?: string, rulers?: (string)[], prompt?: string, asked_for?: (string)[], sheet?: string, written_by?: string }
    undo_change: { card?: string }
    use_thing: { id: string, do: "again" | "carry_on" | "share" | "put_away" | "bring_back", same?: boolean, with_words?: boolean, anyway?: boolean }
    wait: { id?: string }
    what_moved: { places?: Record<string, any>, sheet?: string, version?: string, beside?: string }
  }
}
