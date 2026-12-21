"""Offline story generator: used when no LLM key is set (or the API fails).

Each template is a full short story with slots. Names, details and the twist branch
are randomised, so one template yields many different videos. The LLM path in
story.py produces far more variety; this keeps the factory running without it.
"""
import random

GIRLS = ["Lily", "Mia", "Ava", "Zoe", "Chloe", "Emma", "Bella", "Ruby", "Sophie", "Nora", "Ivy", "Maya"]
BOYS = ["Jayden", "Liam", "Noah", "Mason", "Leo", "Ethan", "Kai", "Max", "Owen", "Ryan", "Eli", "Lucas"]


def A(i, act, emo, mark):
    return {"id": i, "action": act, "emotion": emo, "mark": mark}


def L(text, loc, shot, focus, actors, sfx="none", speaker="narrator", twist=False):
    return {"text": text, "location": loc, "shot": shot, "focus": focus, "actors": actors,
            "sfx": sfx, "speaker": speaker, "twist": twist}


def _t_rich_poor(r, me, b, c):
    amount = r.choice(["a thousand dollars", "five thousand Robux", "a brand new phone"])
    twist = r.choice(["owner", "scholarship"])
    lines = [
        L(f"Everyone laughed at me for being poor. Then my dad walked into the school.", "school_hallway", "closeup", "me", [A("me", "sad", "sad", "center")], "boom"),
        L(f"I'm {me['name']}. I wear the same hoodie every day, and {b['name']} never lets me forget it.", "school_hallway", "medium", "me", [A("me", "idle", "sad", "left"), A("b", "smug", "smug", "right")]),
        L(f"\"Nice rags. Did you find those in a trash can?\"", "school_hallway", "closeup", "b", [A("b", "point", "laugh", "right"), A("me", "sad", "sad", "left")], speaker="b"),
        L(f"The whole hallway started laughing. Even my old friend {c['name']}.", "school_hallway", "wide", "me", [A("me", "cry", "cry", "center"), A("b", "laugh", "laugh", "right"), A("c", "laugh", "laugh", "left")], "gasp"),
        L(f"Then {b['name']} bet {amount} that my family couldn't even afford lunch.", "cafeteria", "two_shot", "b", [A("b", "talk", "smug", "right"), A("me", "angry", "angry", "left")]),
        L(f"I didn't say anything. I just texted my dad.", "cafeteria", "dolly_in", "me", [A("me", "phone", "neutral", "center")], "ding"),
    ]
    if twist == "owner":
        lines += [
            L(f"Ten minutes later, the principal ran into the cafeteria, sweating.", "cafeteria", "medium", "c", [A("c", "run_in", "nervous", "right"), A("me", "idle", "neutral", "left")], "whoosh"),
            L(f"\"Sir, we didn't know your son went here!\"", "cafeteria", "closeup", "c", [A("c", "talk", "scared", "center")], speaker="c"),
            L(f"My dad doesn't just have money. He owns the company that built this school.", "cafeteria", "low_angle", "me", [A("me", "smug", "smug", "center")], "boom", twist=True),
            L(f"{b['name']}'s face went completely white.", "cafeteria", "closeup", "b", [A("b", "shock", "shock", "center")], "gasp"),
            L(f"I just said, \"You owe me {amount}.\"", "cafeteria", "two_shot", "me", [A("me", "point", "smug", "left"), A("b", "scared", "scared", "right")]),
            L(f"But what my dad did next shocked everyone even more. Part two?", "cafeteria", "dolly_in", "me", [A("me", "idle", "smug", "center")], "boom"),
        ]
    else:
        lines += [
            L(f"He came in with a giant envelope and a camera crew behind him.", "school_hallway", "wide", "me", [A("c", "walk_in", "happy", "right"), A("me", "shock", "shock", "left")], "whoosh"),
            L(f"I had won the national science prize. A full scholarship. Live on TV.", "school_hallway", "low_angle", "me", [A("me", "celebrate", "laugh", "center")], "boom", twist=True),
            L(f"{b['name']} tried to hide behind a locker, but the camera found her first.", "school_hallway", "closeup", "b", [A("b", "sneak", "nervous", "right")], "gasp"),
            L(f"\"And who's this? Your best friend?\" the reporter asked.", "school_hallway", "two_shot", "b", [A("b", "shock", "shock", "right"), A("me", "smug", "smug", "left")]),
            L(f"I smiled and said, \"No. That's the girl who bet I couldn't afford lunch.\"", "school_hallway", "closeup", "me", [A("me", "smug", "smug", "center")], "boom"),
            L(f"The clip went viral by midnight. Would you have said it?", "bedroom", "medium", "me", [A("me", "phone", "laugh", "center")], "ding"),
        ]
    return dict(title="They laughed at the poor kid...", category="rich_vs_poor", hook_style="shock_statement", mood="drama", lines=lines)


