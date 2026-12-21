# Story video factory (autonomous)

Produces and publishes, every day, with no manual steps once it is set up:

| Daily | Format | Where |
| --- | --- | --- |
| 3 Shorts | 1080x1920, 60-160 s "In this town..." mystery episodes | YouTube Shorts + the same files as Instagram Reels |
| 1 long-form | 1920x1080, 10-25 min chaptered saga with YouTube chapter timestamps + thumbnail | YouTube |

Pipeline per video: trend research → original story (Claude) → scenes → blocky 3D characters, themed towns, creatures,
camera moves → voices with acting direction → one-word subtitles / captions → music + SFX → H.264/AAC MP4 → thumbnail,
title, description, hashtags → quality control → scheduled upload → verification → stats → learning.

## No server? Run it free on GitHub Actions
`.github/workflows/daily-shorts.yml` runs `python run.py ci` three times a day on GitHub's free runners: one Short per
run, quality-checked, posted to YouTube + Instagram, history saved back to the repo. Stories can come from your Claude
subscription (`CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`), a free Gemini key (`GEMINI_API_KEY`) or the API.
German step-by-step guide: **ANLEITUNG_OHNE_SERVER.md**.

## How the autonomous mode works (server)

`scheduler.py` runs 24/7 on a server (Docker restarts it after crashes and reboots). Every few minutes it runs one cycle:

1. **Recover**: renders that were interrupted restart; uploads that were interrupted are *verified on the platform* before anything is re-sent, so a crash never creates a duplicate.
2. **Plan** (from 01:30 Berlin): today's 3 Shorts + 1 long-form are created as jobs in a persistent queue (`data/factory.db`). Planning is idempotent.
3. **Research** (once a day): Claude searches the web for what's trending in the niche (`research.niche` in config) and stores scored, original premises in a topic database. Each premise is used once.
4. **Produce**: one job at a time; Shorts first, the long-form after. Long videos render on all CPU cores in parallel.
5. **Quality control**: codec, resolution, duration, audio level, black frames, silences, subtitles inside the video, timeline sync, title/description present, thumbnail present, no offline test stories. A failed video is re-rendered (up to 3 tries) and is **never** published broken.
6. **Publish** on the calendar (Europe/Berlin): Shorts 11:30 / 16:30 / 20:00 on YouTube, 12:00 / 17:00 / 20:30 on Instagram; long-form 18:00. YouTube videos are uploaded up to a day ahead as private with `publishAt`, so YouTube flips them public on time even if the server is busy. Before every upload it checks the channel for the same title (duplicate prevention), then verifies processing afterwards.
7. **Errors**: network failures retry with backoff (5 min, 30 min, 2 h, 6 h); quota and rate limits wait an hour; expired logins pause that platform and send you an alert; one failed video never blocks the others.
8. **Nightly**: stats (views, watch time, retention, likes, comments, shares, subscribers), learning (which themes, hooks and lengths work), clean-up of videos older than 14 days, disk alert at 85 %.
9. **Dashboard** (`data/dashboard.html`, also served on port 8080 with a token): today's videos, published, upcoming, platform status, failures, costs, views, engagement, subscriber growth, API health, storage.

## Setup (one time, about an hour)

These steps need you once: they are logins and legal choices only the account owner can make.

### 1. Rent a server (needed so your PC can stay off)
Any Ubuntu VPS with **at least 4 vCPU and 8 GB RAM** (8 vCPU recommended: a 20-minute episode renders in roughly 25-45 min). Prices rose across the market in 2026; compare current offers (Hetzner, Netcup, OVH, Contabo, DigitalOcean). No GPU needed.

### 2. Install
```
scp -r roblox_factory root@SERVER_IP:/opt/
ssh root@SERVER_IP 'bash /opt/roblox_factory/deploy/setup_vps.sh'
```
It installs Docker, sets the Berlin timezone, a firewall, swap, starts the factory and prints your dashboard link. It starts in **dry-run mode**: everything runs, uploads are simulated into `data/dryrun/`.

### 3. Keys (`/opt/roblox_factory/.env`)
- `ANTHROPIC_API_KEY`: stories, long-form scripts, research. Required for real long-form and for variety.
- `NTFY_TOPIC` (free phone push via the ntfy app) and/or Telegram/e-mail settings: failure alerts.

