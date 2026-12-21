"""Text-to-speech with word timings, behind one interface.

Backends (set tts.engine in config.yaml). The expressive ones follow each line's acting note
(delivery), non-verbal cue (gasp, laugh, sigh...) and emotional intensity:
  chatterbox  free, open source, most human of the free options; emotion-intensity control (GPU recommended)
  gemini      Gemini TTS: style prompts + inline <laugh>/<gasp> tags (GEMINI_API_KEY)
  elevenlabs  ElevenLabs v3: [whispers]/[laughs] audio tags, the most realistic paid option (ELEVENLABS_API_KEY)
Plain backends:
  edge        free Microsoft Edge neural voices via the `edge-tts` package (needs internet, no key)
  kokoro_onnx free, offline, natural (default; `pip install kokoro-onnx soundfile`; model ~350 MB auto-downloads once)
  kokoro      same voices via the PyTorch package (`pip install kokoro soundfile`)
  openai      paid, very natural + emotional delivery (OPENAI_API_KEY)
  elevenlabs  paid, most realistic (ELEVENLABS_API_KEY)
  espeak      robotic last-resort fallback (espeak-ng must be installed)
Every backend returns: wav path (44.1 kHz mono), duration in seconds, and word timings.
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import wave
import zlib

import numpy as np

SR = 44100

# emotion -> small prosody nudges (rate %, pitch Hz) used by edge / espeak
PROSODY = {
    "shock": (12, 6), "scared": (8, 4), "angry": (6, -2), "laugh": (8, 5), "happy": (6, 4),
    "sad": (-8, -4), "cry": (-6, -3), "smug": (-2, -2), "nervous": (8, 3), "love": (-2, 2),
}
# instructions for OpenAI's steerable voices
OPENAI_STYLE = {
    "shock": "shocked and breathless", "angry": "annoyed, intense", "sad": "quiet and hurt",
    "cry": "on the verge of tears", "laugh": "laughing, amused", "happy": "bright and upbeat",
    "smug": "smug and sassy", "scared": "tense whisper, scared", "nervous": "nervous, fast",
    "love": "soft and giddy",
}


def _ffmpeg_to_wav(src, dst, tempo=1.0):
    af = ["-af", f"atempo={tempo:.3f}"] if abs(tempo - 1.0) > 0.01 else []
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, *af, "-ac", "1", "-ar", str(SR), dst], check=True)


def wav_duration(path):
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


def read_wav(path):
    with wave.open(path) as w:
        n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        data = np.frombuffer(w.readframes(n), dtype=np.int16 if sw == 2 else np.int32).astype(np.float32)
    data /= 32768.0 if sw == 2 else 2147483648.0
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    return data, sr


def write_wav(path, data, sr=SR):
    data = np.clip(data, -1, 1)
    if data.ndim == 1:
        ch, frames = 1, data
    else:
        ch, frames = data.shape[1], data.reshape(-1)
    with wave.open(path, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((frames * 32767).astype(np.int16).tobytes())


def trim_silence(path, thresh=0.012, pad=0.04):
    """Cut leading/trailing silence so lines butt together tightly (fast pacing)."""
    d, sr = read_wav(path)
    idx = np.where(np.abs(d) > thresh)[0]
    if len(idx) == 0:
        return 0.0
    a = max(0, idx[0] - int(pad * sr))
    b = min(len(d), idx[-1] + int(pad * sr))
    write_wav(path, d[a:b], sr)
    return a / sr


def estimate_words(text, duration):
    """Spread words over the clip by length, with extra weight on punctuation pauses."""
    words = text.split()
    if not words:
        return []
    weights = []
    for w in words:
        k = len(re.sub(r"[^\w']", "", w)) + 2.5
        if re.search(r"[.!?]\W*$", w):
            k += 4
        elif re.search(r"[,;:]\W*$", w):
            k += 2
        weights.append(k)
    total = sum(weights)
    t, out = 0.0, []
    for w, k in zip(words, weights):
        d = duration * k / total
        out.append({"word": w, "start": round(t, 3), "end": round(t + d * 0.9, 3)})
        t += d
    return out


def clean_for_speech(text):
    t = text.replace("\u201c", "").replace("\u201d", "").replace('"', "")
    t = re.sub(r"\bRobux\b", "Robucks", t)
    return t


class TTS:
    def __init__(self, cfg, workdir):
        self.cfg = cfg["tts"]
        self.engine = self.cfg.get("engine", "edge")
        self.workdir = workdir
        os.makedirs(workdir, exist_ok=True)
        self._kokoro_pipe = None
        self._dead = set()  # engines that failed once this run are skipped

    # ------------------------------------------------------------ voices
    def voice_for(self, speaker, gender, role=""):
        vc = self.cfg.get("voices", {}).get("kokoro" if self.engine == "kokoro_onnx" else self.engine, {})
        if speaker == "narrator":
            return vc.get("narrator_f" if gender == "f" else "narrator_m")
        adult = any(k in (role or "").lower() for k in ("mom", "dad", "teacher", "principal", "parent", "grandma", "boss"))
        key = ("adult_" if adult else "") + ("f" if gender == "f" else "m")
        pool = vc.get(key) or vc.get("f" if gender == "f" else "m") or []
        if isinstance(pool, str):
            return pool
        return pool[zlib.crc32(speaker.encode()) % len(pool)] if pool else None

    # ------------------------------------------------------------ main entry
    def synth(self, idx, text, voice, emotion="neutral", direction=None):
        """Return dict(path, duration, words) for one line.

        direction: {"delivery": acting note, "cue": gasp|laugh|..., "intensity": 0-1}
        """
        self._dir = dict(direction or {})
        self._dir.setdefault("intensity", 0.4)
        out = os.path.join(self.workdir, f"line_{idx:02d}.wav")
        spoken = clean_for_speech(text)
        engines = [self.engine] + [e for e in self.cfg.get("fallbacks", ["espeak"]) if e != self.engine]
        engines = [e for e in engines if e not in self._dead] or engines
        last_err = None
        for eng in engines:
            try:
                words = getattr(self, f"_{eng}")(spoken, voice if eng == self.engine else None, emotion, out)
                lead = trim_silence(out)
                dur = wav_duration(out)
                if words:
                    words = [{"word": w["word"], "start": max(0.0, w["start"] - lead), "end": max(0.0, w["end"] - lead)} for w in words]
                    words = _realign(text, words, dur)
                else:
                    words = estimate_words(text, dur)
                if eng != self.engine:
                    print(f"    (voice fell back to {eng})")
                return {"path": out, "duration": dur, "words": words, "engine": eng}
            except Exception as e:  # try the next engine
                last_err = e
                self._dead.add(eng)
                print(f"    TTS engine '{eng}' failed: {e}")
        raise RuntimeError(f"all TTS engines failed: {last_err}")

    # ------------------------------------------------------------ backends
    def _edge(self, text, voice, emotion, out):
        import edge_tts  # pip install edge-tts
        voice = voice or "en-US-AvaNeural"
        r, p = PROSODY.get(emotion, (0, 0))
        base_rate = int(str(self.cfg.get("rate", "+10%")).replace("%", ""))
        rate = f"{base_rate + r:+d}%"
        pitch = f"{p:+d}Hz"
        mp3 = out.replace(".wav", ".mp3")
        words = []

        async def run():
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
            except TypeError:  # older edge-tts without the boundary argument
                comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
            with open(mp3, "wb") as f:
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        f.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        s = chunk["offset"] / 1e7
                        words.append({"word": chunk["text"], "start": s, "end": s + chunk["duration"] / 1e7})
        asyncio.run(run())
        _ffmpeg_to_wav(mp3, out)
        os.remove(mp3)
        return words

    def _kokoro_onnx(self, text, voice, emotion, out):
        from kokoro_onnx import Kokoro  # pip install kokoro-onnx soundfile
        if self._kokoro_pipe is None or self._kokoro_pipe[0] != "onnx":
            model, voices = ensure_kokoro_model(self.cfg.get("kokoro_model_dir", "models"))
            self._kokoro_pipe = ("onnx", Kokoro(model, voices))
        voice = voice or "af_heart"
        lang = "en-gb" if voice.startswith("b") else "en-us"
        speed = float(self.cfg.get("kokoro_speed", 1.12)) * (1 + PROSODY.get(emotion, (0, 0))[0] / 200.0)
        audio, sr = self._kokoro_pipe[1].create(text, voice=voice, speed=max(0.5, min(2.0, speed)), lang=lang)
        tmp = out.replace(".wav", "_k.wav")
        write_wav(tmp, np.asarray(audio, dtype=np.float32), sr)
        _ffmpeg_to_wav(tmp, out)
        os.remove(tmp)
        return []

    def _kokoro(self, text, voice, emotion, out):
        from kokoro import KPipeline  # pip install kokoro soundfile
        voice = voice or "af_heart"
        lang = voice[0]  # 'a' = American, 'b' = British
        if self._kokoro_pipe is None or self._kokoro_pipe[0] != lang:
            self._kokoro_pipe = (lang, KPipeline(lang_code=lang))
        speed = float(self.cfg.get("kokoro_speed", 1.12))
        chunks = [a for _, _, a in self._kokoro_pipe[1](text, voice=voice, speed=speed)]
        audio = np.concatenate([np.asarray(c, dtype=np.float32) for c in chunks])
        tmp = out.replace(".wav", "_24k.wav")
        write_wav(tmp, audio, 24000)
        _ffmpeg_to_wav(tmp, out)
        os.remove(tmp)
        return []

    def _openai(self, text, voice, emotion, out):
        import urllib.request
        key = os.environ["OPENAI_API_KEY"]
        body = {"model": self.cfg.get("openai_model", "gpt-4o-mini-tts"), "voice": voice or "coral", "input": text,
                "instructions": ("Teen telling a dramatic story to a friend, fast, natural, real emotion. Delivery: "
                                 + (self._dir.get("delivery") or OPENAI_STYLE.get(emotion, "casual, engaged"))
                                 + {"gasp": ". Start with a sharp gasp.", "laugh": ". Laugh a little first.", "sigh": ". Sigh first.",
                                    "scoff": ". Scoff first.", "sniff": ". Sniffle first.", "giggle": ". Giggle first."}.get(self._dir.get("cue"), "")),
                "response_format": "mp3"}
        req = urllib.request.Request("https://api.openai.com/v1/audio/speech", data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        mp3 = out.replace(".wav", ".mp3")
        with urllib.request.urlopen(req, timeout=120) as r, open(mp3, "wb") as f:
            f.write(r.read())
        _ffmpeg_to_wav(mp3, out, tempo=float(self.cfg.get("openai_tempo", 1.08)))
        os.remove(mp3)
        return []

    def _elevenlabs(self, text, voice, emotion, out):
        import base64
        import urllib.error
        import urllib.request
        key = os.environ["ELEVENLABS_API_KEY"]
        vid = voice or "21m00Tcm4TlvDq8ikWAM"
        model = self.cfg.get("elevenlabs_model", "eleven_v3")
        if model.startswith("eleven_v3") or model.startswith("eleven_v4"):
            text = el_tags(text, emotion, self._dir)  # v3+/v4 understand [whispers], [laughs] ...
        it = float(self._dir.get("intensity", 0.4))
        body = {"text": text, "model_id": model,
                "voice_settings": {"stability": 0.0 if it > 0.6 else 0.5, "similarity_boost": 0.8}}
        if not model.startswith("eleven_v3"):
            body["voice_settings"].update(stability=0.3, style=min(1.0, 0.2 + it * 0.6))
        H = {"xi-api-key": key, "Content-Type": "application/json"}
        mp3 = out.replace(".wav", ".mp3")
        words = []
        try:
            req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps",
                                         data=json.dumps(body).encode(), headers=H)
            with urllib.request.urlopen(req, timeout=180) as r:
                res = json.loads(r.read())
            with open(mp3, "wb") as f:
                f.write(base64.b64decode(res["audio_base64"]))
            al = res.get("alignment") or {}
            words = _chars_to_words(al.get("characters", []), al.get("character_start_times_seconds", []),
                                    al.get("character_end_times_seconds", []))
            words = [w for w in words if not (w["word"].startswith("[") and w["word"].endswith("]"))]
        except urllib.error.HTTPError as e:
            if e.code not in (400, 404, 422):
                raise
            req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=mp3_44100_128",
                                         data=json.dumps(body).encode(), headers=H)
            with urllib.request.urlopen(req, timeout=180) as r, open(mp3, "wb") as f:
                f.write(r.read())
        _ffmpeg_to_wav(mp3, out)
        os.remove(mp3)
        return words

    def _gemini(self, text, voice, emotion, out):
        import base64
        import urllib.error
        import urllib.request
        key = os.environ["GEMINI_API_KEY"]
        model = self.cfg.get("gemini_model", "gemini-3.8-flash-tts")
        style = (self._dir.get("delivery") or OPENAI_STYLE.get(emotion, "casual")) + \
            ". A teenager telling a dramatic story to a friend, natural and fast-paced, not a narrator voice."
        cue = {"gasp": "<gasp> ", "laugh": "<laugh> ", "sigh": "<sigh> ", "giggle": "<laugh> ",
               "scoff": "", "sniff": ""}.get(self._dir.get("cue"), "")
        spoken = cue + text
        voice = voice or "Leda"
        H = {"x-goog-api-key": key, "Content-Type": "application/json"}
        base = "https://generativelanguage.googleapis.com/v1beta"
        audio = None
        try:  # current Interactions API
            body = {"model": model,
                    "input": [{"type": "user_input", "content": [{"type": "text", "text": spoken,
                               "annotations": [{"type": "speech_metadata", "style": style}]}]}],
                    "response_format": {"type": "audio", "mime_type": "audio/wav", "sample_rate": 24000},
                    "generation_config": {"speech_config": [{"voice": voice}]}}
            req = urllib.request.Request(f"{base}/interactions", data=json.dumps(body).encode(), headers=H)
            with urllib.request.urlopen(req, timeout=180) as r:
                res = json.loads(r.read())
            for step in res.get("steps", []):
                for c in step.get("content", []):
                    if c.get("type") == "audio" and c.get("data"):
                        audio = ("wav", base64.b64decode(c["data"]))
            if audio is None and res.get("output_audio", {}).get("data"):
                audio = ("wav", base64.b64decode(res["output_audio"]["data"]))
        except urllib.error.HTTPError as e:
            if e.code not in (400, 404):
                raise
        if audio is None:  # older generateContent API (e.g. gemini-3.1-flash-tts-preview)
            m = self.cfg.get("gemini_legacy_model", "gemini-3.1-flash-tts-preview")
            body = {"contents": [{"parts": [{"text": f"Say this {style.rstrip('.')}: {spoken}"}]}],
                    "generationConfig": {"responseModalities": ["AUDIO"],
                                         "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
            req = urllib.request.Request(f"{base}/models/{m}:generateContent", data=json.dumps(body).encode(), headers=H)
            with urllib.request.urlopen(req, timeout=180) as r:
                res = json.loads(r.read())
            part = res["candidates"][0]["content"]["parts"][0]["inlineData"]
            audio = ("pcm", base64.b64decode(part["data"]))
        tmp = out.replace(".wav", "_g.wav")
        if audio[0] == "wav" and audio[1][:4] == b"RIFF":
            with open(tmp, "wb") as f:
                f.write(audio[1])
        else:
            write_wav(tmp, np.frombuffer(audio[1], dtype=np.int16).astype(np.float32) / 32768.0, 24000)
        _ffmpeg_to_wav(tmp, out, tempo=float(self.cfg.get("gemini_tempo", 1.0)))
        os.remove(tmp)
        return []

    def _chatterbox(self, text, voice, emotion, out):
        """Chatterbox (Resemble AI, MIT). Clones the timbre of a short reference clip and adds emotion.

        voice = a file in assets/voices/ (e.g. "girl1.wav"), or "kokoro:<voice>" to auto-make a reference
        clip with that Kokoro voice, or empty for Chatterbox's built-in voice.
        """
        import torch
        from chatterbox.tts import ChatterboxTTS  # pip install chatterbox-tts
        if getattr(self, "_cb", None) is None:
            dev = "cuda" if torch.cuda.is_available() else ("mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu")
            print(f"    loading Chatterbox on {dev} (first run downloads ~3 GB)...")
            self._cb = ChatterboxTTS.from_pretrained(device=dev)
        ref = self._reference_clip(voice)
        it = float(self._dir.get("intensity", 0.4))
        exaggeration = float(self.cfg.get("chatterbox_base_exaggeration", 0.4)) + 0.6 * it
        cfg_w = max(0.2, 0.5 - 0.3 * it)  # lower cfg keeps dramatic lines from rushing
        wav = self._cb.generate(text, audio_prompt_path=ref, exaggeration=min(1.2, exaggeration), cfg_weight=cfg_w)
        audio = wav.squeeze(0).detach().cpu().numpy().astype(np.float32)
        tmp = out.replace(".wav", "_cb.wav")
        write_wav(tmp, audio, self._cb.sr)
        _ffmpeg_to_wav(tmp, out, tempo=float(self.cfg.get("chatterbox_tempo", 1.06)))
        os.remove(tmp)
        return []

    def _reference_clip(self, voice):
        if not voice:
            return None
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        vdir = os.path.join(root, "assets", "voices")
        os.makedirs(vdir, exist_ok=True)
        if not voice.startswith("kokoro:"):
            p = voice if os.path.isabs(voice) else os.path.join(vdir, voice)
            return p if os.path.exists(p) else None
        kv = voice.split(":", 1)[1]
        p = os.path.join(vdir, f"_ref_{kv}.wav")
        if not os.path.exists(p):  # make a ~12 s neutral reference with Kokoro, once per voice
            ref_text = ("Okay so you will not believe what happened at school today. I walked in, and everyone just stopped "
                        "talking and stared at me. Honestly, I thought it was about my hair, but no. It was way worse than that.")
            saved = self._dir
            self._dir = {"intensity": 0.4}
            self._kokoro_onnx(ref_text, kv, "neutral", p)
            self._dir = saved
        return p

    def _espeak(self, text, voice, emotion, out):
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if not exe:
            raise RuntimeError("espeak-ng not installed")
        r, p = PROSODY.get(emotion, (0, 0))
        tmp = out.replace(".wav", "_es.wav")
        subprocess.run([exe, "-v", voice or "en-us+f3", "-s", str(int(175 * (1 + r / 100))), "-p", str(50 + p * 2),
                        "-w", tmp, text], check=True, capture_output=True)
        _ffmpeg_to_wav(tmp, out)
        os.remove(tmp)
        return []


EL_EMOTION_TAG = {"shock": "[shocked]", "angry": "[angry]", "sad": "[sad]", "cry": "[crying]", "laugh": "[laughing]",
                  "happy": "[happy]", "smug": "[sarcastic]", "scared": "[nervous]", "nervous": "[nervous]",
                  "love": "[softly]", "confused": "[confused]"}
EL_CUE_TAG = {"gasp": "[gasps]", "laugh": "[laughs]", "sigh": "[sighs]", "scoff": "[scoffs]", "sniff": "[sniffs]", "giggle": "[giggles]"}


def el_tags(text, emotion, direction):
    """Turn emotion/acting note/cue into ElevenLabs v3 audio tags (never shown in subtitles)."""
    d = (direction.get("delivery") or "").lower()
    lead = "[whispers]" if "whisper" in d else ("[shouting]" if "shout" in d else EL_EMOTION_TAG.get(emotion, ""))
    cue = EL_CUE_TAG.get(direction.get("cue"), "")
    return " ".join(t for t in (cue, lead, text) if t)


KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}


def ensure_kokoro_model(model_dir):
    """Download the Kokoro model files once (about 350 MB) into model_dir."""
    import urllib.request
    if not os.path.isabs(model_dir):
        model_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), model_dir)
    os.makedirs(model_dir, exist_ok=True)
    paths = []
    for name, url in KOKORO_FILES.items():
        p = os.path.join(model_dir, name)
        if not os.path.exists(p):
            print(f"    downloading voice model {name} (one time)...")
            urllib.request.urlretrieve(url, p + ".part")
            os.replace(p + ".part", p)
        paths.append(p)
    return paths


def _chars_to_words(chars, starts, ends):
    words, cur, s = [], "", None
    for ch, a, b in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append({"word": cur, "start": s, "end": prev_end})
            cur, s = "", None
        else:
            if s is None:
                s = a
            cur += ch
            prev_end = b
    if cur:
        words.append({"word": cur, "start": s, "end": prev_end})
    return words


def _realign(text, words, dur):
    """Map engine word timings back onto the original text tokens (keeps punctuation/quotes for subtitles)."""
    toks = text.split()
    if len(words) == len(toks):
        return [{"word": t, "start": w["start"], "end": min(dur, w["end"])} for t, w in zip(toks, words)]
    # counts differ (numbers, contractions...): fall back to proportional timing inside the engine's span
    span = (words[0]["start"], words[-1]["end"]) if words else (0.0, dur)
    est = estimate_words(text, max(0.1, span[1] - span[0]))
    return [{"word": e["word"], "start": e["start"] + span[0], "end": e["end"] + span[0]} for e in est]