def _t_betrayal(r, me, b, c):
    thing = r.choice(["our science project", "my song for the talent show", "my art project"])
    lines = [
        L(f"My best friend stole {thing} and won first place with it.", "classroom", "closeup", "me", [A("me", "angry", "angry", "center")], "boom"),
        L(f"{b['name']} and I had been best friends since kindergarten.", "park", "two_shot", "me", [A("me", "laugh", "happy", "left"), A("b", "laugh", "happy", "right")]),
        L(f"I worked on {thing} for three weeks. Every single night.", "bedroom", "dolly_in", "me", [A("me", "think", "neutral", "center")]),
        L(f"The night before the deadline, {b['name']} came over and asked to see it.", "bedroom", "medium", "b", [A("b", "walk_in", "happy", "right"), A("me", "wave", "happy", "left")], "ding"),
        L(f"The next morning, my file was gone.", "bedroom", "closeup", "me", [A("me", "shock", "shock", "center")], "gasp"),
        L(f"And at the assembly, {b['name']} walked on stage and presented MY work.", "party", "wide", "b", [A("b", "wave", "smug", "center"), A("me", "shock", "shock", "left")], "boom"),
        L(f"\"I came up with all of this myself,\" she said, smiling right at me.", "party", "closeup", "b", [A("b", "talk", "smug", "center")], speaker="b"),
        L(f"Everyone clapped. I wanted to disappear.", "party", "medium", "me", [A("me", "cry", "cry", "left"), A("c", "clap", "happy", "right")]),
        L(f"But {b['name']} forgot one thing. I record every work session.", "party", "low_angle", "me", [A("me", "smug", "smug", "center")], "boom", twist=True),
        L(f"I walked up to {c['name']}, the teacher, and pressed play.", "party", "two_shot", "c", [A("me", "phone", "smug", "left"), A("c", "shock", "shock", "right")], "whoosh"),
        L(f"Three weeks of videos. Every one of them dated.", "party", "closeup", "c", [A("c", "shock", "shock", "center")], "gasp"),
        L(f"The prize was mine by lunch. {b['name']} hasn't talked to me since.", "classroom", "medium", "me", [A("me", "celebrate", "happy", "left"), A("b", "sad", "sad", "right")]),
        L(f"Was I wrong to expose her in front of everyone?", "classroom", "dolly_in", "me", [A("me", "shrug", "confused", "center")], "ding"),
    ]
    return dict(title="My best friend stole my project", category="friendship_betrayal", hook_style="shock_statement", mood="drama", lines=lines)