### 4. YouTube
1. console.cloud.google.com → new project → enable **YouTube Data API v3** and **YouTube Analytics API**.
2. OAuth consent screen: External. **Set the publishing status to "In production"**; in "Testing" Google expires the login every 7 days and the automation would stop weekly.
3. Credentials → OAuth client ID → *Desktop app* → save as `secrets/youtube_client_secret.json`.
4. On your own computer (needs a browser, once): `pip install -r requirements.txt && python run.py auth youtube`, then copy `secrets/youtube_token.json` to the server's `secrets/` folder. It refreshes itself from then on.
5. Unverified API projects can only upload **private** videos. Apply for Google's free API audit (the form asks how you use the API; this system is a single-channel uploader). Until it's approved, videos upload and schedule correctly but stay private.
6. Quota: the default 10,000 units/day covers the 4 daily uploads (1,600 each) plus checks. If you add more, request a quota increase.

### 5. Instagram
Instagram Professional account (Creator/Business) linked to a Facebook Page; a Meta developer app with `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`, `pages_show_list`. Use a **system-user token** from Meta Business Settings (it doesn't expire), and put `IG_ACCESS_TOKEN` and `IG_USER_ID` in `.env`.

### 6. Go live (config.yaml)
```yaml
publishing:
  mode: live
  auto_publish: true
  youtube:
    made_for_kids: false   # or true: your legal choice (COPPA). Uploads are refused until it's set.
```
That's the last thing you have to do. Check the dashboard the next morning.

## Costs
- **Claude** (stories, research, long-form): Sonnet 5.5 is $2 / $10 per million input/output tokens. Roughly $0.60-1.00 per day for 3 Shorts + one 20-min episode + research, i.e. about $20-30 / month.
- **Voice**: Kokoro (default) is free and runs on the server. ElevenLabs v3 / Gemini TTS sound more human and cost extra; set `tts.engine` and enter their price in `costs.prices.tts_per_1k_chars` so caps apply.
- **Music, SFX, rendering, editing**: free (generated / FFmpeg / built-in renderer).
- **Server**: your VPS price (enter it in `costs.hosting_usd_per_month` to see the total on the dashboard).
- **Caps**: `costs.daily_limit_usd` (default $3) and `monthly_limit_usd` ($60). When a cap is hit, paid calls stop and free fallbacks take over; nothing is ever bought for you.

## Everyday commands (optional, the server needs none of them)
| Command | What it does |
| --- | --- |
| `docker logs -f story-factory` | watch it work |
| `python run.py make` / `make --long` | make one Short / long-form by hand |
| `python run.py cycle` | one autonomous cycle |
| `python run.py research` | run trend research now |
| `python run.py publish latest -p youtube --confirm` | manual upload |
| `python run.py report` | performance table |

## Voices
`tts.engine`: `kokoro_onnx` (free, default), `chatterbox` (free, most human of the free ones, wants a GPU or patience), `gemini`, `elevenlabs` (paid, most human), `openai`, `edge`. Each line carries an acting note, a non-verbal cue and an intensity, which the expressive engines perform.

## Good to know
- **Platform rules.** Posting 4 auto-generated videos a day is what YouTube's "inauthentic / repetitious content" policy checks for monetisation. The factory varies themes, stories and structure and never reuses a premise, but monetisation is YouTube's call.
- **Kids watch this genre.** The prompts keep everything PG.
- **Original content.** Characters, creatures, towns, music and SFX are original or generated; the "In this town" format is a trend format, no one's characters are copied.
- **Fact-checking.** The episodes are fiction and are labelled as such; the research step only gathers trends, it doesn't put factual claims into videos.

## Project layout
```
scheduler.py          24/7 loop (Docker CMD)          run.py          manual commands
config.yaml           all settings                    docker-compose.yml, Dockerfile, deploy/
factory/
  daily.py            the autonomous cycle: queue, recovery, calendar, publishing, retries, cleanup
  research.py         trend research + topic database   qc.py       quality control
  costs.py            spend tracking + caps              notify.py   ntfy / Telegram / e-mail alerts
  dashboard.py        monitoring page                    longform.py 10-25 min chaptered episodes
  story.py, format_town.py, storybank.py   story engines
  town.py, themes.py, locations.py, avatar.py, renderer3d.py, compose.py   visuals + editing
  tts.py, audio.py    voices, music, SFX, mix           metadata.py titles, chapters, captions, thumbnails
  publish/            youtube.py, instagram.py, tiktok.py, base.py (dry-run + error classes)
```
