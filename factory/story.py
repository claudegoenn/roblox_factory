"""Story engine: invents a story and turns it into a scene-by-scene script.

Primary path: Claude via the Anthropic API (set ANTHROPIC_API_KEY).
Fallback: the offline template bank in storybank.py.
"""
import hashlib
import json
import os
import random
import re
import time

from . import format_town, storybank, town
from .themes import THEMES, CREATURES
from .avatar import EMOTIONS
from .locations import LOCATIONS, resolve

CATEGORIES = ["school_drama", "relationship_drama", "cheating", "family", "friendship_betrayal",
              "rich_vs_poor", "revenge", "dark_secret", "plot_twist", "funny", "cliffhanger"]
HOOK_STYLES = ["shock_statement", "injustice", "caught_lying", "mystery", "revenge_setup",
               "embarrassing", "false_sadness", "question", "confession"]
ACTIONS = ["idle", "talk", "walk", "walk_in", "walk_out", "run", "run_in", "run_away", "point", "shock",
           "scared", "tremble", "cry", "laugh", "angry", "push", "fight", "fall", "hug", "sit", "dance",
           "facepalm", "think", "wave", "shrug", "clap", "phone", "sneak", "kneel", "smug", "sad",
           "celebrate", "jump", "lie"]
SHOTS = ["wide", "medium", "closeup", "two_shot", "low_angle", "high_angle", "over_shoulder", "dolly_in", "orbit", "aerial", "tracking"]
MARKS = ["far_left", "left", "center", "right", "far_right"]
SFX = ["none", "boom", "whoosh", "ding", "gasp", "pop", "record_scratch"]
CUES = ["none", "gasp", "laugh", "sigh", "scoff", "sniff", "giggle"]
# acting note used when a story (e.g. offline bank) has none
DEFAULT_DELIVERY = {
    "neutral": "casual, like telling a friend", "happy": "bright and warm, smiling", "laugh": "laughing while talking",
    "sad": "quiet, hurt, slower", "cry": "voice cracking, close to tears", "angry": "annoyed, sharp and fast",
    "shock": "shocked, almost shouting", "scared": "tense whisper, scared", "smug": "smug and sassy, slow",
    "love": "soft and giddy", "nervous": "nervous, rushing the words", "confused": "puzzled, half laughing",
}
DEFAULT_CUE = {"shock": "gasp", "laugh": "laugh", "sad": "sigh", "smug": "scoff", "cry": "sniff"}
MOODS = ["drama", "suspense", "comedy", "sad", "wholesome", "mystery", "epic"]

SYSTEM_PROMPT = """You write viral, ORIGINAL short-form stories told in the style of "Roblox story" videos on TikTok/YouTube Shorts.
The audience includes young teens, so keep everything PG: no sexual content, no slurs, no graphic violence, no self-harm, no drugs or alcohol, no real people or brands.
Drama, betrayal, revenge, secrets, crushes, dating drama at a teen level, rich vs poor and funny disasters are all fine.

Write in first person, as if the narrator is telling a friend. Short punchy sentences. Natural spoken English.
Line 1 is the HOOK: 6-14 words, drops the viewer straight into the most shocking part. Never start with "Hi", "So", "Once upon a time" or an introduction.
Escalate every 2-3 lines. Include at least one real twist the viewer would not guess. End on a punchline, a question to the viewer, or a "part two?" cliffhanger.
Total spoken length: {min_words}-{max_words} words across {min_lines}-{max_lines} lines (that is {min_sec}-{max_sec} seconds of narration).
The story is fiction; do not claim it is true."""

