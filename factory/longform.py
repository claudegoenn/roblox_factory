"""Long-form (10-25 min, 16:9) "In this town" sagas, written chapter by chapter.

1. outline: title, theme, cast, 6-9 chapters with one-paragraph summaries
2. each chapter: 35-60 lines in the same line schema as the Shorts, with the previous chapter's ending as context
The chapters are joined into one story; the first line of every chapter carries a chapter card.
"""
import json
import os

from . import costs, format_town, story as story_mod, town
from .themes import CREATURES, THEMES

OUTLINE_PROMPT = """You plan long-form (15-20 minute) episodes of an animated "In this town..." mystery series with blocky characters.
Audience includes young teens: PG only, suspense not gore. Original stories only; fiction, never claimed as true.
Town theme: {theme} ({hint}).
{idea}
Make a strong opening (the town's strange rule in the first line, starting "In this town,"), 6-9 chapters that each end on a
mini-cliffhanger, rising stakes, a mid-point reveal, a big twist about the narrator or their family in the last third,
and a satisfying ending that still teases the next episode. Avoid these earlier premises:
{avoid}
Return ONLY JSON:
{{"title": "max 70 chars", "theme": "{theme}", "mood": "suspense|mystery|epic",
  "characters": [{{"id": "me", "name": "...", "gender": "m|f", "role": "narrator"}},
                 {{"id": "...", "name": "...", "gender": "m|f", "role": "...", "creature": one of {creatures} only for creatures}}],
  "chapters": [{{"title": "2-5 words", "summary": "what happens, 2-4 sentences"}}]}}"""

CHAPTER_PROMPT = """Write chapter {n} of {total} of the episode below as narrated lines.
Episode: {title}
Theme: {theme}
Cast: {cast}
All chapter summaries: {summaries}
This chapter: "{ctitle}" - {csummary}
How the previous chapter ended: {prev}

Rules: first person kid narrator, natural spoken English, one sentence per line (max 16 words), {min_w}-{max_w} words in
this chapter, end on a hook into the next chapter (unless it is the last). Do not recap earlier chapters.
Lines use this schema (same as always):
{{"text", "speaker": "narrator" or character id for quoted dialogue, "location": one of {locations}, "time": one of {times},
 "shot": one of {shots}, "focus": id, "actors": [{{"id", "action": one of {actions}, "emotion": one of {emotions},
 "mark": "left|center|right"}}], "sfx": one of {sfx}, "delivery": "acting note", "cue": one of {cues},
 "intensity": 0-1, "twist": bool}}
Change shot or location every line; use closeups for reactions, aerial/outskirts for establishing shots.
Return ONLY JSON: {{"lines": [...]}}"""


def _ask(cfg, prompt, max_tokens, root):
    model = cfg["story"].get("model", "claude-sonnet-5-5")
    costs.guard(root, cfg, "anthropic")
    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
    costs.record_anthropic(root, cfg, model, msg.usage)
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return story_mod._extract_json(text)


def generate_long(cfg, history, strategy, rng, log, root, idea=None):
    theme = (idea or {}).get("theme") if (idea or {}).get("theme") in THEMES else story_mod.pick_theme(cfg, history, strategy, rng)
    sc = cfg["story"]
    if os.environ.get("ANTHROPIC_API_KEY") and sc.get("engine", "auto") in ("auto", "claude"):
        try:
            return _claude_long(cfg, history, theme, log, root, idea)
        except costs.BudgetExceeded as e:
            log(f"  budget limit reached ({e}); long-form skipped today")
            raise
        except Exception as e:
            log(f"  Claude long-form failed: {e}")
            if sc.get("engine") == "claude":
                raise
    log("  no ANTHROPIC_API_KEY: building a SHORT offline test saga (real 10-25 min episodes need Claude)")
    return _offline_long(theme, rng)


def _claude_long(cfg, history, theme, log, root, idea):
    sc = cfg["story"]
    avoid = "\n".join(f"- {h['title']}" for h in history[-60:]) or "- (none)"
    idea_txt = f"Use this researched idea as the premise: {idea['premise']}" if idea and idea.get("premise") else ""
    outline = _ask(cfg, OUTLINE_PROMPT.format(theme=theme, hint=format_town.THEME_HINT.get(theme, ""), idea=idea_txt,
                                              avoid=avoid, creatures=list(CREATURES)), 3000, root)
    chapters = outline.get("chapters") or []
    if len(chapters) < 4:
        raise ValueError("outline has too few chapters")
    total_words = sc.get("min_words", 2400), sc.get("max_words", 3600)
    per = (total_words[0] // len(chapters), total_words[1] // len(chapters))
    cast = json.dumps(outline.get("characters", []))
    summaries = " | ".join(f"{i + 1}. {c['title']}: {c['summary']}" for i, c in enumerate(chapters))
    lines, prev = [], "(this is the first chapter)"
    for i, ch in enumerate(chapters):
        log(f"    writing chapter {i + 1}/{len(chapters)}: {ch['title']}")
        res = _ask(cfg, CHAPTER_PROMPT.format(
            n=i + 1, total=len(chapters), title=outline.get("title"), theme=theme, cast=cast, summaries=summaries,
            ctitle=ch["title"], csummary=ch["summary"], prev=prev, min_w=per[0], max_w=per[1],
            locations=town.KINDS, times=format_town.TIMES_ALLOWED, shots=story_mod.SHOTS, actions=story_mod.ACTIONS,
            emotions=story_mod.EMOTIONS, sfx=story_mod.SFX, cues=story_mod.CUES), 9000, root)
        cl = res.get("lines") or []
        if not cl:
            raise ValueError(f"chapter {i + 1} came back empty")
        cl[0]["chapter_title"] = ch["title"]
        cl[0]["chapter_no"] = i + 1
        lines += cl
        prev = " ".join(l.get("text", "") for l in cl[-3:])
    st = {"format": "in_this_town", "theme": theme, "title": outline.get("title", "In this town"), "mood": outline.get("mood", "suspense"),
          "category": "plot_twist", "hook_style": "mystery", "characters": outline.get("characters", []), "lines": lines,
          "chapters": [c["title"] for c in chapters], "source": "claude", "kind": "long",
          "caption": outline.get("title", ""), "hashtags": ["inthistown", "story", "mystery", "animation"]}
    st = story_mod.normalize(st)
    st["fingerprint"] = story_mod.fingerprint(st)
    return st


def _offline_long(theme, rng):
    a = format_town.offline_story(seed=rng.random(), theme=theme)
    lines = []
    for n, tmpl in enumerate(("guardian", "forget")):
        fn = dict((t[0], t[1]) for t in format_town.TEMPLATES)[tmpl]
        cl = fn(theme, format_town.VOCAB[theme], a["characters"][1]["name"])
        cl[0]["chapter_title"] = ["The Rule", "The Truth"][n]
        cl[0]["chapter_no"] = n + 1
        lines += cl
    a.update(lines=lines, kind="long", title=f"The Secret of {theme.replace('_', ' ').title()} (Full Story)",
             template_id="town_long_offline", chapters=["The Rule", "The Truth"], offline_test=True)
    st = story_mod.normalize(a)
    st["fingerprint"] = story_mod.fingerprint(st) + str(rng.random())[:6]
    return st
