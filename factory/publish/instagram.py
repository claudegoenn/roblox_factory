"""Instagram Reels publishing + insights via the official Instagram Graph API.

Requirements (free):
 - An Instagram Professional account (Business or Creator) linked to a Facebook Page.
 - A Meta developer app with the Instagram Graph API product, permissions
   instagram_basic, instagram_content_publish, instagram_manage_insights, pages_show_list.
 - A long-lived access token and your Instagram user ID in .env:
     IG_ACCESS_TOKEN=...     IG_USER_ID=...
Uploads use the resumable upload endpoint, so no public video hosting is needed.
"""
import os
import time

from .http import request


def _cfg(icfg):
    token = os.environ.get("IG_ACCESS_TOKEN")
    uid = os.environ.get("IG_USER_ID")
    if not token or not uid:
        raise RuntimeError("IG_ACCESS_TOKEN and IG_USER_ID must be set in .env")
    ver = icfg.get("api_version", "v23.0")
    return token, uid, ver, f"https://graph.facebook.com/{ver}"


def upload(video_path, meta, icfg, publish=True):
    token, uid, ver, base = _cfg(icfg)
    size = os.path.getsize(video_path)
    c = request("POST", f"{base}/{uid}/media", data={
        "media_type": "REELS", "upload_type": "resumable", "caption": meta["instagram"]["caption"][:2200],
        "share_to_feed": "true" if icfg.get("share_to_feed", True) else "false", "access_token": token})
    cid = c["id"]
    with open(video_path, "rb") as f:
        request("POST", c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{ver}/{cid}", data=f.read(),
                headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})
    for _ in range(60):  # wait for Instagram to process the video (up to ~5 min)
        st = request("GET", f"{base}/{cid}", params={"fields": "status_code,status", "access_token": token})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram processing failed: {st}")
        time.sleep(5)
    else:
        raise RuntimeError("Instagram processing timed out")
    if not publish:
        return {"remote_id": cid, "url": "", "status": "container_ready"}
    pub = request("POST", f"{base}/{uid}/media_publish", data={"creation_id": cid, "access_token": token})
    mid = pub["id"]
    link = request("GET", f"{base}/{mid}", params={"fields": "permalink", "access_token": token}).get("permalink", "")
    return {"remote_id": mid, "url": link, "status": "published"}


def stats(media_ids, icfg):
    token, uid, ver, base = _cfg(icfg)
    out = {}
    for mid in media_ids:
        try:
            r = request("GET", f"{base}/{mid}/insights", params={
                "metric": "views,reach,likes,comments,shares,saved,ig_reels_avg_watch_time", "access_token": token})
            m = {d["name"]: d["values"][0]["value"] for d in r.get("data", [])}
            out[mid] = {"views": m.get("views"), "likes": m.get("likes"), "comments": m.get("comments"),
                        "shares": m.get("shares"), "saves": m.get("saved"),
                        "avg_view_sec": (m.get("ig_reels_avg_watch_time") or 0) / 1000.0}
        except Exception as e:
            out[mid] = {"error": str(e)}
    return out


class InstagramPublisher:
    def __init__(self, icfg):
        self.cfg = icfg

    @staticmethod
    def _classify(e):
        from .base import AuthError, QuotaError
        txt = str(e)
        if any(k in txt for k in ('"code":4,', '"code":17', '"code":32', '"code":613', "rate limit", "Application request limit")):
            return QuotaError(txt[:300])
        if any(k in txt for k in ('"code":190', "OAuthException", "IG_ACCESS_TOKEN")):
            return AuthError(txt[:300])
        return e

    def upload(self, video, meta, thumbnail=None, captions=None, publish_at=None):
        try:
            return upload(video, meta, self.cfg, publish=True)
        except Exception as e:
            raise self._classify(e)

    def verify(self, remote_id):
        token, uid, ver, base = _cfg(self.cfg)
        try:
            r = request("GET", f"{base}/{remote_id}", params={"fields": "id,permalink,media_type", "access_token": token})
        except Exception as e:
            raise self._classify(e)
        return "ok" if r.get("id") else "failed"

    def find_existing(self, first_line):
        token, uid, ver, base = _cfg(self.cfg)
        try:
            r = request("GET", f"{base}/{uid}/media", params={"fields": "id,caption,timestamp", "limit": 25, "access_token": token})
        except Exception as e:
            raise self._classify(e)
        for m in r.get("data", []):
            if (m.get("caption") or "").split("\n")[0].strip().lower() == first_line.strip().lower():
                return m["id"]
        return None
