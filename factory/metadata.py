"""Titles, descriptions, hashtags, SRT captions and thumbnails."""
import math
import os
import re
import subprocess

from .gfx import cairo


def hashtags(story, cfg):
    base = cfg["metadata"].get("base_hashtags", ["robloxstory", "roblox", "storytime", "shorts"])
    cat = {"school_drama": ["schooldrama"], "relationship_drama": ["relationshipdrama"], "cheating": ["drama"],
           "family": ["familydrama"], "friendship_betrayal": ["betrayal"], "rich_vs_poor": ["richvspoor"],
           "revenge": ["revenge"], "dark_secret": ["mystery"], "plot_twist": ["plottwist"], "funny": ["funny"],
           "cliffhanger": ["plottwist"]}.get(story["category"], [])
    tags, seen = [], set()
    for t in list(base) + cat + story.get("hashtags", []):
        t = re.sub(r"[^A-Za-z0-9_]", "", t).lower()
        if t and t not in seen:
            seen.add(t); tags.append(t)
    return tags[:10]


def _ts_short(sec):
    m, s_ = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s_:02d}" if h else f"{m}:{s_:02d}"


def build(story, cfg, timeline=None, kind="short"):
    tags = hashtags(story, cfg)
    if story.get("format") == "in_this_town":
        tags = list(dict.fromkeys(["inthistown"] + [t for t in tags if t not in ("robloxstory",)]))[:10]
    title = story["title"].strip()
    yt_title = title if len(title) <= 90 else title[:87] + "..."
    disc = cfg["metadata"].get("disclaimer", "Fictional story, animated with original blocky characters.")
    hook = story["lines"][0]["text"]
    if kind == "long":
        chapters = []
        if timeline:
            chapters.append(f"0:00 {story['lines'][0].get('chapter_title') or 'Intro'}")
            for sc in timeline[1:]:
                ln = story["lines"][sc["line"]]
                if ln.get("chapter_title"):
                    chapters.append(f"{_ts_short(sc['start'])} {ln['chapter_title']}")
        desc = (f"{hook}\n\n{story.get('caption', '')}\n\n" + ("Chapters\n" + "\n".join(chapters) + "\n\n" if len(chapters) >= 3 else "")
                + f"{disc}\n\n" + " ".join("#" + t for t in tags[:3]))
    else:
        desc = f"{story.get('caption', '')}\n\n{disc}\n\n#Shorts " + " ".join("#" + t for t in tags)
    ig_tags = list(dict.fromkeys(tags + ["reels", "animation", "storytelling", "mystery", "plottwist", "fyp"]))[:12]
    ig_caption = f"{hook}\n\n{story.get('caption', 'Would you have done the same?')} Comment what you would do!\n\n{disc}\n\n" + " ".join("#" + t for t in ig_tags)
    return {
        "title": title,
        "youtube": {"title": yt_title, "description": desc, "tags": tags},
        "instagram": {"caption": ig_caption[:2200]},
        "kind": kind,
        "tiktok": {"caption": (f"{title} " + " ".join("#" + t for t in tags))[:2150]},
        "hashtags": tags,
    }