def _t_cheating_test(r, me, b, c):
    lines = [
        L(f"My teacher accused me of cheating. On a test I studied all week for.", "classroom", "closeup", "me", [A("me", "shock", "shock", "center")], "boom"),
        L(f"I got a perfect score. First time ever.", "classroom", "medium", "me", [A("me", "celebrate", "laugh", "center")], "ding"),
        L(f"But Mr. {c['name']} slammed it on my desk.", "classroom", "low_angle", "c", [A("c", "angry", "angry", "right"), A("me", "scared", "scared", "left")], "boom"),
        L(f"\"Nobody goes from a D to a hundred. Who gave you the answers?\"", "classroom", "closeup", "c", [A("c", "point", "angry", "center")], speaker="c"),
        L(f"Behind him, {b['name']} was smirking. The teacher's favorite.", "classroom", "over_shoulder", "b", [A("b", "smug", "smug", "right"), A("me", "idle", "sad", "left")]),
        L(f"He sent me to the principal. My mom got a call.", "small_house", "medium", "me", [A("me", "sad", "sad", "left"), A("c", "angry", "angry", "right")]),
        L(f"So I asked for one thing. Let me retake the test. Right now, in front of everyone.", "classroom", "dolly_in", "me", [A("me", "talk", "angry", "center")], speaker="narrator"),
        L(f"I got a hundred. Again.", "classroom", "closeup", "me", [A("me", "smug", "smug", "center")], "boom", twist=True),
        L(f"And while the class cheered, a paper fell out of {b['name']}'s backpack.", "classroom", "wide", "b", [A("b", "shock", "shock", "right"), A("me", "point", "shock", "left")], "gasp"),
        L(f"It was the answer key. With the teacher's handwriting on it.", "classroom", "closeup", "c", [A("c", "shock", "shock", "center")], "boom"),
        L(f"Turns out his favorite had been stealing it for months.", "classroom", "two_shot", "b", [A("b", "cry", "cry", "right"), A("c", "facepalm", "sad", "left")]),
        L(f"He never apologized to me. Should I report him?", "classroom", "medium", "me", [A("me", "shrug", "confused", "center")], "ding"),
    ]
    return dict(title="Teacher said I cheated...", category="school_drama", hook_style="injustice", mood="drama", lines=lines)


def _t_family_birthday(r, me, b, c):
    lines = [
        L(f"My whole family forgot my birthday. Or that's what I thought.", "small_house", "closeup", "me", [A("me", "sad", "sad", "center")], "boom"),
        L(f"I came downstairs expecting balloons. Nothing.", "small_house", "wide", "me", [A("me", "walk_in", "happy", "left")]),
        L(f"My mom was on her phone. My brother {b['name']} was gaming.", "small_house", "two_shot", "b", [A("c", "phone", "neutral", "right"), A("b", "sit", "neutral", "left")]),
        L(f"\"Can you take out the trash?\" That's all she said to me.", "small_house", "closeup", "c", [A("c", "talk", "neutral", "center")], speaker="c"),
        L(f"I went to my room and cried for an hour.", "bedroom", "medium", "me", [A("me", "cry", "cry", "center")], "gasp"),
        L(f"Then {b['name']} knocked. \"Mom needs you at the park. Now.\"", "bedroom", "two_shot", "b", [A("b", "walk_in", "nervous", "right"), A("me", "sad", "sad", "left")], "ding"),
        L(f"I almost didn't go.", "street", "medium", "me", [A("me", "walk", "sad", "center")]),
        L(f"When I got there, my entire class jumped out from behind the trees.", "park", "wide", "me", [A("b", "jump", "laugh", "left"), A("c", "jump", "laugh", "right"), A("me", "shock", "shock", "center")], "boom", twist=True),
        L(f"They had planned it for two months. Even my grandma flew in.", "park", "orbit", "me", [A("me", "cry", "love", "center"), A("c", "hug", "happy", "right")]),
        L(f"But the real surprise was waiting under the table.", "park", "dolly_in", "me", [A("me", "think", "confused", "center")], "whoosh"),
        L(f"A tiny box with a note: \"Open this when you're alone.\"", "park", "closeup", "me", [A("me", "shock", "shock", "center")], "gasp"),
        L(f"What was inside changed everything. Part two if this gets a thousand likes.", "bedroom", "medium", "me", [A("me", "idle", "nervous", "center")], "boom"),
    ]
    return dict(title="My family forgot my birthday", category="family", hook_style="false_sadness", mood="wholesome", lines=lines)