SCHEMA_HINT = """Return ONLY a JSON object, no markdown, with exactly this shape:
{
  "title": "max 60 chars, curiosity-driven but honest",
  "category": one of CATEGORIES,
  "hook_style": one of HOOK_STYLES,
  "mood": one of MOODS,
  "characters": [ {"id": "me", "name": "...", "gender": "f|m", "role": "narrator, <one-word trait>"},
                  {"id": "b", "name": "...", "gender": "f|m", "role": "<role, e.g. rich popular girl, bully, best friend, mom, teacher>"} ],
  "lines": [
    {"text": "spoken words for this beat",
     "speaker": "narrator" or a character id when the line is that character's quoted dialogue,
     "location": one of LOCATIONS,
     "shot": one of SHOTS,
     "focus": character id the camera is about,
     "actors": [ {"id": "me", "action": one of ACTIONS, "emotion": one of EMOTIONS, "mark": one of MARKS} ],
     "sfx": one of SFX,
     "delivery": "3-8 word acting note for the voice actor, e.g. 'whispering, scared to get caught', 'laughing mid-sentence', 'flat and done with it', 'shocked, almost shouting'",
     "cue": one of CUES (a non-verbal sound the speaker makes at the START of the line, usually "none"),
     "intensity": 0.0-1.0 (how big the emotion is; most lines 0.3-0.6, the twist 0.8-1.0),
     "twist": true only on the twist line }
  ],
  "caption": "one-line post caption that invites comments",
  "hashtags": ["5-8 hashtags without #"]
}
Rules: 2-4 characters; the narrator always has id "me". Each line shows 1-3 actors. Two actors on screen use marks left/right (three: left/center/right).
Vary locations and shots so the video never looks static; use closeup for reactions and low_angle for power moments.
Dialogue lines put the quote in "text" with quotation marks and set speaker to that character id.
Voice acting matters most: the narrator should sound like a real teen gossiping to a friend - sarcastic, dramatic, sometimes laughing at their own story.
Vary delivery line to line (never the same note twice in a row). Use cues sparingly (2-4 per story)."""


def _strategy_hint(strategy):
    if not strategy:
        return ""
    parts = []
    if strategy.get("top_hooks"):
        parts.append("Hooks that performed best on this channel (learn from their style, never copy them):\n- " + "\n- ".join(strategy["top_hooks"][:5]))
    if strategy.get("notes"):
        parts.append("Channel learnings: " + strategy["notes"])
    return "\n\n".join(parts)


def text_engine_available():
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("GEMINI_API_KEY"))


def _call_claude_cli(prompt, system):
    """Uses your Claude subscription through the Claude Code CLI (token from `claude setup-token`)."""
    import shutil
    import subprocess
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("Claude Code CLI not installed (npm install -g @anthropic-ai/claude-code)")
    r = subprocess.run([exe, "-p", f"{system}\n\n{prompt}", "--output-format", "text"], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"claude CLI failed: {r.stderr[-400:]}")
    return r.stdout


def _call_gemini(prompt, system, cfg):
    import urllib.request
    model = (cfg or {}).get("story", {}).get("gemini_model", "gemini-flash-latest")
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                 data=json.dumps(body).encode(),
                                 headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        res = json.loads(r.read())
    return "".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"])


def _call_claude(prompt, system, model, max_tokens=4000, cfg=None):
    if not os.environ.get("ANTHROPIC_API_KEY"):
        if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
            return _call_claude_cli(prompt, system)
        if os.environ.get("GEMINI_API_KEY"):
            return _call_gemini(prompt, system, cfg)
    import anthropic  # pip install anthropic
    from . import costs
    root = (cfg or {}).get("_root")
    if root:
        costs.guard(root, cfg, "anthropic")
    client = anthropic.Anthropic()
    msg = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                                 messages=[{"role": "user", "content": prompt}])
    if root:
        costs.record_anthropic(root, cfg, model, msg.usage)
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def _extract_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def llm_town_story(cfg, theme, recent_titles, strategy=None, idea=None):
    sc = cfg["story"]
    lengths = dict(min_words=sc.get("min_words", 230), max_words=sc.get("max_words", 340),
                   min_lines=sc.get("min_lines", 24), max_lines=sc.get("max_lines", 36))
    system = format_town.PROMPT.format(theme=theme, theme_hint=format_town.THEME_HINT.get(theme, ""), **lengths)
    allowed = (f"THEME={theme}\nCREATURES={list(CREATURES)}\nLOCATIONS={town.KINDS}\nTIMES={format_town.TIMES_ALLOWED}\n"
               f"SHOTS={SHOTS}\nACTIONS={ACTIONS}\nEMOTIONS={EMOTIONS}\nSFX={SFX}\nCUES={CUES}")
    avoid = "\n".join(f"- {t}" for t in recent_titles[-40:]) or "- (none yet)"
    seed_idea = f"Build the episode on this researched premise: {idea['premise']}\n" if idea and idea.get("premise") else ""
    prompt = (f"Write one new episode.\n{seed_idea}\nDo NOT reuse the premise of any of these earlier videos:\n{avoid}\n\n"
              f"{_strategy_hint(strategy)}\n\n{allowed}\n\n{format_town.SCHEMA.replace('THEME', theme)}")
    raw = _call_claude(prompt, system, sc.get("model", "claude-sonnet-5-5"), max_tokens=8000, cfg=cfg)
    st = _extract_json(raw)
    st["source"] = "claude"
    st["format"] = "in_this_town"
    st.setdefault("theme", theme)
    return st


