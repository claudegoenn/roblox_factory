"""YouTube Shorts upload + stats via the official YouTube Data API v3 and YouTube Analytics API.

One-time setup (free):
 1. https://console.cloud.google.com -> new project -> enable "YouTube Data API v3" and "YouTube Analytics API".
 2. OAuth consent screen: External, add your Google account as a test user.
 3. Credentials -> Create OAuth client ID -> "Desktop app" -> download JSON as secrets/youtube_client_secret.json
 4. python run.py auth youtube   (opens a browser once; token saved to secrets/youtube_token.json)
A vertical video under 3 minutes is treated as a Short automatically.
Note: uploads from an unverified API project may be locked to private until Google audits the project
(see the README); scheduled posts always start as private.
"""
import os

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]


def _creds(root, interactive=False):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    tok = os.path.join(root, "secrets", "youtube_token.json")
    sec = os.path.join(root, "secrets", "youtube_client_secret.json")
    creds = Credentials.from_authorized_user_file(tok, SCOPES) if os.path.exists(tok) else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("YouTube not authorised yet: run `python run.py auth youtube`")
        if not os.path.exists(sec):
            raise RuntimeError(f"missing {sec} (see the setup steps at the top of factory/publish/youtube.py)")
        creds = InstalledAppFlow.from_client_secrets_file(sec, SCOPES).run_local_server(port=0)
    os.makedirs(os.path.dirname(tok), exist_ok=True)
    with open(tok, "w") as f:
        f.write(creds.to_json())
    return creds


def auth(root):
    _creds(root, interactive=True)
    print("YouTube authorised.")


def upload(root, video_path, meta, ycfg, publish_at=None, thumbnail=None, captions=None):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    if ycfg.get("made_for_kids") is None:
        raise RuntimeError("Set publishing.youtube.made_for_kids to true or false in config.yaml first (a legal choice only you can make).")
    yt = build("youtube", "v3", credentials=_creds(root))
    status = {"privacyStatus": ycfg.get("privacy", "private"), "selfDeclaredMadeForKids": bool(ycfg["made_for_kids"])}
    if publish_at:  # RFC3339 UTC, video must be private until then
        status.update(privacyStatus="private", publishAt=publish_at)
    body = {"snippet": {"title": meta["youtube"]["title"], "description": meta["youtube"]["description"],
                        "tags": meta["youtube"]["tags"], "categoryId": str(ycfg.get("category_id", "24"))},
            "status": status}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4"))
    resp = None
    while resp is None:
        _, resp = req.next_chunk(num_retries=6)  # built-in exponential backoff on 5xx/network errors
    vid = resp["id"]
    if thumbnail:
        try:  # custom thumbnails need a verified channel and are not shown on Shorts in every surface
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumbnail)).execute()
        except Exception as e:
            print(f"    (thumbnail not set: {e})")
    if captions:
        try:
            yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": "en", "name": "English", "isDraft": False}},
                                 media_body=MediaFileUpload(captions, mimetype="application/octet-stream")).execute()
        except Exception as e:  # needs youtube.force-ssl scope; optional
            print(f"    (captions not uploaded: {e})")
    return {"remote_id": vid, "url": f"https://youtube.com/shorts/{vid}", "status": status["privacyStatus"]}


def stats(root, video_ids, start_date="2020-01-01", end_date=None):
    """Return {video_id: {...metrics}} from the Data API + Analytics API."""
    import datetime as dt
    from googleapiclient.discovery import build
    creds = _creds(root)
    yt = build("youtube", "v3", credentials=creds)
    ya = build("youtubeAnalytics", "v2", credentials=creds)
    end_date = end_date or dt.date.today().isoformat()
    out = {}
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i:i + 50]
        res = yt.videos().list(part="statistics,contentDetails", id=",".join(batch)).execute()
        for it in res.get("items", []):
            s = it.get("statistics", {})
            out[it["id"]] = {"views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                             "comments": int(s.get("commentCount", 0))}
    for vid in video_ids:
        try:
            r = ya.reports().query(ids="channel==MINE", startDate=start_date, endDate=end_date,
                                   metrics="views,averageViewDuration,averageViewPercentage,shares,subscribersGained",
                                   filters=f"video=={vid}").execute()
            if r.get("rows"):
                v, avd, avp, sh, subs = r["rows"][0]
                out.setdefault(vid, {}).update(avg_view_sec=float(avd), avg_view_pct=float(avp), shares=int(sh), subs_gained=int(subs))
        except Exception as e:
            out.setdefault(vid, {})["error"] = str(e)
    return out


class YouTubePublisher:
    """Orchestrator-facing wrapper: quota/auth classification, verification and duplicate lookup."""

    def __init__(self, root, ycfg):
        self.root, self.cfg = root, ycfg

    def _yt(self):
        from googleapiclient.discovery import build
        return build("youtube", "v3", credentials=_creds(self.root), cache_discovery=False)

    @staticmethod
    def _classify(e):
        from .base import AuthError, QuotaError
        txt = str(e)
        if any(k in txt for k in ("quotaExceeded", "uploadLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded")):
            return QuotaError(txt[:300])
        if any(k in txt for k in ("invalid_grant", "unauthorized", "401", "not authorised")):
            return AuthError(txt[:300])
        return e

    def upload(self, video, meta, thumbnail=None, captions=None, publish_at=None):
        from .base import AuthError
        if self.cfg.get("made_for_kids") is None:
            raise AuthError("publishing.youtube.made_for_kids is not set in config.yaml (a legal choice only the owner can make)")
        try:
            return upload(self.root, video, meta, self.cfg, publish_at=publish_at, thumbnail=thumbnail, captions=captions)
        except Exception as e:
            raise self._classify(e)

    def verify(self, remote_id):
        try:
            r = self._yt().videos().list(part="status", id=remote_id).execute()
        except Exception as e:
            raise self._classify(e)
        if not r.get("items"):
            return "failed"
        st = r["items"][0]["status"]
        if st.get("uploadStatus") in ("rejected", "failed", "deleted"):
            return "failed"
        return "ok" if st.get("uploadStatus") in ("processed", "uploaded") else "processing"

    def find_existing(self, title):
        try:
            yt = self._yt()
            ch = yt.channels().list(part="contentDetails", mine=True).execute()
            pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
            items = yt.playlistItems().list(part="snippet", playlistId=pl, maxResults=50).execute().get("items", [])
        except Exception as e:
            raise self._classify(e)
        for it in items:
            if it["snippet"]["title"].strip().lower() == title.strip().lower():
                return it["snippet"]["resourceId"]["videoId"]
        return None