def _t_revenge_lunch(r, me, b, c):
    sauce = r.choice(["the spiciest hot sauce in the world", "ghost pepper sauce", "a whole bottle of wasabi"])
    lines = [
        L(f"The school bully stole my lunch every single day. So I made a special one.", "cafeteria", "closeup", "me", [A("me", "smug", "smug", "center")], "boom"),
        L(f"{b['name']} was twice my size and never asked. He just took it.", "cafeteria", "low_angle", "b", [A("b", "laugh", "laugh", "right"), A("me", "sad", "sad", "left")]),
        L(f"\"Thanks for lunch, loser.\"", "cafeteria", "closeup", "b", [A("b", "talk", "smug", "center")], speaker="b"),
        L(f"So on Friday, I made a sandwich with {sauce}.", "small_house", "dolly_in", "me", [A("me", "laugh", "smug", "center")], "ding"),
        L(f"At lunch, he grabbed it like always and took a giant bite.", "cafeteria", "two_shot", "b", [A("b", "idle", "happy", "right"), A("me", "idle", "neutral", "left")]),
        L(f"Three seconds. That's how long it took.", "cafeteria", "closeup", "b", [A("b", "shock", "shock", "center")], "boom"),
        L(f"He started screaming and ran straight out of the cafeteria.", "cafeteria", "wide", "b", [A("b", "run_away", "cry", "right"), A("me", "laugh", "laugh", "left")], "whoosh"),
        L(f"Everyone was laughing. I thought I'd won.", "cafeteria", "medium", "me", [A("me", "celebrate", "laugh", "center")]),
        L(f"Until Principal {c['name']} walked in holding the other half of my sandwich.", "cafeteria", "low_angle", "c", [A("c", "walk_in", "angry", "right"), A("me", "scared", "scared", "left")], "boom", twist=True),
        L(f"\"Whose lunch is this?\" Her eyes were watering.", "cafeteria", "closeup", "c", [A("c", "talk", "cry", "center")], speaker="c"),
        L(f"She had taken a bite too.", "cafeteria", "closeup", "me", [A("me", "nervous", "nervous", "center")], "gasp"),
        L(f"I got detention. But {b['name']} never touched my lunch again. Worth it?", "classroom", "medium", "me", [A("me", "shrug", "smug", "center")], "ding"),
    ]
    return dict(title="Bully stole my lunch so I did this", category="revenge", hook_style="revenge_setup", mood="comedy", lines=lines)


def _t_secret_room(r, me, b, c):
    lines = [
        L(f"I found a hidden door behind my closet. My parents said it didn't exist.", "bedroom", "closeup", "me", [A("me", "scared", "scared", "center")], "boom"),
        L(f"We had just moved into the house on {r.choice(['Maple', 'Willow', 'Oak'])} Street.", "street", "wide", "me", [A("me", "walk_in", "happy", "left"), A("c", "walk_in", "happy", "right")]),
        L(f"Every night at 3 a.m., I heard knocking from inside my wall.", "bedroom", "dolly_in", "me", [A("me", "tremble", "scared", "center")], "gasp"),
        L(f"I told my dad. He laughed. \"Old houses make noises.\"", "small_house", "two_shot", "c", [A("c", "laugh", "laugh", "right"), A("me", "idle", "nervous", "left")]),
        L(f"So one night, I moved my clothes and found a tiny door.", "bedroom", "closeup", "me", [A("me", "sneak", "nervous", "center")], "whoosh"),
        L(f"Inside was a room. With a bed, a lamp, and fresh snacks.", "small_house", "wide", "me", [A("me", "shock", "shock", "center")], "boom"),
        L(f"Someone had been living in my wall.", "small_house", "low_angle", "me", [A("me", "scared", "scared", "center")], "gasp"),
        L(f"Then I heard footsteps behind me.", "small_house", "closeup", "me", [A("me", "tremble", "scared", "center")], "boom"),
        L(f"It was {b['name']}. The kid from next door. Crying.", "small_house", "two_shot", "b", [A("b", "cry", "cry", "right"), A("me", "shock", "shock", "left")], twist=True),
        L(f"\"Please don't tell. My house isn't safe right now.\"", "small_house", "closeup", "b", [A("b", "talk", "sad", "center")], speaker="b"),
        L(f"I told my parents anyway, and they helped him get real help. Today he's my best friend.", "park", "medium", "me", [A("me", "hug", "love", "left"), A("b", "hug", "happy", "right")]),
        L(f"Would you have told?", "park", "dolly_in", "me", [A("me", "shrug", "confused", "center")], "ding"),
    ]
    return dict(title="Someone was living in my wall", category="dark_secret", hook_style="mystery", mood="suspense", lines=lines)


