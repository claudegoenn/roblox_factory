"""Common publisher interface + error classes used by the orchestrator.

Every publisher implements:
  upload(video, meta, thumbnail, captions, publish_at) -> {"remote_id", "url", "status"}   status: published|scheduled
  verify(remote_id) -> "ok" | "processing" | "failed"
  find_existing(title) -> remote_id or None          (duplicate prevention after a crash)
"""
import json
import os
import random
import shutil
import time


class QuotaError(RuntimeError):
    """Rate limit / daily quota: retry later, don't count as a hard failure."""


class AuthError(RuntimeError):
    """Token revoked / expired beyond refresh: needs the owner once."""


class DryRunPublisher:
    """Pretends to publish: copies files to data/dryrun/<platform>/ and keeps a fake 'channel' index.

    FACTORY_DRYRUN_FAIL=0.3 makes 30% of uploads fail (to test retries); FACTORY_DRYRUN_CRASH=1 kills the process
    right after a 'successful' upload but before the database is updated (to test duplicate prevention).
    """

    def __init__(self, root, platform):
        self.platform = platform
        self.dir = os.path.join(root, "data", "dryrun", platform)
        os.makedirs(self.dir, exist_ok=True)
        self.index = os.path.join(self.dir, "channel.json")

    def _load(self):
        return json.load(open(self.index)) if os.path.exists(self.index) else []

    def upload(self, video, meta, thumbnail=None, captions=None, publish_at=None):
        if random.random() < float(os.environ.get("FACTORY_DRYRUN_FAIL", 0)):
            raise RuntimeError("simulated network error")
        rid = f"{self.platform[:2]}_{int(time.time() * 1000) % 10**9}"
        shutil.copy(video, os.path.join(self.dir, rid + ".mp4"))
        title = meta["youtube"]["title"] if self.platform == "youtube" else meta["instagram"]["caption"].split("\n")[0]
        items = self._load()
        items.append({"id": rid, "title": title, "publish_at": publish_at, "ts": time.time()})
        json.dump(items, open(self.index, "w"), indent=1)
        if os.environ.get("FACTORY_DRYRUN_CRASH") == "1":
            os._exit(17)  # simulate a power cut right after the upload finished
        return {"remote_id": rid, "url": f"dryrun://{self.platform}/{rid}", "status": "scheduled" if publish_at else "published"}

    def verify(self, remote_id):
        return "ok" if any(i["id"] == remote_id for i in self._load()) else "failed"

    def find_existing(self, title):
        for i in self._load():
            if i["title"].strip().lower() == (title or "").strip().lower():
                return i["id"]
        return None


def get(root, cfg, platform):
    if cfg["publishing"].get("mode", "dry_run") != "live":
        return DryRunPublisher(root, platform)
    if platform == "youtube":
        from .youtube import YouTubePublisher
        return YouTubePublisher(root, cfg["publishing"].get("youtube", {}))
    if platform == "instagram":
        from .instagram import InstagramPublisher
        return InstagramPublisher(cfg["publishing"].get("instagram", {}))
    if platform == "tiktok":
        from .tiktok import TikTokPublisher
        return TikTokPublisher(root, cfg["publishing"].get("tiktok", {}))
    raise ValueError(platform)


def title_for(platform, meta):
    return meta["youtube"]["title"] if platform == "youtube" else meta["instagram"]["caption"].split("\n")[0]
