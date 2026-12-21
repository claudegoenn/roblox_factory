"""The "In this town..." format: long-form (1.5-2.5 min) mystery stories in a themed town.

Structure: strange town rule -> narrator breaks it -> discovers a creature / secret place ->
escalation -> big twist about the narrator or their family -> choice + "part 2" hook.
"""
import random

from .themes import THEMES

TIMES_ALLOWED = ["day", "sunset", "dusk", "night", "golden", "red"]
SHOTS_EXTRA = ["aerial", "tracking"]

PROMPT = """You write viral, ORIGINAL "In this town..." stories for animated blocky-character TikTok/Shorts videos.
Format rules (follow them exactly):
- Line 1 starts with "In this town," (or "In my town,") and states the town's strange rule, curse or nightly event in one breath.
- First person, a kid narrator. Short spoken sentences (max 14 words per line), one sentence per line.
- Beats: the rule -> what happens if you break it -> the night the narrator breaks it -> they see the creature/secret ->
  they follow it -> discovery of a hidden place (tunnel, great hall, chamber) -> clues -> a BIG twist about the narrator or
  their family (chosen one, last heir, the creature protects the town, a parent lied...) -> a choice -> cliffhanger ending
  that asks for part 2.
- Keep it PG (young audience): suspense and mystery, no gore.
- {min_words}-{max_words} words total across {min_lines}-{max_lines} lines.
- The town theme is: {theme} ({theme_hint}). Invent your own names, rule, creature and secret that fit it.
  The story is fiction; never claim it is true."""

SCHEMA = """Return ONLY a JSON object:
{
  "format": "in_this_town",
  "title": "max 60 chars, curiosity-driven",
  "theme": "THEME",
  "category": "dark_secret" | "plot_twist" | "cliffhanger" | "family",
  "hook_style": "mystery",
  "mood": "suspense" | "mystery" | "epic",
  "characters": [
    {"id": "me", "name": "...", "gender": "m|f", "role": "narrator"},
    {"id": "dad", "name": "...", "gender": "m", "role": "father"},
    {"id": "guardian", "name": "The ...", "gender": "m", "role": "creature", "creature": one of CREATURES}
  ],
  "lines": [
    {"text": "...", "speaker": "narrator" or a character id for quoted dialogue,
     "location": one of LOCATIONS, "time": one of TIMES, "shot": one of SHOTS, "focus": character id,
     "actors": [{"id": "me", "action": one of ACTIONS, "emotion": one of EMOTIONS, "mark": "left|center|right"}],
     "sfx": one of SFX, "delivery": "short acting note", "cue": one of CUES, "intensity": 0.0-1.0, "twist": false}
  ],
  "caption": "...", "hashtags": ["..."]
}
Visual rules: open with an aerial shot of the town ("town_aerial", actors may be empty []), use "town_aerial"/"outskirts"/"landmark"
for establishing shots, "home_interior" for family scenes, "secret_passage" and "great_hall" for the discovery.
Night scenes use time "night"; the hall uses "golden"; danger moments may use "red". Use closeup for every reaction
(shock/scared), low_angle for the creature, tracking when walking/following. Change shot or location every line."""

THEME_HINT = {
    "desert_kingdom": "ancient desert kingdom with pyramids, palm trees, torches, markets",
    "medieval_village": "medieval village under a castle, knights, taverns, bells",
    "snow_village": "snowy mountain village, wooden cabins, lanterns, endless winter",
    "japanese_village": "old Japanese village, pagoda, cherry trees, paper lanterns",
    "pirate_harbor": "colourful pirate harbor, lighthouse, ships, sea legends",
    "jungle_village": "jungle village near an overgrown stepped temple",
    "wild_west": "dusty wild west town, saloon, mesas, sheriff",
    "neon_city": "futuristic neon city at night, towers, robots",
}

