"""Automated quality control. A video that fails any hard check is never published."""
import json
import os
import re
import subprocess


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,size",
                          "-of", "json", path], capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "ffprobe failed")
    return json.loads(out.stdout)


def _ffmpeg_filter(path, af=None, vf=None, ss=None, t=None):
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    if ss is not None:
        cmd += ["-ss", str(ss)]
    cmd += ["-i", path]
    if t is not None:
        cmd += ["-t", str(t)]
    if af:
        cmd += ["-af", af, "-vn"]
    if vf:
        cmd += ["-vf", vf, "-an"]
    cmd += ["-f", "null", "-"]
    return subprocess.run(cmd, capture_output=True, text=True).stderr


def check(video_dir, kind, cfg):
    """Return (ok, problems, info). kind = 'short' or 'long'."""
    q = cfg.get("qc", {})
    spec = q.get(kind, {})
    problems, info = [], {}
    path = os.path.join(video_dir, "video.mp4")
    if not os.path.exists(path) or os.path.getsize(path) < 100_000:
        return False, ["video file missing or tiny"], info
    try:
        pr = _probe(path)
    except Exception as e:
        return False, [f"corrupt file: {e}"], info
    v = next((s for s in pr["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in pr["streams"] if s["codec_type"] == "audio"), None)
    dur = float(pr["format"].get("duration", 0))
    info.update(duration=dur, width=v and v["width"], height=v and v["height"], size_mb=round(int(pr["format"]["size"]) / 1e6, 1))
    if not v or v.get("codec_name") != "h264":
        problems.append("video stream missing or not H.264")
    if not a or a.get("codec_name") != "aac":
        problems.append("audio stream missing or not AAC")
    want = spec.get("resolution", [1080, 1920] if kind == "short" else [1920, 1080])
    if v and [v["width"], v["height"]] != list(want):
        problems.append(f"resolution {v['width']}x{v['height']} != {want[0]}x{want[1]}")
    lo, hi = spec.get("duration", [20, 180] if kind == "short" else [600, 1500])
    if not lo <= dur <= hi:
        problems.append(f"duration {dur:.0f}s outside {lo}-{hi}s")
    # audio level
    vd = _ffmpeg_filter(path, af="volumedetect")
    m = re.search(r"mean_volume: (-?[\d.]+) dB", vd)
    mean = float(m.group(1)) if m else -99
    info["mean_volume_db"] = mean
    if mean < q.get("min_mean_volume_db", -32):
        problems.append(f"audio too quiet / silent (mean {mean} dB)")
    mx = re.search(r"max_volume: (-?[\d.]+) dB", vd)
    if mx and float(mx.group(1)) > -0.05:
        info["clipping_warning"] = True
    # black frames (sampled on long videos to save time)
    black_total, longest = 0.0, 0.0
    segs = [(None, None)] if dur < 240 else [(dur * k / 8, 20) for k in range(8)]
    for ss, t in segs:
        out = _ffmpeg_filter(path, vf="blackdetect=d=0.5:pix_th=0.06", ss=ss, t=t)
        for bd in re.findall(r"black_duration:([\d.]+)", out):
            black_total += float(bd); longest = max(longest, float(bd))
    info["black_seconds"] = round(black_total, 2)
    if longest > q.get("max_black_seconds", 1.0):
        problems.append(f"black screen for {longest:.1f}s")
    # long silences inside the video (missing narration)
    sd = _ffmpeg_filter(path, af="silencedetect=n=-45dB:d=4")
    sil = [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", sd)]
    if sil and max(sil) > q.get("max_silence_seconds", 4.5):
        problems.append(f"{max(sil):.1f}s of silence")
    # metadata + script consistency
    try:
        meta = json.load(open(os.path.join(video_dir, "metadata.json")))
        title = meta["youtube"]["title"]
        if not title.strip() or len(title) > 100:
            problems.append("bad title")
        if not meta["youtube"]["description"].strip():
            problems.append("empty description")
        script = json.load(open(os.path.join(video_dir, "script.json")))
        n_lines = len(script["story"]["lines"])
        if n_lines < spec.get("min_lines", 8):
            problems.append(f"only {n_lines} scenes")
        tl = script["timeline"]
        if abs(tl[-1]["end"] - dur) > 2.5:
            problems.append(f"timeline ({tl[-1]['end']:.1f}s) and video ({dur:.1f}s) out of sync")
        if script["story"].get("offline_test") and not q.get("allow_offline_test", False):
            problems.append("offline test story (needs ANTHROPIC_API_KEY for real long-form)")
    except Exception as e:
        problems.append(f"metadata/script unreadable: {e}")
    # subtitles: every caption must sit inside the video
    try:
        srt = open(os.path.join(video_dir, "captions.srt"), encoding="utf-8").read()
        ends = re.findall(r"--> (\d\d):(\d\d):(\d\d),(\d\d\d)", srt)
        if not ends:
            problems.append("no subtitles")
        else:
            h, mi, se, ms = map(int, ends[-1])
            last = h * 3600 + mi * 60 + se + ms / 1000
            if last > dur + 0.5:
                problems.append("subtitles run past the end of the video")
    except FileNotFoundError:
        problems.append("captions.srt missing")
    if kind == "long" and not os.path.exists(os.path.join(video_dir, "thumbnail.jpg")):
        problems.append("thumbnail missing")
    return (len(problems) == 0), problems, info