def llm_story(cfg, category, hook_style, recent_titles, strategy=None):
    sc = cfg["story"]
    lengths = dict(min_words=sc.get("min_words", 105), max_words=sc.get("max_words", 150),
                   min_lines=sc.get("min_lines", 10), max_lines=sc.get("max_lines", 16),
                   min_sec=sc.get("min_seconds", 35), max_sec=sc.get("max_seconds", 55))
    system = SYSTEM_PROMPT.format(**lengths)
    allowed = (f"CATEGORIES={CATEGORIES}\nHOOK_STYLES={HOOK_STYLES}\nMOODS={MOODS}\nLOCATIONS={LOCATIONS}\n"
               f"SHOTS={SHOTS}\nACTIONS={ACTIONS}\nEMOTIONS={EMOTIONS}\nMARKS={MARKS}\nSFX={SFX}\nCUES={CUES}")
    avoid = "\n".join(f"- {t}" for t in recent_titles[-40:]) or "- (none yet)"
    prompt = (f"Write one new story.\nCategory: {category}\nHook style: {hook_style}\n\n"
              f"Do NOT reuse the premise of any of these earlier videos:\n{avoid}\n\n"
              f"{_strategy_hint(strategy)}\n\n{allowed}\n\n{SCHEMA_HINT}")
    raw = _call_claude(prompt, system, sc.get("model", "claude-sonnet-5-5"), cfg=cfg)
    story = _extract_json(raw)
    story["source"] = "claude"
    return story


# ------------------------------------------------------------------ validation
EMO_SYN = {"furious": "angry", "mad": "angry", "annoyed": "angry", "surprised": "shock", "shocked": "shock",
           "crying": "cry", "worried": "nervous", "embarrassed": "nervous", "anxious": "nervous", "excited": "happy",
           "proud": "smug", "terrified": "scared", "afraid": "scared", "upset": "sad", "hurt": "sad",
           "jealous": "angry", "giddy": "love", "amused": "laugh", "joy": "happy", "calm": "neutral"}
ACT_SYN = {"yell": "angry", "shout": "angry", "scream": "shock", "gasp": "shock", "slap": "push", "punch": "fight",
           "walk_away": "walk_out", "leave": "walk_out", "exit": "walk_out", "enter": "walk_in", "arrive": "walk_in",
           "stand": "idle", "cheer": "celebrate", "text": "phone", "call": "phone", "hide": "sneak", "sob": "cry",
           "giggle": "laugh", "stomp": "angry", "nod": "talk", "explain": "talk", "whisper": "talk", "storm_off": "run_away"}


def _syn(value, allowed, syn, default):
    v = str(value or "").lower().strip().replace(" ", "_")
    if v in allowed:
        return v
    return syn.get(v, default)