# ---------------------------------------------------------------- offline templates
VOCAB = {
    "desert_kingdom": dict(event="the great bell rings", lm="the pyramids", creature="the Stone Guardian", ck="stone_golem",
                           relic="a sandstone tablet with a glowing eye", ruler="the last pharaoh", hide="behind the clay pots"),
    "medieval_village": dict(event="the castle horn sounds", lm="the castle on the hill", creature="the Black Knight", ck="black_knight",
                             relic="a rusted iron crest with a lion on it", ruler="the lost king", hide="behind the barrels"),
    "snow_village": dict(event="the wind starts howling", lm="the mountain", creature="the Snow Beast", ck="yeti",
                         relic="a blue crystal that never melts", ruler="the first chief of the mountain", hide="behind the woodpile"),
    "japanese_village": dict(event="the temple drum beats", lm="the old pagoda", creature="the Red Samurai", ck="oni_samurai",
                             relic="a cracked fox mask", ruler="the last shogun", hide="behind the paper screens"),
    "pirate_harbor": dict(event="the lighthouse goes dark", lm="the lighthouse", creature="the Ghost Captain", ck="ghost_pirate",
                          relic="a golden compass that points nowhere", ruler="the pirate king", hide="behind the crates"),
    "jungle_village": dict(event="the jungle goes silent", lm="the old temple", creature="the Stone Idol", ck="stone_idol",
                           relic="a jade stone shaped like a jaguar", ruler="the last temple king", hide="behind the clay pots"),
    "wild_west": dict(event="the church bell rings at midnight", lm="the red mesa", creature="the Shadow Rider", ck="shadow",
                      relic="a silver sheriff star with my family name", ruler="the town's founder", hide="behind the water barrels"),
    "neon_city": dict(event="every screen in the city turns red", lm="the central tower", creature="the Iron Watcher", ck="robot",
                      relic="a chip with my face on it", ruler="the city's creator", hide="behind the vending machines"),
}


def _L(text, loc, time, shot, focus, actors, sfx="none", speaker="narrator", twist=False, intensity=None, delivery=None, cue=None):
    d = {"text": text, "location": loc, "time": time, "shot": shot, "focus": focus,
         "actors": [{"id": a[0], "action": a[1], "emotion": a[2], "mark": a[3]} for a in actors],
         "sfx": sfx, "speaker": speaker, "twist": twist}
    if intensity is not None:
        d["intensity"] = intensity
    if delivery:
        d["delivery"] = delivery
    if cue:
        d["cue"] = cue
    return d


