"""End-to-end production of one video: story -> voice -> mix -> render -> metadata."""
import datetime as dt
import json
import os
import re
import shutil
import time

from . import audio, metadata, story as story_mod
from .avatar import design_character, hero_design, creature_design, villager_design
from .compose import Composer
from .db import DB
from .tts import TTS, _ffmpeg_to_wav, wav_duration


def slugify(s, n=40):
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s.lower()).strip("_")
    return s[:n] or "video"


def load_strategy(root):
    p = os.path.join(root, "data", "strategy.json")
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return {}


def apply_format(cfg, kind="short"):
    """Merge formats.<name> (and formats.<name>_long for long-form) settings over the base config."""
    fmt = cfg.get("format", "classic")
    out = dict(cfg)
    for name in ([fmt, f"{fmt}_long"] if kind == "long" else [fmt]):
        over = (cfg.get("formats") or {}).get(name) or {}
        for k, v in over.items():
            out[k] = {**out.get(k, {}), **v} if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def install_fonts(root):
    """Copy bundled fonts to the user font folder on macOS/Linux (Windows: double-click the .ttf once)."""
    import glob
    import sys
    src = glob.glob(os.path.join(root, "assets", "fonts", "*.ttf"))
    if sys.platform == "darwin":
        dst = os.path.expanduser("~/Library/Fonts")
    elif sys.platform.startswith("linux"):
        dst = os.path.expanduser("~/.fonts")
    else:
        return
    os.makedirs(dst, exist_ok=True)
    new = False
    for f in src:
        t = os.path.join(dst, os.path.basename(f))
        if not os.path.exists(t):
            shutil.copy(f, t); new = True
    if new and sys.platform.startswith("linux"):
        os.system("fc-cache -f >/dev/null 2>&1")


def cast_designs(story, cfg):
    designs = {}
    if story.get("format") == "in_this_town":
        import random as _r
        theme = story.get("theme", "desert_kingdom")
        for c in story["characters"]:
            if c["id"] == "me":
                designs["me"] = hero_design(theme, c["gender"], c["name"])
            elif c.get("creature"):
                designs[c["id"]] = creature_design(c["creature"], c["name"])
            else:
                d = villager_design(theme, _r.Random(c["name"] + c.get("role", "")), c["name"], gender=c["gender"])
                if any(k in c.get("role", "").lower() for k in ("father", "dad", "elder", "king", "mother", "mom")):
                    d["shirt_detail"] = "belt"
                designs[c["id"]] = d
        return designs
    recurring = cfg.get("characters", {}).get("recurring_narrator", {})
    for c in story["characters"]:
        over = cfg.get("characters", {}).get("overrides", {}).get(c["name"], {})
        if c["id"] == "me" and recurring.get(c["gender"]):
            over = {**recurring[c["gender"]], **over}
        designs[c["id"]] = design_character(c["name"], c["gender"], c.get("role", ""), over)
    return designs