def normalize(story):
    """Make any story (LLM or offline) safe for the renderer: fill defaults, clamp enums."""
    is_town = story.get("format") == "in_this_town"
    if is_town:
        story["theme"] = story.get("theme") if story.get("theme") in THEMES else "desert_kingdom"
    chars = story.get("characters") or []
    ids = []
    for i, c in enumerate(chars):
        c["id"] = str(c.get("id") or ("me" if i == 0 else f"c{i}"))
        c["name"] = str(c.get("name") or f"Kid{i}")
        c["gender"] = "m" if str(c.get("gender", "f")).lower().startswith("m") else "f"
        c["role"] = str(c.get("role", ""))
        if c.get("creature") or "creature" in c["role"].lower() or "monster" in c["role"].lower():
            c["creature"] = c.get("creature") if c.get("creature") in CREATURES else THEMES.get(story.get("theme"), THEMES["desert_kingdom"])["creature"]
        ids.append(c["id"])
    if "me" not in ids:
        if chars:
            chars[0]["id"] = "me"; ids[0] = "me"
        else:
            chars.append({"id": "me", "name": "Lily", "gender": "f", "role": "narrator"}); ids.append("me")
    story["characters"] = chars
    story["category"] = story.get("category") if story.get("category") in CATEGORIES else "plot_twist"
    story["hook_style"] = story.get("hook_style") if story.get("hook_style") in HOOK_STYLES else "shock_statement"
    story["mood"] = story.get("mood") if story.get("mood") in MOODS else "drama"
    lines = []
    for ln in story.get("lines", []):
        text = str(ln.get("text", "")).strip()
        if not text:
            continue
        actors = []
        seen = set()
        for a in (ln.get("actors") or [])[:3]:
            aid = a.get("id")
            if aid not in ids or aid in seen:
                continue
            seen.add(aid)
            actors.append({"id": aid,
                           "action": _syn(a.get("action"), ACTIONS, ACT_SYN, "idle"),
                           "emotion": _syn(a.get("emotion"), EMOTIONS, EMO_SYN, "neutral"),
                           "mark": a.get("mark") if a.get("mark") in MARKS else None})
        loc = town.resolve_kind(ln.get("location")) if is_town else resolve(ln.get("location"))
        if not actors and not (is_town and (loc == "town_aerial" or ln.get("shot") == "aerial")):
            actors = [{"id": "me", "action": "talk", "emotion": "neutral", "mark": "center"}]
        if actors:
            _auto_marks(actors)
        focus = ln.get("focus") if ln.get("focus") in [a["id"] for a in actors] else (actors[0]["id"] if actors else "me")
        speaker = ln.get("speaker", "narrator")
        if speaker not in ids:
            speaker = "narrator"
        sp_actor = next((a for a in actors if a["id"] == (speaker if speaker != "narrator" else "me")), actors[0] if actors else None)
        emo = sp_actor["emotion"] if sp_actor else "neutral"
        try:
            intensity = float(ln.get("intensity"))
        except (TypeError, ValueError):
            intensity = 0.9 if ln.get("twist") else {"shock": 0.75, "angry": 0.65, "cry": 0.7, "laugh": 0.65, "scared": 0.6}.get(emo, 0.4)
        cue = ln.get("cue") if ln.get("cue") in CUES else None
        if cue is None:  # offline stories: a cue only on strong moments, not every line
            cue = DEFAULT_CUE.get(emo, "none") if (ln.get("twist") or intensity >= 0.7) else "none"
        extra = {}
        if is_town:
            extra["time"] = ln.get("time") if ln.get("time") in format_town.TIMES_ALLOWED else "night"
        for k in ("chapter_title", "chapter_no"):
            if ln.get(k):
                extra[k] = ln[k]
        lines.append({**extra, "text": text, "speaker": speaker, "location": loc,
                      "delivery": str(ln.get("delivery") or DEFAULT_DELIVERY.get(emo, "casual, like telling a friend"))[:80],
                      "cue": cue, "intensity": max(0.0, min(1.0, intensity)),
                      "shot": ln.get("shot") if ln.get("shot") in SHOTS else "medium", "focus": focus,
                      "actors": actors, "sfx": ln.get("sfx") if ln.get("sfx") in SFX else "none",
                      "twist": bool(ln.get("twist"))})
    if not lines:
        raise ValueError("story has no lines")
    story["lines"] = lines
    story["title"] = str(story.get("title") or lines[0]["text"])[:80]
    story.setdefault("caption", lines[-1]["text"])
    tags = [re.sub(r"[^A-Za-z0-9_]", "", str(h)) for h in story.get("hashtags", [])]
    story["hashtags"] = [t for t in tags if t][:8]
    return story


def _auto_marks(actors):
    n = len(actors)
    default = {1: ["center"], 2: ["left", "right"], 3: ["left", "center", "right"]}[n]
    used = [a["mark"] for a in actors]
    if None in used or len(set(used)) < n:
        for a, m in zip(actors, default):
            a["mark"] = m


def word_count(story):
    return sum(len(l["text"].split()) for l in story["lines"])


def fingerprint(story):
    names = ",".join(sorted(c["name"] for c in story.get("characters", [])))
    base = story.get("template_id", "") + "|" + story["lines"][0]["text"].lower() + "|" + names
    return hashlib.sha1(base.encode()).hexdigest()[:12]


