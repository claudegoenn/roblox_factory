# 3 Shorts pro Tag – ohne Server, ohne dass dein PC an sein muss

Das Projekt läuft auf **GitHub Actions**: GitHub stellt dir kostenlos Cloud-Rechner zur Verfügung, die dein Projekt
3× am Tag automatisch starten (11:30, 16:30, 20:00 Uhr deutscher Winterzeit, im Sommer jeweils eine Stunde später).
Jeder Lauf baut einen Short, prüft ihn und postet ihn auf YouTube und Instagram.

Kosten: **0 €** für GitHub (ein privates Repository hat 2.000 kostenlose Minuten im Monat, du brauchst etwa 300–450)
und **0 €** für die Geschichten, wenn du dein Claude-Abo oder den kostenlosen Gemini-Zugang nutzt.

Einrichtung: einmalig ca. 45–60 Minuten. Danach musst du nichts mehr tun.

---

## Schritt 1: GitHub-Konto und Projekt hochladen (10 Min.)
1. Kostenloses Konto auf **github.com** anlegen.
2. Oben rechts **+ → New repository** → Name z. B. `story-factory` → **Private** auswählen → *Create repository*.
3. Projekt hochladen: am einfachsten mit der App **GitHub Desktop** (desktop.github.com): Repository klonen,
   den Inhalt des Ordners `roblox_factory` hineinkopieren, *Commit* → *Push*.
   (Wichtig: der versteckte Ordner `.github` muss mit hochgeladen werden, darin steckt der Zeitplan.)

## Schritt 2: Wer schreibt die Geschichten? (5 Min.) – eine Möglichkeit reicht
**A) Dein Claude-Abo (Pro oder Max)**
1. Auf deinem PC Node.js installieren (nodejs.org), dann im Terminal: `npm install -g @anthropic-ai/claude-code`
2. `claude setup-token` ausführen, im Browser mit deinem Claude-Konto bestätigen.
3. Der angezeigte Token kommt in Schritt 5 als `CLAUDE_CODE_OAUTH_TOKEN` ins Repository.
   Das läuft über dein Abo-Kontingent, es entstehen keine Extrakosten.

**B) Google Gemini (kostenlos)**
1. **aistudio.google.com** → *Get API key* → Schlüssel erstellen.
2. Kommt in Schritt 5 als `GEMINI_API_KEY` ins Repository.

Ohne A oder B nutzt das System nur 16 eingebaute Geschichten, die sich schnell wiederholen.

## Schritt 3: YouTube verbinden (20 Min., einmalig)
1. **console.cloud.google.com** → neues Projekt → *APIs & Dienste* → **YouTube Data API v3** aktivieren.
2. *OAuth-Zustimmungsbildschirm*: Extern, deine E-Mail als Testnutzer, dann Status auf **„In Produktion"** setzen
   (sonst läuft die Anmeldung nach 7 Tagen ab).
3. *Anmeldedaten → OAuth-Client-ID → Desktop-App* → JSON herunterladen, als `secrets/youtube_client_secret.json`
   in deinen lokalen Projektordner legen.
4. Auf deinem PC (einmalig, braucht Python von python.org):
   `pip install -r requirements.txt` und dann `python run.py auth youtube` → im Browser anmelden.
5. Jetzt liegt `secrets/youtube_token.json` im Ordner. Den **kompletten Inhalt** dieser Datei brauchst du in Schritt 5.

## Schritt 4: Instagram verbinden (20 Min., einmalig)
Instagram-Konto auf **Creator** oder **Business** umstellen und mit einer Facebook-Seite verknüpfen.
In den **Meta Business-Einstellungen** einen *System-User* anlegen und einen Token mit den Rechten
`instagram_basic`, `instagram_content_publish`, `pages_show_list` erzeugen (läuft nicht ab).
Du brauchst den Token und deine Instagram-Konto-ID.

## Schritt 5: Schlüssel im Repository speichern (5 Min.)
Im Repository: **Settings → Secrets and variables → Actions → New repository secret**. Lege an:

| Name | Inhalt |
| --- | --- |
| `CLAUDE_CODE_OAUTH_TOKEN` **oder** `GEMINI_API_KEY` | aus Schritt 2 |
| `YOUTUBE_TOKEN_JSON` | kompletter Inhalt von `secrets/youtube_token.json` |
| `IG_ACCESS_TOKEN` | Instagram-Token |
| `IG_USER_ID` | Instagram-Konto-ID |
| `NTFY_TOPIC` (optional) | Push-Nachricht aufs Handy bei Fehlern (App „ntfy", geheimer Kanalname) |

Secrets sind verschlüsselt, niemand außer GitHub-Actions-Läufen kann sie lesen.

## Schritt 6: Scharf schalten (2 Min.)
Im Repository die Datei `config.yaml` öffnen → Stift-Symbol → ändern:
```yaml
publishing:
  mode: live                 # statt dry_run
  youtube:
    made_for_kids: false     # oder true – deine rechtliche Entscheidung (COPPA)
```
*Commit changes*.

## Schritt 7: Testlauf
Reiter **Actions** → *I understand… enable* → **daily-shorts** → **Run workflow**.
Nach ca. 5 Minuten ist der erste Short auf YouTube und Instagram. Ab jetzt läuft es jeden Tag von selbst.

Wenn ein Lauf fehlschlägt, schickt dir GitHub automatisch eine E-Mail.

---

### Gut zu wissen
- **YouTube „privat"**: Bis Google dein API-Projekt geprüft hat (kostenlos, ein paar Wochen, Antrag in der Google
  Cloud Console unter „YouTube API Services – Audit"), bleiben hochgeladene Videos privat.
- **Zeiten**: GitHub startet geplante Läufe manchmal ein paar Minuten später.
- **Stimme**: kostenlos (Kokoro). Menschlichere Stimmen (ElevenLabs/Gemini TTS) gehen auch, kosten aber extra.