def _guardian_story(theme, v, dad_name):
    E, LM, CR, RE, RU, HI = v["event"], v["lm"], v["creature"], v["relic"], v["ruler"], v["hide"]
    me = ("me",)
    return [
        _L(f"In this town, when {E}, everyone locks their doors.", "town_aerial", "night", "aerial", "me", [], "boom", delivery="low and mysterious"),
        _L("Nobody is allowed outside. Not even the guards.", "town_street", "night", "tracking", "me", [("me", "walk", "nervous", "center")]),
        _L("My father says it's just an old rule.", "home_interior", "night", "two_shot", "dad", [("dad", "talk", "neutral", "left"), ("me", "idle", "neutral", "right")]),
        _L(f"\"Stay inside, and never look out the window.\"", "home_interior", "night", "closeup", "dad", [("dad", "talk", "angry", "center")], speaker="dad", delivery="stern, quiet warning"),
        _L("But last night, I couldn't sleep.", "home_interior", "night", "closeup", "me", [("me", "sad", "nervous", "center")]),
        _L(f"Then I heard it. {E[0].upper() + E[1:]}.", "town_square", "night", "low_angle", "me", [], "boom", intensity=0.7),
        _L("Every door slammed shut. Every light went out.", "town_street", "night", "wide", "me", [], "whoosh"),
        _L("I crept to the window, even though I knew I shouldn't.", "home_interior", "night", "dolly_in", "me", [("me", "sneak", "nervous", "center")], delivery="whispering"),
        _L(f"Something was walking toward {LM}.", "outskirts", "night", "wide", "guardian", [("guardian", "walk", "neutral", "center")], "boom"),
        _L("It was taller than our house.", "outskirts", "night", "low_angle", "guardian", [("guardian", "idle", "angry", "center")], intensity=0.8),
        _L(f"Everyone calls it {CR}.", "outskirts", "night", "closeup", "guardian", [("guardian", "idle", "angry", "center")], delivery="hushed, scared"),
        _L("And then it stopped, and turned its head, directly at me.", "home_interior", "night", "closeup", "me", [("me", "shock", "shock", "center")], "boom", intensity=0.9, cue="gasp"),
        _L("I froze. I didn't even breathe.", "home_interior", "night", "closeup", "me", [("me", "tremble", "scared", "center")]),
        _L("It just walked away, into the dark.", "outskirts", "night", "tracking", "guardian", [("guardian", "walk_out", "neutral", "center")], "whoosh"),
        _L("So I did the dumbest thing of my life. I followed it.", "town_street", "night", "tracking", "me", [("me", "run", "nervous", "center")], delivery="half laughing at myself"),
        _L(f"It stopped at the bottom of {LM} and touched the stone.", "landmark", "night", "wide", "guardian", [("guardian", "point", "neutral", "center")]),
        _L("The wall slid open, revealing a staircase going underground.", "landmark", "night", "low_angle", "me", [("me", "shock", "shock", "left")], "boom"),
        _L("I waited until it was gone, then I went in.", "secret_passage", "night", "tracking", "me", [("me", "sneak", "scared", "center")], delivery="tense whisper"),
        _L("The tunnel went on forever, lit by torches nobody had lit.", "secret_passage", "night", "dolly_in", "me", [("me", "walk", "scared", "center")]),
        _L("At the end was an enormous golden hall.", "great_hall", "golden", "wide", "me", [("me", "shock", "shock", "center")], "boom", intensity=0.8),
        _L("Hundreds of stone statues, all kneeling.", "great_hall", "golden", "tracking", "me", [("me", "walk", "nervous", "center")]),
        _L(f"On the throne was {RE}.", "great_hall", "golden", "dolly_in", "me", [("me", "think", "confused", "center")], "ding"),
        _L("And carved under it, a name. My name.", "great_hall", "golden", "closeup", "me", [("me", "shock", "shock", "center")], "boom", twist=True, intensity=1.0, cue="gasp"),
        _L(f"Behind me, {CR} was standing in the doorway.", "great_hall", "golden", "low_angle", "guardian", [("guardian", "idle", "neutral", "center")], "boom"),
        _L("I thought it was going to destroy me.", "great_hall", "golden", "closeup", "me", [("me", "tremble", "scared", "center")]),
        _L("Instead, it slowly knelt down in front of me.", "great_hall", "golden", "two_shot", "guardian", [("guardian", "kneel", "neutral", "right"), ("me", "shock", "shock", "left")], intensity=0.9),
        _L(f"\"Welcome back,\" it said. \"We have waited for {RU}.\"", "great_hall", "golden", "closeup", "guardian", [("guardian", "talk", "neutral", "center")], speaker="guardian", delivery="deep, slow, ancient"),
        _L(f"Then I heard footsteps. It was my father, {dad_name}.", "great_hall", "golden", "medium", "dad", [("dad", "walk_in", "sad", "right"), ("me", "shock", "shock", "left")], "boom"),
        _L("\"I hoped this day would never come,\" he said.", "great_hall", "golden", "closeup", "dad", [("dad", "talk", "sad", "center")], speaker="dad", delivery="tired, regretful"),
        _L("He had known all along. And that rule wasn't to keep the monster out.", "great_hall", "red", "dolly_in", "me", [("me", "angry", "angry", "center")], intensity=0.8),
        _L("It was to keep me in. Part two?", "town_aerial", "night", "aerial", "me", [], "boom", delivery="quiet, ominous"),
    ]