# ------------------------------------------------------------------ public API
def pick_targets(strategy, rng):
    """Choose category + hook style, weighted by what has performed best (with exploration)."""
    def weighted(options, weights):
        w = [max(0.05, float(weights.get(o, 1.0))) for o in options]
        return rng.choices(options, weights=w, k=1)[0]
    s = strategy or {}
    explore = rng.random() < s.get("explore_rate", 0.3)
    cat = rng.choice(CATEGORIES) if explore else weighted(CATEGORIES, s.get("category_weights", {}))
    hook = rng.choice(HOOK_STYLES) if explore else weighted(HOOK_STYLES, s.get("hook_weights", {}))
    return cat, hook


def pick_theme(cfg, history, strategy, rng):
    allowed = cfg.get("format_options", {}).get("themes") or list(THEMES)
    recent = [h.get("theme") for h in history[-4:]]
    fresh = [t for t in allowed if t not in recent] or allowed
    w = (strategy or {}).get("theme_weights", {})
    return rng.choices(fresh, weights=[max(0.05, float(w.get(t, 1.0))) for t in fresh], k=1)[0]


def generate_town(cfg, history, strategy, rng, log, idea=None):
    theme = idea["theme"] if idea and idea.get("theme") in THEMES else pick_theme(cfg, history, strategy, rng)
    recent = [h["title"] for h in history]
    used_fps = {h.get("fingerprint") for h in history}
    if cfg["story"].get("engine", "auto") in ("auto", "claude") and text_engine_available():
        for attempt in range(3):
            try:
                st = normalize(llm_town_story(cfg, theme, recent, strategy, idea))
                if word_count(st) < cfg["story"].get("min_words", 230) * 0.7:
                    log(f"  story too short ({word_count(st)} words), retrying"); continue
                st["fingerprint"] = fingerprint(st)
                return st
            except Exception as e:
                from .costs import BudgetExceeded
                if isinstance(e, BudgetExceeded):
                    log(f"  {e}: using the free offline story bank"); break
                log(f"  Claude story attempt {attempt + 1} failed: {e}")
        log("  falling back to the offline story bank")
    else:
        log("  no story engine configured (ANTHROPIC_API_KEY / CLAUDE_CODE_OAUTH_TOKEN / GEMINI_API_KEY): using the offline templates")
    for _ in range(20):
        st = normalize(format_town.offline_story(seed=rng.random(), theme=theme))
        st["fingerprint"] = fingerprint(st)
        if st["fingerprint"] not in used_fps:
            break
        theme = rng.choice(list(THEMES))
    return st


def generate(cfg, history, strategy=None, seed=None, log=print, idea=None):
    rng = random.Random(seed if seed is not None else time.time_ns())
    if cfg.get("format", "classic") == "in_this_town":
        return generate_town(cfg, history, strategy, rng, log, idea)
    category, hook = pick_targets(strategy, rng)
    recent = [h["title"] for h in history]
    used_fps = {h.get("fingerprint") for h in history}
    use_llm = cfg["story"].get("engine", "auto") in ("auto", "claude") and text_engine_available()
    if use_llm:
        for attempt in range(3):
            try:
                st = normalize(llm_story(cfg, category, hook, recent, strategy))
                wc = word_count(st)
                if wc < cfg["story"].get("min_words", 105) * 0.75 or wc > cfg["story"].get("max_words", 150) * 1.3:
                    log(f"  story length {wc} words out of range, retrying")
                    continue
                if fingerprint(st) in used_fps:
                    continue
                st["fingerprint"] = fingerprint(st)
                return st
            except Exception as e:  # network, quota, bad JSON ...
                log(f"  Claude story attempt {attempt + 1} failed: {e}")
        if cfg["story"].get("engine") == "claude":
            raise RuntimeError("Claude story generation failed 3 times")
        log("  falling back to the offline story bank")
    elif cfg["story"].get("engine", "auto") == "auto":
        log("  ANTHROPIC_API_KEY not set: using the offline story bank (limited variety)")
    # offline: avoid recently used templates, rotate names
    recent_templates = [h.get("template_id") for h in history[-6:]]
    for _ in range(12):
        st = normalize(storybank.offline_story(seed=rng.random(), avoid_ids=recent_templates, prefer_category=category))
        fp = fingerprint(st)
        if fp not in used_fps:
            break
    st["fingerprint"] = fp
    return st