def _t_bf_mall(r, me, b, c):
    twist = r.choice(["party", "karma"])
    lines = [
        L(f"My boyfriend said he was sick. Then I saw him at the mall with my best friend.", "mall", "closeup", "me", [A("me", "shock", "shock", "center")], "boom"),
        L(f"{b['name']} texted me: \"Feeling terrible, staying home today.\"", "bedroom", "medium", "me", [A("me", "phone", "neutral", "center")], "ding"),
        L(f"So I went shopping to cheer myself up.", "mall", "wide", "me", [A("me", "walk_in", "happy", "left")]),
        L(f"And there he was. Laughing. With {c['name']}.", "mall", "two_shot", "b", [A("b", "laugh", "laugh", "left"), A("c", "laugh", "laugh", "right")], "boom"),
        L(f"They were holding shopping bags. Whispering.", "mall", "over_shoulder", "c", [A("c", "talk", "happy", "right"), A("b", "idle", "happy", "left")]),
        L(f"I walked right up to them. \"Feeling better?\"", "mall", "closeup", "me", [A("me", "angry", "angry", "center")], speaker="narrator"),
    ]
    if twist == "party":
        lines += [
            L(f"{b['name']} turned white. {c['name']} hid the bags behind her back.", "mall", "two_shot", "b", [A("b", "shock", "shock", "left"), A("c", "nervous", "nervous", "right")], "gasp"),
            L(f"I didn't wait for an answer. I walked out and blocked them both.", "street", "medium", "me", [A("me", "walk_out", "cry", "center")], "whoosh"),
            L(f"That weekend, my mom made me go to a family dinner.", "mansion", "wide", "me", [A("me", "walk_in", "sad", "left")]),
            L(f"I opened the door and everyone screamed \"Surprise!\"", "party", "wide", "me", [A("b", "jump", "laugh", "left"), A("c", "jump", "laugh", "right"), A("me", "shock", "shock", "center")], "boom", twist=True),
            L(f"The bags were decorations. They'd been planning my party for weeks.", "party", "closeup", "b", [A("b", "shrug", "nervous", "center")]),
            L(f"And I had blocked them both. Who's in the wrong here?", "party", "dolly_in", "me", [A("me", "facepalm", "nervous", "center")], "ding"),
        ]
    else:
        lines += [
            L(f"\"It's not what it looks like!\" Of course he said that.", "mall", "closeup", "b", [A("b", "talk", "nervous", "center")], speaker="b"),
            L(f"I took one photo, smiled, and walked away.", "mall", "medium", "me", [A("me", "phone", "smug", "center")], "ding"),
            L(f"What they didn't know: {c['name']}'s mom is my mom's best friend.", "small_house", "low_angle", "me", [A("me", "smug", "smug", "center")], "boom", twist=True),
            L(f"By dinner, both of them were grounded for a month.", "small_house", "two_shot", "c", [A("c", "cry", "cry", "right"), A("b", "facepalm", "sad", "left")], "gasp"),
            L(f"And {b['name']}'s 'sick day' was all over the group chat.", "classroom", "wide", "b", [A("b", "sad", "sad", "center")]),
            L(f"Too much, or did they deserve it?", "bedroom", "dolly_in", "me", [A("me", "shrug", "smug", "center")], "ding"),
        ]
    return dict(title="He said he was sick...", category="relationship_drama", hook_style="caught_lying", mood="drama", lines=lines)