def _forget_story(theme, v, dad_name):
    E, LM, CR, RE, HI = v["event"], v["lm"], v["creature"], v["relic"], v["hide"]
    return [
        _L("In this town, everyone forgets the day before. Everyone except me.", "town_aerial", "sunset", "aerial", "me", [], "boom", delivery="mysterious, slow"),
        _L("Every morning, the market opens like nothing ever happened.", "town_street", "day", "tracking", "me", [("me", "walk", "neutral", "center")]),
        _L("Same jokes. Same arguments. Same people.", "town_street", "day", "wide", "me", [("me", "facepalm", "nervous", "center")], delivery="flat and done with it"),
        _L("Yesterday, the baker's shop burned down. Today, it's back.", "town_square", "day", "medium", "me", [("me", "shock", "confused", "center")]),
        _L("I asked my father about it.", "home_interior", "day", "two_shot", "dad", [("dad", "idle", "neutral", "left"), ("me", "talk", "nervous", "right")]),
        _L("\"What fire?\" He looked at me like I was crazy.", "home_interior", "day", "closeup", "dad", [("dad", "talk", "confused", "center")], speaker="dad", delivery="puzzled, half laughing"),
        _L("So I started writing everything down.", "home_interior", "night", "dolly_in", "me", [("me", "think", "neutral", "center")]),
        _L(f"Every night, right when {E}, the whole town falls asleep at once.", "town_aerial", "night", "aerial", "me", [], "whoosh"),
        _L("Last night, I stayed awake on purpose.", "home_interior", "night", "closeup", "me", [("me", "nervous", "nervous", "center")], delivery="whispering"),
        _L(f"And I saw {CR} walking between the houses.", "town_street", "night", "wide", "guardian", [("guardian", "walk", "neutral", "center")], "boom", intensity=0.8),
        _L("It touched every door. One by one.", "town_street", "night", "low_angle", "guardian", [("guardian", "point", "neutral", "center")]),
        _L(f"I hid {HI} and held my breath.", "town_street", "night", "closeup", "me", [("me", "tremble", "scared", "center")], delivery="tense whisper"),
        _L("It stopped right in front of me.", "town_street", "night", "low_angle", "guardian", [("guardian", "idle", "angry", "center")], "boom", intensity=0.9),
        _L("But it didn't touch my door. It never does.", "town_street", "night", "closeup", "me", [("me", "shock", "shock", "center")], cue="gasp"),
        _L(f"It walked out of town, toward {LM}. So I followed.", "outskirts", "night", "tracking", "me", [("me", "sneak", "nervous", "center")]),
        _L("Inside was a tunnel full of glowing writing.", "secret_passage", "night", "dolly_in", "me", [("me", "walk", "scared", "center")]),
        _L("Every wall was covered in the same words.", "secret_passage", "night", "closeup", "me", [("me", "think", "confused", "center")]),
        _L("\"Make them forget, so they never remember the war.\"", "great_hall", "golden", "dolly_in", "me", [("me", "shock", "shock", "center")], "ding", delivery="reading slowly, scared"),
        _L(f"In the middle of the hall was {RE}.", "great_hall", "golden", "wide", "me", [("me", "walk", "nervous", "center")]),
        _L("When I touched it, I saw everything.", "great_hall", "red", "closeup", "me", [("me", "shock", "shock", "center")], "boom", intensity=0.9),
        _L("The town was destroyed a hundred years ago.", "town_aerial", "red", "aerial", "me", [], "boom"),
        _L(f"{CR} rebuilt it. Every single night. With their memories.", "great_hall", "golden", "low_angle", "guardian", [("guardian", "idle", "sad", "center")]),
        _L("And then I saw a little kid next to it, helping.", "great_hall", "golden", "closeup", "me", [("me", "think", "confused", "center")]),
        _L("That kid was me.", "great_hall", "golden", "closeup", "me", [("me", "shock", "shock", "center")], "boom", twist=True, intensity=1.0, cue="gasp"),
        _L("I'm not the only one who remembers. I'm the one who makes them forget.", "great_hall", "red", "dolly_in", "me", [("me", "cry", "cry", "center")], delivery="voice cracking"),
        _L(f"{CR} knelt and handed me the stone.", "great_hall", "golden", "two_shot", "guardian", [("guardian", "kneel", "sad", "right"), ("me", "sad", "sad", "left")]),
        _L("\"Tonight it is your turn,\" it said.", "great_hall", "golden", "closeup", "guardian", [("guardian", "talk", "neutral", "center")], speaker="guardian", delivery="deep, slow, gentle"),
        _L("Should I let them forget? Or tell them the truth? Part two decides.", "town_aerial", "night", "aerial", "me", [], "boom", delivery="quiet, asking the viewer"),
    ]


TEMPLATES = [("guardian", _guardian_story, "The night I followed {creature}"), ("forget", _forget_story, "Everyone in my town forgets... except me")]


def offline_story(seed=None, theme=None):
    r = random.Random(seed)
    theme = theme if theme in THEMES else r.choice(list(THEMES))
    v = VOCAB[theme]
    tid, fn, title = r.choice(TEMPLATES)
    th = THEMES[theme]
    names = list(th["names"])
    r.shuffle(names)
    me_g = r.choice("mf")
    dad_name = names[1]
    lines = fn(theme, v, dad_name)
    return {
        "format": "in_this_town", "theme": theme, "template_id": f"town_{tid}",
        "title": title.format(creature=v["creature"]),
        "category": "plot_twist", "hook_style": "mystery", "mood": "suspense", "source": "offline",
        "characters": [
            {"id": "me", "name": names[0], "gender": me_g, "role": "narrator"},
            {"id": "dad", "name": dad_name, "gender": "m", "role": "father"},
            {"id": "guardian", "name": v["creature"].replace("the ", "The "), "gender": "m", "role": "creature", "creature": v["ck"]},
        ],
        "lines": lines,
        "caption": "Would you have followed it? Part 2?",
        "hashtags": ["inthistown", "storytime", "mystery", "plottwist"],
    }
