"""E-mail every finished Short (one mail per Short): video attached, caption + hashtags ready to copy for TikTok.

Needs these secrets (GitHub: Settings -> Secrets and variables -> Actions), or the same names in .env:
  SMTP_USER   your Gmail address
  SMTP_PASS   a Gmail *app password* (16 characters, Google Account -> Security -> 2-step verification -> App passwords)
  MAIL_TO     where to send (defaults to SMTP_USER)
"""
import os
import smtplib
import subprocess
from email.message import EmailMessage

MAX_ATTACH = 23 * 1024 * 1024   # Gmail's limit is 25 MB per mail


def _shrink(src, dst, target_bytes, dur):
    """Re-encode so the file fits into one mail (audio 96k, video bitrate from the budget)."""
    vbits = int(target_bytes * 8 / max(dur, 1) - 96_000)
    vbits = max(vbits, 400_000)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-c:v", "libx264", "-preset", "veryfast",
                    "-b:v", str(vbits), "-maxrate", str(int(vbits * 1.3)), "-bufsize", str(vbits * 2),
                    "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", dst], check=True)
    return dst


def build_body(meta, slot, total, fmt):
    yt = meta.get("youtube", {})
    tags = " ".join("#" + t.lstrip("#") for t in meta.get("hashtags", []))
    caption = (meta.get("tiktok", {}) or {}).get("caption") or f"{meta.get('title', '')} {tags}"
    return (f"Short {slot}/{total}  ({fmt})\n\n"
            f"TITLE\n{meta.get('title', '')}\n\n"
            f"TIKTOK CAPTION (copy & paste)\n{caption}\n\n"
            f"HASHTAGS\n{tags}\n\n"
            f"YOUTUBE DESCRIPTION\n{yt.get('description', '')}\n\n"
            f"INSTAGRAM CAPTION\n{(meta.get('instagram') or {}).get('caption', '')}\n")


def send_short(video_path, meta, slot=1, total=3, fmt="", duration=60.0, log=print):
    user, pw = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
    if not (user and pw):
        log("  email: SMTP_USER / SMTP_PASS not set, skipping"); return False
    to = os.environ.get("MAIL_TO") or user
    m = EmailMessage()
    m["Subject"] = f"[{slot}/{total}] {meta.get('title', 'New Short')}"
    m["From"], m["To"] = user, to
    m.set_content(build_body(meta, slot, total, fmt))
    path = video_path
    if os.path.getsize(path) > MAX_ATTACH:
        path = _shrink(video_path, video_path.replace(".mp4", "_mail.mp4"), MAX_ATTACH - 400_000, duration)
    with open(path, "rb") as f:
        m.add_attachment(f.read(), maintype="video", subtype="mp4", filename="short.mp4")
    host, port = os.environ.get("SMTP_HOST", "smtp.gmail.com"), int(os.environ.get("SMTP_PORT", 587))
    with smtplib.SMTP(host, port, timeout=60) as s:
        s.starttls()
        s.login(user, pw)
        s.send_message(m)
    log(f"  email: sent to {to}")
    return True