def make_video(cfg, root, seed=None, story=None, log=print, kind="short", idea=None, outdir=None):
    t0 = time.time()
    db = DB(os.path.join(root, "data", "factory.db"))
    history = db.history()
    strategy = load_strategy(root)
    cfg = apply_format(cfg, kind)
    cfg["_root"] = root
    install_fonts(root)
    cfg["_seed"] = seed if seed is not None else int(time.time())
    win = strategy.get("length_window")
    if win:  # learned: the length range that keeps viewers watching
        cfg["story"] = dict(cfg["story"], min_seconds=win[0], max_seconds=win[1],
                            min_words=int(win[0] * 2.7), max_words=int(win[1] * 2.6))

    # 1-3. story, script, scenes
    log("1/6 writing story")
    if story is None and kind == "long":
        import random as _random
        from .longform import generate_long
        story = generate_long(cfg, history, strategy, _random.Random(seed), log, root, idea=idea)
    st = story or story_mod.generate(cfg, history, strategy, seed=seed, log=log, idea=idea)
    st = story_mod.normalize(st)
    st["kind"] = kind
    stamp = dt.datetime.now()
    outdir = outdir or os.path.join(root, "output", stamp.strftime("%Y-%m-%d"), stamp.strftime("%H%M%S") + "_" + kind + "_" + slugify(st["title"]))
    work = os.path.join(outdir, "_work")
    os.makedirs(work, exist_ok=True)
    log(f"    \"{st['title']}\" [{st.get('theme', st['category'])} / {st['hook_style']} / {st.get('source')}] {len(st['lines'])} lines, {sum(len(l['text'].split()) for l in st['lines'])} words")

    # 4. characters
    designs = cast_designs(st, cfg)
    chars = {c["id"]: c for c in st["characters"]}

    # 6. voice
    log("2/6 voicing lines")
    tts = TTS(cfg, os.path.join(work, "voice"))
    narr_gender = chars["me"]["gender"]
    clips = []
    for i, ln in enumerate(st["lines"]):
        spk = ln["speaker"]
        if spk == "narrator":
            voice = tts.voice_for("narrator", narr_gender)
            emo_actor = next((a for a in ln["actors"] if a["id"] == "me"), ln["actors"][0] if ln["actors"] else {"emotion": "neutral"})
        else:
            voice = tts.voice_for(spk, chars[spk]["gender"], chars[spk].get("role", ""))
            emo_actor = next((a for a in ln["actors"] if a["id"] == spk), ln["actors"][0] if ln["actors"] else {"emotion": "neutral"})
        clips.append(tts.synth(i, ln["text"], voice, emo_actor["emotion"], direction=ln))
        from . import costs as _costs
        _costs.record_tts(root, cfg, clips[-1]["engine"], len(ln["text"]))

    # timeline (fast pacing: tiny gaps, a beat of air after twists)
    pace = cfg["video"]
    gap = float(pace.get("line_gap", 0.12))
    lead, tail = 0.25, 1.0
    raw_total = lead + sum(c["duration"] + gap for c in clips) + tail
    max_s = float(cfg["story"].get("max_seconds", 58))
    if raw_total > max_s:  # speed narration up a little to stay under the limit
        tempo = min(1.3, (raw_total - lead - tail) / (max_s - lead - tail))
        log(f"    {raw_total:.1f}s is too long: speeding voice x{tempo:.2f}")
        for c in clips:
            tmp = c["path"].replace(".wav", "_t.wav")
            _ffmpeg_to_wav(c["path"], tmp, tempo=tempo)
            os.replace(tmp, c["path"])
            c["duration"] = wav_duration(c["path"])
            c["words"] = [{"word": w["word"], "start": w["start"] / tempo, "end": w["end"] / tempo} for w in c["words"]]

    timeline, words_abs, voice_clips, sfx_events = [], [], [], []
    t = lead
    prev_loc = None
    for i, (ln, c) in enumerate(zip(st["lines"], clips)):
        start = t
        extra = 0.35 if ln.get("twist") else 0.0
        end = start + c["duration"] + gap + extra
        timeline.append({"line": i, "start": start if i else 0.0, "end": end, "speech_start": start, "speech_end": start + c["duration"]})
        words_abs.append([{"word": w["word"], "start": w["start"] + start, "end": w["end"] + start} for w in c["words"]])
        voice_clips.append((start, c["path"]))
        sfx = ln.get("sfx", "none")
        if sfx not in (None, "none"):
            sfx_events.append((max(0.0, start - (0.05 if sfx == "boom" else 0.2)), sfx))
        elif prev_loc and ln["location"] != prev_loc:
            sfx_events.append((max(0.0, start - 0.25), "whoosh"))
        prev_loc = ln["location"]
        t = end
    total = t + tail
    timeline[-1]["end"] = total

    # 7. mix
    log("3/6 mixing music + sound effects")
    mix_path = os.path.join(work, "mix.wav")
    audio.mix(voice_clips, total, sfx_events, st["mood"], os.path.join(root, "assets"), mix_path, cfg["audio"], seed=cfg["_seed"])

    # 5 + 8. animate + edit + export
    log(f"4/6 animating + editing {total:.1f}s video")
    comp = Composer(cfg, st, designs, timeline, words_abs, os.path.join(root, "assets"))
    video_path = os.path.join(outdir, "video.mp4")
    comp.render_video(mix_path, video_path, total, log=log)

    # 10. metadata, captions, thumbnail
    log("5/6 title, description, hashtags, thumbnail")
    meta = metadata.build(st, cfg, timeline=timeline, kind=kind)
    metadata.write_srt(comp.chunks, os.path.join(outdir, "captions.srt"))
    if comp.W > comp.H:
        metadata.thumbnail_landscape(comp, st, timeline, os.path.join(outdir, "thumbnail.jpg"), cfg)
    else:
        metadata.thumbnail(comp, st, timeline, os.path.join(outdir, "thumbnail.jpg"), font=cfg["video"].get("font", "Montserrat"))
    meta.update(duration=round(total, 2), created=stamp.isoformat(timespec="seconds"),
                tts_engines=sorted({c["engine"] for c in clips}), story_source=st.get("source"))
    with open(os.path.join(outdir, "metadata.json"), "w") as f:
        json.dump(meta, f, indent=2)
    with open(os.path.join(outdir, "script.json"), "w") as f:
        json.dump({"story": st, "designs": designs, "timeline": timeline}, f, indent=2)

    log("6/6 filing")
    vid = db.add_video(st, os.path.abspath(outdir), total)
    with open(os.path.join(outdir, "video_id.txt"), "w") as f:
        f.write(str(vid))
    if not cfg.get("keep_work_files", False):
        shutil.rmtree(work, ignore_errors=True)
    log(f"done in {time.time() - t0:.0f}s -> {outdir}")
    return {"dir": outdir, "video": video_path, "id": vid, "title": st["title"], "duration": total, "kind": kind,
            "offline_test": bool(st.get("offline_test"))}
