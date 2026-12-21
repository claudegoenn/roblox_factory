"""Critical-failure notifications. Configure any of: ntfy (free phone push), Telegram bot, e-mail (SMTP).

.env:
  NTFY_TOPIC=my-secret-topic-name          (install the ntfy app and subscribe to the same topic)
  TELEGRAM_BOT_TOKEN=...  TELEGRAM_CHAT_ID=...
  SMTP_HOST=... SMTP_PORT=587 SMTP_USER=... SMTP_PASS=... ALERT_EMAIL=you@example.com
"""
import json
import os
import smtplib
import urllib.request
from email.message import EmailMessage


def send(title, message, priority="high", log=print):
    sent = []
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        try:
            req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=message.encode(),
                                         headers={"Title": title[:120], "Priority": priority})
            urllib.request.urlopen(req, timeout=20).read()
            sent.append("ntfy")
        except Exception as e:
            log(f"  ntfy failed: {e}")
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and chat:
        try:
            body = json.dumps({"chat_id": chat, "text": f"{title}\n\n{message}"[:4000]}).encode()
            req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=body,
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=20).read()
            sent.append("telegram")
        except Exception as e:
            log(f"  telegram failed: {e}")
    if os.environ.get("SMTP_HOST") and os.environ.get("ALERT_EMAIL"):
        try:
            m = EmailMessage()
            m["Subject"], m["From"], m["To"] = title, os.environ.get("SMTP_USER", "factory@localhost"), os.environ["ALERT_EMAIL"]
            m.set_content(message)
            with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", 587)), timeout=30) as s:
                s.starttls()
                if os.environ.get("SMTP_USER"):
                    s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
                s.send_message(m)
            sent.append("email")
        except Exception as e:
            log(f"  email failed: {e}")
    if not sent:
        log(f"  [alert, no channel configured] {title}: {message}")
    return sent
