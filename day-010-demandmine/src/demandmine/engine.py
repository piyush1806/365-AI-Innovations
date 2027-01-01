"""DemandMine engine: dedupe -> classify -> TF-IDF cluster -> demand score -> briefs.

Scoring principle: count *people*, not comments. One loud author repeating a
request, or copy-paste spam, must not outrank fifty viewers asking once.
"""
from __future__ import annotations
import logging, math
from collections import Counter, defaultdict
from datetime import timezone
from .classify import classify, DEMAND_INTENTS
from .models import Comment, Brief, Report
from .text import tokens, tfidf_vectors, cosine, normalize, anon_author

log = logging.getLogger("demandmine")

def _dedupe(comments: list[Comment]) -> tuple[list[Comment], int]:
    seen: dict[tuple[str, str], Comment] = {}
    dropped = 0
    for c in comments:
        key = (c.author.lower(), normalize(c.text))
        if key in seen:  # same author, same words: keep the most-liked copy
            dropped += 1
            if c.likes > seen[key].likes:
                seen[key] = c
        else:
            seen[key] = c
    return list(seen.values()), dropped

def _cluster(items: list[dict], threshold: float) -> list[list[dict]]:
    """Greedy leader clustering on TF-IDF cosine; deterministic order."""
    docs = [it["tokens"] for it in items]
    vecs = tfidf_vectors(docs)
    for it, v in zip(items, vecs):
        it["vec"] = v
    clusters: list[list[dict]] = []
    centroids: list[dict[str, float]] = []
    for it in sorted(items, key=lambda x: (-x["comment"].likes, x["comment"].text)):
        best, best_sim = -1, threshold
        for i, cen in enumerate(centroids):
            sim = cosine(it["vec"], cen)
            if sim >= best_sim:
                best, best_sim = i, sim
        if best < 0:
            clusters.append([it]); centroids.append(dict(it["vec"]))
        else:
            clusters[best].append(it)
            cen = centroids[best]; n = len(clusters[best])
            for t, v in it["vec"].items():
                cen[t] = cen.get(t, 0.0) + (v - cen.get(t, 0.0)) / n
    # Merge pass: leader order can split one topic into sibling clusters.
    merged = True
    while merged and len(clusters) > 1:
        merged = False
        cents = []
        for cl in clusters:
            cen: dict[str, float] = {}
            for it in cl:
                for t, v in it["vec"].items():
                    cen[t] = cen.get(t, 0.0) + v / len(cl)
            cents.append(cen)
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                if cosine(cents[i], cents[j]) >= 0.25:
                    clusters[i].extend(clusters[j]); del clusters[j]
                    merged = True; break
            if merged: break
    return clusters

def _covered(top_terms: list[str], catalog: list[dict]) -> dict | None:
    if not catalog:
        return None
    docs = [tokens(f"{c.get('title','')} {c.get('transcript','')[:2000]}") for c in catalog]
    vecs = tfidf_vectors(docs + [top_terms])
    sims = [cosine(vecs[-1], v) for v in vecs[:-1]]
    i = max(range(len(sims)), key=lambda j: sims[j]) if sims else -1
    if i >= 0 and sims[i] >= 0.45:
        return {"title": catalog[i].get("title", ""), "similarity": round(sims[i], 3)}
    return None

