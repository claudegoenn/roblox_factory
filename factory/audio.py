"""Background music, sound effects and the final audio mix.

Music and SFX are synthesised procedurally, so they are copyright-free and every video
gets a slightly different track. Drop your own royalty-free files into assets/music/<mood>/
or assets/sfx/<name>.wav and they are used instead.
"""
import glob
import os
import random
import subprocess

import numpy as np

from .tts import SR, read_wav, write_wav

NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}

MOOD_SPEC = {
    # bpm, root, scale, progression (scale degrees), drums
    "drama": (92, "A", "minor", [0, 5, 2, 6], True),
    "suspense": (78, "D", "minor", [0, 0, 5, 4], False),
    "comedy": (118, "F", "major", [0, 3, 4, 0], True),
    "sad": (70, "E", "minor", [0, 5, 3, 4], False),
    "wholesome": (100, "G", "major", [0, 4, 5, 3], True),
    "mystery": (84, "C", "minor", [0, 5, 3, 4], False),
    "epic": (96, "D", "minor", [0, 5, 2, 6], True),
}
SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10], "major": [0, 2, 4, 5, 7, 9, 11]}


def _freq(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _env(n, a=0.01, d=0.3, sr=SR):
    t = np.arange(n) / sr
    e = np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-t / max(d, 1e-4))
    return e.astype(np.float32)


def _tone(f, n, harmonics=(1.0, 0.5, 0.25), sr=SR, detune=0.0):
    t = np.arange(n) / sr
    s = np.zeros(n, np.float32)
    for k, amp in enumerate(harmonics, start=1):
        s += amp * np.sin(2 * np.pi * f * k * (1 + detune * k) * t).astype(np.float32)
    return s


def synth_music(duration, mood="drama", seed=0):
    bpm, root, scale, prog, drums = MOOD_SPEC.get(mood, MOOD_SPEC["drama"])
    rng = random.Random(seed)
    bpm *= rng.uniform(0.96, 1.04)
    beat = 60.0 / bpm
    n_total = int((duration + 1.0) * SR)
    out = np.zeros(n_total, np.float32)
    sc = SCALES[scale]
    base = 57 + NOTE[root] - 9  # around A3
    bar = beat * 4
    n_bars = int(duration / bar) + 2
    arp_pattern = rng.choice([[0, 2, 4, 2], [0, 4, 2, 4], [0, 2, 4, 6], [4, 2, 0, 2]])
    for b in range(n_bars):
        deg = prog[b % len(prog)]
        chord = [base + sc[(deg + i) % 7] + 12 * ((deg + i) // 7) for i in (0, 2, 4)]
        start = int(b * bar * SR)
        n_bar = int(bar * SR)
        if start >= n_total:
            break
        seg = slice(start, min(n_total, start + n_bar))
        L = seg.stop - seg.start
        # pad: soft detuned chord with slow attack
        pad = np.zeros(L, np.float32)
        for m in chord:
            pad += _tone(_freq(m), L, (1.0, 0.3, 0.12), detune=0.002) + _tone(_freq(m), L, (0.6,), detune=-0.003)
        att = np.minimum(1.0, np.arange(L) / (0.4 * SR)).astype(np.float32)
        rel = np.minimum(1.0, (L - np.arange(L)) / (0.3 * SR)).astype(np.float32)
        out[seg] += pad * att * rel * 0.045
        # bass on beats 1 and 3
        for k in (0, 2):
            s = start + int(k * beat * SR)
            n = int(beat * 1.8 * SR)
            if s >= n_total:
                continue
            n = min(n, n_total - s)
            out[s:s + n] += _tone(_freq(chord[0] - 12), n, (1.0, 0.4)) * _env(n, 0.01, 0.5) * 0.16
        # arpeggio eighth notes
        for k in range(8):
            s = start + int(k * beat / 2 * SR)
            n = int(beat * 0.9 * SR)
            if s >= n_total:
                continue
            n = min(n, n_total - s)
            idx = arp_pattern[k % 4]
            m = base + 12 + sc[(deg + idx) % 7] + 12 * ((deg + idx) // 7)
            out[s:s + n] += _tone(_freq(m), n, (1.0, 0.25, 0.08)) * _env(n, 0.004, 0.18) * 0.055
        if drums:
            for k in range(4):
                s = start + int(k * beat * SR)
                if s >= n_total:
                    continue
                if k in (0, 2):  # kick
                    n = min(int(0.25 * SR), n_total - s)
                    t = np.arange(n) / SR
                    kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-t * 30)) * t) * np.exp(-t * 14)
                    out[s:s + n] += kick.astype(np.float32) * 0.30
                else:  # snare-ish clap
                    n = min(int(0.18 * SR), n_total - s)
                    noise = np.random.default_rng(seed + b * 7 + k).standard_normal(n).astype(np.float32)
                    out[s:s + n] += noise * _env(n, 0.002, 0.06) * 0.07
                for h in (0.5,):  # off-beat hat
                    hs = s + int(h * beat * SR)
                    n = min(int(0.05 * SR), n_total - hs)
                    if n > 0:
                        noise = np.random.default_rng(seed + b * 13 + k).standard_normal(n).astype(np.float32)
                        hp = noise - np.concatenate([[0], noise[:-1]])
                        out[hs:hs + n] += hp * _env(n, 0.001, 0.02) * 0.035
    out = out[: int(duration * SR)]
    peak = np.max(np.abs(out)) or 1.0
    return out / peak * 0.8