def thumbnail_landscape(composer, story, timeline, out_jpg, cfg):
    """1280x720 YouTube thumbnail: dramatic frame + 3-5 big words on the left, no misleading claims."""
    # the twist moment, else the first reaction close-up of the hero
    cands = [i for i, sc in enumerate(timeline) if story["lines"][sc["line"]].get("twist") and story["lines"][sc["line"]]["actors"]]
    cands += [i for i, sc in enumerate(timeline) if any(a["emotion"] in ("shock", "scared") for a in story["lines"][sc["line"]]["actors"])]
    idx = cands[0] if cands else 0
    sc = timeline[idx]
    png = out_jpg.replace(".jpg", ".png")
    composer.render_still(sc["start"] + 0.6 * (sc["end"] - sc["start"]), png, scene=idx, overlays=False, shot="thumb_land", pose="idle")
    surf = cairo.ImageSurface.create_from_png(png)
    ctx = cairo.Context(surf)
    W, H = surf.get_width(), surf.get_height()
    g = cairo.LinearGradient(0, 0, W * 0.55, 0)
    g.add_color_stop_rgba(0, 0, 0, 0, 0.8); g.add_color_stop_rgba(1, 0, 0, 0, 0)
    ctx.set_source(g); ctx.rectangle(0, 0, W, H); ctx.fill()
    words = story.get("thumb_text") or " ".join(story["title"].replace("...", "").split()[:5])
    ctx.select_font_face(cfg["video"].get("word_font", "Fredoka"), cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    size = H * 0.16
    while True:  # shrink until it fits in 4 lines
        ctx.set_font_size(size)
        lines, cur = [], ""
        for w in words.upper().split():
            trial = (cur + " " + w).strip()
            if ctx.text_extents(trial)[4] < W * 0.44 or not cur:
                cur = trial
            else:
                lines.append(cur); cur = w
        lines.append(cur)
        if len(lines) <= 4 or size < H * 0.08:
            break
        size *= 0.88
    y = H * 0.5 - (len(lines) - 1) * size * 0.55 + size * 0.35
    for i, l in enumerate(lines[:4]):
        ctx.move_to(W * 0.05, y); ctx.text_path(l)
        ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(size * 0.16); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.stroke_preserve()
        ctx.set_source_rgb(*((0.91, 1.0, 0.23) if i == len(lines[:4]) - 1 else (1, 1, 1))); ctx.fill()
        y += size * 1.1
    surf.write_to_png(png)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf", "scale=1280:720", "-q:v", "3", out_jpg], check=True)
    os.remove(png)
    return out_jpg


def _ts(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


def write_srt(chunks, path):
    with open(path, "w", encoding="utf-8") as f:
        for i, c in enumerate(chunks, 1):
            f.write(f"{i}\n{_ts(c['start'])} --> {_ts(c['show_until'])}\n{' '.join(w['word'] for w in c['words'])}\n\n")
    return path


def thumbnail(composer, story, timeline, out_jpg, font="Montserrat"):
    """Pick the twist scene (else the hook), render it and stamp big title text on top."""
    idx = next((i for i, sc in enumerate(timeline) if story["lines"][sc["line"]].get("twist")), 0)
    sc = timeline[idx]
    t = sc["start"] + 0.75 * (sc["end"] - sc["start"])
    png = out_jpg.replace(".jpg", ".png")
    composer.render_still(t, png, scene=idx, overlays=False, shot="thumb")
    surf = cairo.ImageSurface.create_from_png(png)
    ctx = cairo.Context(surf)
    W, H = surf.get_width(), surf.get_height()
    g = cairo.LinearGradient(0, 0, 0, H * 0.45)
    g.add_color_stop_rgba(0, 0, 0, 0, 0.65); g.add_color_stop_rgba(1, 0, 0, 0, 0)
    ctx.set_source(g); ctx.rectangle(0, 0, W, H * 0.45); ctx.fill()
    ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    size = 118
    ctx.set_font_size(size)
    words, lines, cur = story["title"].upper().split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if ctx.text_extents(trial)[4] < W * 0.88 or not cur:
            cur = trial
        else:
            lines.append(cur); cur = w
    lines.append(cur)
    y = 260
    for i, l in enumerate(lines[:4]):
        ext = ctx.text_extents(l)
        ctx.move_to((W - ext[4]) / 2 - ext[0], y)
        ctx.text_path(l)
        ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(22); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.stroke_preserve()
        ctx.set_source_rgb(*((1, 0.88, 0.3) if i % 2 == 0 else (1, 1, 1))); ctx.fill()
        y += size * 1.12
    surf.write_to_png(png)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-q:v", "3", out_jpg], check=True)
    os.remove(png)
    return out_jpg
