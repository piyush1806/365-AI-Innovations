"""Optional YouTube Data API v3 comment fetch (your own key, env only).

commentThreads.list costs 1 quota unit/page (max 100 threads/page) against a
default 10,000 units/day — see Google's quota calculator. No key is bundled.
"""
from __future__ import annotations
import json, os, urllib.parse, urllib.request
from .models import Comment

class YouTubeError(RuntimeError):
    pass

def fetch_comments(video_id: str, max_pages: int = 5, api_key: str | None = None,
                   opener=urllib.request.urlopen) -> list[Comment]:
    key = api_key or os.environ.get("YOUTUBE_API_KEY", "")
    if not key:
        raise YouTubeError("set YOUTUBE_API_KEY (your own Google Cloud key) or use a comment export file")
    out: list[Comment] = []; page_token = ""
    for _ in range(max(1, max_pages)):
        params = {"part": "snippet,replies", "videoId": video_id, "maxResults": 100,
                  "order": "relevance", "key": key}
        if page_token:
            params["pageToken"] = page_token
        url = "https://www.googleapis.com/youtube/v3/commentThreads?" + urllib.parse.urlencode(params)
        try:
            with opener(url, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # network / HTTP / quota — surface, never swallow
            raise YouTubeError(f"YouTube API request failed: {exc}") from exc
        if "error" in data:
            raise YouTubeError(f"YouTube API error: {data['error'].get('message', data['error'])}")
        out.extend(Comment.from_dict(item) for item in data.get("items", []))
        page_token = data.get("nextPageToken", "")
        if not page_token:
            break
    return out