def synth_sfx(name, seed=0):
    rng = np.random.default_rng(seed)
    if name == "boom":  # deep cinematic hit
        n = int(1.4 * SR); t = np.arange(n) / SR
        s = np.sin(2 * np.pi * (38 + 70 * np.exp(-t * 7)) * t) * np.exp(-t * 2.6)
        s += rng.standard_normal(n) * np.exp(-t * 25) * 0.3
        return (np.tanh(s * 1.6) * 0.9).astype(np.float32)
    if name == "whoosh":
        n = int(0.55 * SR); t = np.arange(n) / SR
        noise = rng.standard_normal(n)
        env = np.sin(np.pi * t / t[-1]) ** 2
        # crude band-pass sweep with a moving one-pole filter
        out = np.zeros(n); y = 0.0
        for i in range(0, n):
            a = 0.02 + 0.25 * (i / n)
            y += a * (noise[i] - y)
            out[i] = y
        return (out * env * 2.2).astype(np.float32)
    if name == "ding":
        n = int(1.0 * SR); t = np.arange(n) / SR
        s = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((1318.5, 1.0), (2637, 0.35), (3951, 0.15)))
        return (s * np.exp(-t * 5) * 0.35).astype(np.float32)
    if name == "pop":
        n = int(0.12 * SR); t = np.arange(n) / SR
        return (np.sin(2 * np.pi * (500 + 900 * t / t[-1]) * t) * np.exp(-t * 40) * 0.4).astype(np.float32)
    if name == "gasp":  # breathy rising noise
        n = int(0.6 * SR); t = np.arange(n) / SR
        noise = rng.standard_normal(n)
        hp = noise - np.concatenate([[0], noise[:-1]]) * 0.6
        env = np.minimum(1, t / 0.08) * np.exp(-t * 4)
        return (hp * env * 0.18).astype(np.float32)
    if name == "record_scratch":
        n = int(0.5 * SR); t = np.arange(n) / SR
        f = 300 + 600 * np.abs(np.sin(2 * np.pi * 4 * t))
        s = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.2 + rng.standard_normal(n) * 0.15
        return (s * np.exp(-t * 4)).astype(np.float32)
    return np.zeros(1, np.float32)


def load_sfx(name, assets_dir, seed=0):
    custom = glob.glob(os.path.join(assets_dir, "sfx", f"{name}.*"))
    if custom:
        tmp = os.path.join(assets_dir, "sfx", f".cache_{name}.wav")
        if not os.path.exists(tmp):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", custom[0], "-ac", "1", "-ar", str(SR), tmp], check=True)
        return read_wav(tmp)[0]
    return synth_sfx(name, seed)


def load_music(duration, mood, assets_dir, seed=0):
    files = sorted(glob.glob(os.path.join(assets_dir, "music", mood, "*"))) + sorted(glob.glob(os.path.join(assets_dir, "music", "*.mp3")))
    files = [f for f in files if os.path.isfile(f)]
    if files:
        src = random.Random(seed).choice(files)
        tmp = os.path.join(assets_dir, "music", ".cache_track.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src, "-t", f"{duration + 1:.2f}",
                        "-ac", "1", "-ar", str(SR), tmp], check=True)
        m = read_wav(tmp)[0]
        return m[: int(duration * SR)] / (np.max(np.abs(m)) or 1) * 0.8
    return synth_music(duration, mood, seed)


def mix(voice_clips, total_dur, sfx_events, mood, assets_dir, out_path, cfg, seed=0):
    """voice_clips: [(start_sec, wav_path)], sfx_events: [(time_sec, name)]."""
    n = int(total_dur * SR) + 1
    voice = np.zeros(n, np.float32)
    for start, path in voice_clips:
        d, _ = read_wav(path)
        s = int(start * SR)
        e = min(n, s + len(d))
        voice[s:e] += d[: e - s]
    # loudness-normalise the voice
    rms = np.sqrt(np.mean(voice[np.abs(voice) > 0.01] ** 2)) if np.any(np.abs(voice) > 0.01) else 0.1
    voice *= 0.16 / max(rms, 1e-4)
    voice = np.tanh(voice * 1.2) / 1.2  # gentle limiter

    mvol = float(cfg.get("music_volume", 0.22))
    music = load_music(total_dur, mood, assets_dir, seed)[:n]
    music = np.pad(music, (0, n - len(music)))
    # sidechain ducking: music dips while someone talks
    env = np.abs(voice)
    k = int(0.15 * SR)
    env = np.convolve(env, np.ones(k) / k, mode="same")
    duck = 1.0 - float(cfg.get("ducking", 0.55)) * np.clip(env / 0.05, 0, 1)
    fade = np.minimum(1.0, np.arange(n) / (0.5 * SR)) * np.minimum(1.0, (n - np.arange(n)) / (1.0 * SR))
    music = music * mvol * duck * fade

    fx = np.zeros(n, np.float32)
    svol = float(cfg.get("sfx_volume", 0.5))
    for i, (t, name) in enumerate(sfx_events):
        if name in (None, "none"):
            continue
        s = load_sfx(name, assets_dir, seed + i)
        a = int(max(0, t) * SR)
        e = min(n, a + len(s))
        fx[a:e] += s[: e - a] * svol

    mixdown = voice + music + fx
    peak = np.max(np.abs(mixdown)) or 1.0
    if peak > 0.98:
        mixdown = mixdown / peak * 0.98
    stereo = np.stack([mixdown, mixdown], axis=1)
    write_wav(out_path, stereo, SR)
    return out_path
