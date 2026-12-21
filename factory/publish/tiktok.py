"""TikTok via the official Content Posting API.

Default mode "inbox": the video is uploaded to your TikTok inbox/drafts and you tap Post in the app
(about 10 seconds per video). This works for any developer app with the video.upload scope.
Mode "direct" posts straight to your profile, but TikTok only allows PUBLIC direct posts from apps that
passed its audit; unaudited apps can only post privately (SELF_ONLY).

Setup:
 1. https://developers.tiktok.com -> create an app -> add Login Kit + Content Posting API.
 2. Scopes: user.info.basic, video.upload (inbox), video.publish (direct), video.list (stats).
 3. Add a redirect URI (e.g. https://localhost/callback) and put in .env:
      TIKTOK_CLIENT_KEY=...  TIKTOK_CLIENT_SECRET=...  TIKTOK_REDIRECT_URI=https://localhost/callback
 4. python run.py auth tiktok   (open the link, approve, paste the URL you land on)
"""
import json
import os
import secrets
import time
import urllib.parse

from .http import request

API = "https://open.tiktokapis.com"


def _tok_path(root):
    return os.path.join(root, "secrets", "tiktok_token.json")


def auth(root):
    ck, cs, ru = os.environ["TIKTOK_CLIENT_KEY"], os.environ["TIKTOK_CLIENT_SECRET"], os.environ["TIKTOK_REDIRECT_URI"]
    state = secrets.token_urlsafe(8)
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": ck, "scope": "user.info.basic,video.upload,video.publish,video.list",
        "response_type": "code", "redirect_uri": ru, "state": state})
    print("Open this link, approve, then paste the full URL you are redirected to:\n" + url)
    back = input("> ").strip()
    code = urllib.parse.parse_qs(urllib.parse.urlparse(back).query)["code"][0]
    tok = request("POST", f"{API}/v2/oauth/token/", data={"client_key": ck, "client_secret": cs, "code": code,
                                                         "grant_type": "authorization_code", "redirect_uri": ru})
    _save(root, tok)
    print("TikTok authorised.")


def _save(root, tok):
    tok["obtained_at"] = time.time()
    os.makedirs(os.path.dirname(_tok_path(root)), exist_ok=True)
    with open(_tok_path(root), "w") as f:
        json.dump(tok, f)


def _token(root):
    p = _tok_path(root)
    if not os.path.exists(p):
        raise RuntimeError("TikTok not authorised yet: run `python run.py auth tiktok`")
    with open(p) as f:
        tok = json.load(f)
    if time.time() > tok["obtained_at"] + tok.get("expires_in", 86400) - 300:
        tok = request("POST", f"{API}/v2/oauth/token/", data={
            "client_key": os.environ["TIKTOK_CLIENT_KEY"], "client_secret": os.environ["TIKTOK_CLIENT_SECRET"],
            "grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        _save(root, tok)
    return tok["access_token"]


def upload(root, video_path, meta, tcfg):
    token = _token(root)
    H = {"Authorization": f"Bearer {token}"}
    size = os.path.getsize(video_path)
    chunk = size if size <= 64 * 1024 * 1024 else 10 * 1024 * 1024
    n_chunks = max(1, size // chunk)
    source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": n_chunks}
    mode = tcfg.get("mode", "inbox")
    if mode == "direct":
        info = request("POST", f"{API}/v2/post/publish/creator_info/query/", json_body={}, headers=H)["data"]
        privacy = tcfg.get("privacy", "SELF_ONLY")
        if privacy not in info.get("privacy_level_options", []):
            privacy = "SELF_ONLY"
        body = {"post_info": {"title": meta["tiktok"]["caption"], "privacy_level": privacy, "disable_duet": False,
                              "disable_comment": False, "disable_stitch": False, "video_cover_timestamp_ms": 1500},
                "source_info": source}
        init = request("POST", f"{API}/v2/post/publish/video/init/", json_body=body, headers=H)["data"]
    else:
        init = request("POST", f"{API}/v2/post/publish/inbox/video/init/", json_body={"source_info": source}, headers=H)["data"]
    with open(video_path, "rb") as f:
        for i in range(n_chunks):
            start = i * chunk
            end = size - 1 if i == n_chunks - 1 else start + chunk - 1
            f.seek(start)
            part = f.read(end - start + 1)
            request("PUT", init["upload_url"], data=part, headers={
                "Content-Type": "video/mp4", "Content-Length": str(len(part)), "Content-Range": f"bytes {start}-{end}/{size}"})
    status = "uploaded_to_inbox" if mode != "direct" else "posted"
    return {"remote_id": init["publish_id"], "url": "", "status": status}


def publish_status(root, publish_id):
    token = _token(root)
    return request("POST", f"{API}/v2/post/publish/status/fetch/", json_body={"publish_id": publish_id},
                   headers={"Authorization": f"Bearer {token}"}).get("data", {})


def recent_videos(root, max_count=20):
    token = _token(root)
    r = request("POST", f"{API}/v2/video/list/", params={"fields": "id,title,create_time,view_count,like_count,comment_count,share_count"},
                json_body={"max_count": max_count}, headers={"Authorization": f"Bearer {token}"})
    return r.get("data", {}).get("videos", [])


def stats(root, video_ids):
    token = _token(root)
    r = request("POST", f"{API}/v2/video/query/", params={"fields": "id,view_count,like_count,comment_count,share_count"},
                json_body={"filters": {"video_ids": video_ids[:20]}}, headers={"Authorization": f"Bearer {token}"})
    return {v["id"]: {"views": v.get("view_count"), "likes": v.get("like_count"), "comments": v.get("comment_count"),
                      "shares": v.get("share_count")} for v in r.get("data", {}).get("videos", [])}


class TikTokPublisher:
    def __init__(self, root, tcfg):
        self.root, self.cfg = root, tcfg

    def upload(self, video, meta, thumbnail=None, captions=None, publish_at=None):
        return upload(self.root, video, meta, self.cfg)

    def verify(self, remote_id):
        st = publish_status(self.root, remote_id).get("status", "")
        return "failed" if st == "FAILED" else ("ok" if st in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX") else "processing")

    def find_existing(self, title):
        return None