def analyze(comments: list[Comment], catalog: list[dict] | None = None, *,
            top_n: int = 10, threshold: float = 0.30, anonymize: bool = True,
            half_life_days: float = 30.0) -> Report:
    catalog = catalog or []
    comments = [c for c in comments if c.text and c.text.strip()]
    total = len(comments)
    comments, dupes = _dedupe(comments)
    items, intent_counts, spam = [], Counter(), 0
    for c in comments:
        intent, _hits = classify(c.text)
        intent_counts[intent] += 1
        if intent == "spam":
            spam += 1; continue
        if intent in DEMAND_INTENTS:
            toks = tokens(c.text)
            if len(toks) >= 2:
                items.append({"comment": c, "intent": intent, "tokens": toks})
    log.info("comments=%d demand=%d spam=%d dupes=%d", total, len(items), spam, dupes)
    if not items:
        return Report(total, 0, spam, dupes, dict(intent_counts), [])
    newest = max((it["comment"].published_at for it in items if it["comment"].published_at), default=None)
    briefs: list[Brief] = []
    for cluster in _cluster(items, threshold):
        authors = {it["comment"].author.lower() for it in cluster}
        likes = sum(it["comment"].likes for it in cluster)
        videos = sorted({it["comment"].video_id or it["comment"].video_title for it in cluster if it["comment"].video_id or it["comment"].video_title})
        unanswered = sum(1 for it in cluster if not it["comment"].answered and it["comment"].reply_count == 0) / len(cluster)
        intent = Counter(it["intent"] for it in cluster).most_common(1)[0][0]
        term_counts: Counter[str] = Counter()
        for it in cluster:  # one vote per author per term: anti-shouting
            term_counts.update(set(it["tokens"]))
        top_terms = [t for t, _ in term_counts.most_common(6)]
        recency = 0.5
        if newest:
            weights = []
            for it in cluster:
                dt = it["comment"].published_at
                if dt:
                    age = max(0.0, (newest - dt).total_seconds() / 86400)
                    weights.append(0.5 ** (age / half_life_days))
            if weights:
                recency = sum(weights) / len(weights)
        covered = _covered(top_terms, catalog)
        parts = {
            "people": round(3.0 * math.log1p(len(authors)), 3),
            "likes": round(0.8 * math.log1p(likes), 3),
            "recency": round(1.5 * recency, 3),
            "unanswered": round(1.2 * unanswered, 3),
            "spread": round(0.6 * math.log1p(len(videos)), 3),
            "confusion_bonus": 0.7 if intent == "confusion" else 0.0,
            "covered_penalty": -2.0 if covered else 0.0,
        }
        score = round(sum(parts.values()), 3)
        evidence = []
        for it in sorted(cluster, key=lambda x: -x["comment"].likes)[:3]:
            c = it["comment"]
            evidence.append({"author": anon_author(c.author) if anonymize else c.author,
                             "text": c.text.strip()[:240], "likes": c.likes,
                             "video": c.video_title or c.video_id})
        bigrams: Counter[str] = Counter()
        for it in cluster:
            toks = it["tokens"]
            bigrams.update({" ".join(pair) for pair in zip(toks, toks[1:])})
        phrase = bigrams.most_common(1)[0][0] if bigrams and bigrams.most_common(1)[0][1] >= 2 else " ".join(top_terms[:3])
        topic = phrase.title()
        title = {"question": f"{topic}: viewers ke sawalon ke jawab",
                 "request": f"{topic} — full guide (audience-requested)",
                 "confusion": f"{topic} samjho asaan bhasha mein"}[intent]
        questions = [it["comment"].text.strip()[:140] for it in
                     sorted(cluster, key=lambda x: -x["comment"].likes)[:4]]
        briefs.append(Brief(
            rank=0, title=title, intent=intent, score=score,
            confidence="high" if len(authors) >= 8 else "medium" if len(authors) >= 3 else "low",
            unique_authors=len(authors), comment_count=len(cluster), total_likes=likes,
            unanswered_ratio=round(unanswered, 3), videos=videos, top_terms=top_terms,
            evidence=evidence,
            hook=f"{len(authors)} viewers ne yahi poochha — {phrase} par seedha jawab.",
            outline=[f"Answer directly: {q}" for q in questions] +
                    ["Worked example with real numbers", "Common mistake to avoid", "One-line summary + next step"],
            suggested_format="long" if len(authors) >= 5 else "short",
            already_covered=covered, score_parts=parts))
    briefs.sort(key=lambda b: (-b.score, -b.unique_authors, b.title))
    briefs = briefs[:top_n]
    for i, b in enumerate(briefs, 1):
        b.rank = i
    return Report(total, len(items), spam, dupes, dict(intent_counts), briefs)

def render_markdown(report: Report) -> str:
    lines = ["# DemandMine — next-video briefs from your own comments", "",
             f"Comments analysed: {report.total_comments} · demand signals: {report.demand_comments} · "
             f"spam filtered: {report.spam_filtered} · duplicates filtered: {report.duplicates_filtered}",
             f"Intents: {report.intent_counts}", ""]
    if not report.briefs:
        lines.append("No demand clusters found. Export more comments or lower the threshold.")
    for b in report.briefs:
        lines += [f"## {b.rank}. {b.title}", "",
                  f"- Score **{b.score}** ({b.confidence} confidence) · {b.unique_authors} unique viewers · "
                  f"{b.comment_count} comments · {b.total_likes} likes · {int(b.unanswered_ratio*100)}% unanswered · "
                  f"format: **{b.suggested_format}** · intent: {b.intent}",
                  f"- Terms: {', '.join(b.top_terms)} · score parts: {b.score_parts}"]
        if b.already_covered:
            lines.append(f"- ⚠️ Possibly already covered: “{b.already_covered['title']}” "
                         f"(similarity {b.already_covered['similarity']}) — make a part 2 / update, not a repeat.")
        lines += [f"- Hook: {b.hook}", "- Outline:"] + [f"  - {o}" for o in b.outline] + ["- Evidence:"]
        lines += [f"  - “{e['text']}” — {e['author']} ({e['likes']} likes)" for e in b.evidence] + [""]
    return "\n".join(lines)
