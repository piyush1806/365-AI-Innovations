from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone

def parse_dt(value) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    s = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(s, fmt); break
            except ValueError:
                continue
        else:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

@dataclass
class Comment:
    text: str
    author: str = "unknown"
    likes: int = 0
    published_at: datetime | None = None
    video_id: str = ""
    video_title: str = ""
    reply_count: int = 0
    answered: bool = False
    comment_id: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "Comment":
        # Accept plain exports and YouTube Data API commentThread resources.
        if "snippet" in d and isinstance(d["snippet"], dict) and "topLevelComment" in d["snippet"]:
            sn = d["snippet"]; top = sn["topLevelComment"]["snippet"]
            return cls(text=top.get("textDisplay") or top.get("textOriginal") or "",
                       author=top.get("authorDisplayName", "unknown"),
                       likes=int(top.get("likeCount") or 0),
                       published_at=parse_dt(top.get("publishedAt")),
                       video_id=sn.get("videoId", ""), reply_count=int(sn.get("totalReplyCount") or 0),
                       comment_id=d.get("id", ""))
        return cls(
            text=str(d.get("text") or d.get("comment") or d.get("body") or ""),
            author=str(d.get("author") or d.get("authorDisplayName") or d.get("user") or "unknown"),
            likes=int(d.get("likes") or d.get("likeCount") or d.get("like_count") or 0),
            published_at=parse_dt(d.get("published_at") or d.get("publishedAt") or d.get("date")),
            video_id=str(d.get("video_id") or d.get("videoId") or ""),
            video_title=str(d.get("video_title") or d.get("videoTitle") or ""),
            reply_count=int(d.get("reply_count") or d.get("totalReplyCount") or 0),
            answered=bool(d.get("answered") or d.get("creator_replied") or False),
            comment_id=str(d.get("id") or d.get("comment_id") or ""),
        )

@dataclass
class Brief:
    rank: int
    title: str
    intent: str
    score: float
    confidence: str
    unique_authors: int
    comment_count: int
    total_likes: int
    unanswered_ratio: float
    videos: list[str]
    top_terms: list[str]
    evidence: list[dict]
    hook: str
    outline: list[str]
    suggested_format: str
    already_covered: dict | None = None
    score_parts: dict = field(default_factory=dict)
    def to_dict(self): return asdict(self)

@dataclass
class Report:
    total_comments: int
    demand_comments: int
    spam_filtered: int
    duplicates_filtered: int
    intent_counts: dict
    briefs: list[Brief]
    generated_for: str = "next-video demand mining"
    def to_dict(self):
        d = asdict(self); return d