def _t_voice_message(r, me, b, c):
    lines = [
        L(f"I sent my crush a voice message that was meant for my mom.", "bedroom", "closeup", "me", [A("me", "scared", "scared", "center")], "boom"),
        L(f"Me and my mom have the same contact emoji. Big mistake.", "bedroom", "medium", "me", [A("me", "phone", "neutral", "center")]),
        L(f"The message said: \"Mom, please buy more cream for my pimples, they're huge.\"", "bedroom", "dolly_in", "me", [A("me", "talk", "nervous", "center")], "ding"),
        L(f"It went to {b['name']}. The cutest boy in school.", "school_hallway", "low_angle", "b", [A("b", "phone", "neutral", "center")], "gasp"),
        L(f"Two blue checks. He listened to all of it.", "bedroom", "closeup", "me", [A("me", "shock", "shock", "center")], "boom"),
        L(f"I threw my phone across the room and screamed into my pillow.", "bedroom", "wide", "me", [A("me", "cry", "cry", "center")]),
        L(f"The next day I tried to hide behind {c['name']} all morning.", "school_hallway", "two_shot", "me", [A("me", "sneak", "nervous", "left"), A("c", "laugh", "laugh", "right")]),
        L(f"But {b['name']} walked straight up to my locker.", "school_hallway", "medium", "b", [A("b", "walk_in", "happy", "right"), A("me", "nervous", "nervous", "left")], "whoosh"),
        L(f"He handed me a tiny bag. Inside was the exact cream I asked for.", "school_hallway", "closeup", "me", [A("me", "shock", "love", "center")], "boom", twist=True),
        L(f"\"My sister uses this one. Works in two days.\"", "school_hallway", "closeup", "b", [A("b", "talk", "happy", "center")], speaker="b"),
        L(f"Then he asked me to the dance.", "school_hallway", "two_shot", "b", [A("b", "idle", "love", "right"), A("me", "celebrate", "love", "left")], "ding"),
        L(f"Best mistake of my life. Ever sent a message to the wrong person?", "party", "medium", "me", [A("me", "dance", "laugh", "center")]),
    ]
    return dict(title="Sent my crush the WRONG voice message", category="funny", hook_style="embarrassing", mood="comedy", lines=lines)


TEMPLATES = [
    (_t_rich_poor, ("m", "f", "m"), ("narrator, poor kid", "rich popular girl, bully", "dad / principal")),
    (_t_betrayal, ("f", "f", "m"), ("narrator", "best friend, liar", "teacher")),
    (_t_cheating_test, ("m", "m", "m"), ("narrator, nerd", "teacher's favorite", "teacher")),
    (_t_family_birthday, ("f", "m", "f"), ("narrator", "brother", "mom")),
    (_t_revenge_lunch, ("m", "m", "f"), ("narrator", "bully", "principal")),
    (_t_secret_room, ("f", "m", "m"), ("narrator", "neighbor kid, poor", "dad")),
    (_t_bf_mall, ("f", "m", "f"), ("narrator", "boyfriend, liar", "best friend")),
    (_t_voice_message, ("f", "m", "f"), ("narrator", "crush, popular", "best friend")),
]


def offline_story(seed=None, avoid_ids=(), prefer_category=None):
    r = random.Random(seed)
    options = list(range(len(TEMPLATES)))
    r.shuffle(options)
    if prefer_category:
        options.sort(key=lambda i: 0 if TEMPLATES[i][0].__name__.find(prefer_category.split("_")[0]) >= 0 else 1)
    pick = options[0]
    for i in options:
        if TEMPLATES[i][0].__name__ not in avoid_ids:
            pick = i
            break
    fn, genders, roles = TEMPLATES[pick]
    used = set()
    cast = []
    for cid, g, role in zip(("me", "b", "c"), genders, roles):
        pool = [n for n in (GIRLS if g == "f" else BOYS) if n not in used]
        name = r.choice(pool)
        used.add(name)
        cast.append({"id": cid, "name": name, "gender": g, "role": role})
    me, b, c = cast
    story = fn(r, me, b, c)
    story["characters"] = cast
    story["template_id"] = fn.__name__
    story["source"] = "offline"
    return story
