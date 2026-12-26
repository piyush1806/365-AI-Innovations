"""Edit planning: words -> keep-ranges -> remapped captions.

The hard part of chaining cut + captions (which no single OSS tool did)
is timestamp remapping: once filler/silence is cut, every caption must
move earlier by the total removed time before it. ReelCut plans the cut
first, then remaps each kept word onto the output timeline exactly, so
burned-in captions stay in sync without re-transcribing the cut video
(re-transcription after cutting measurably worsens word error).
"""
from __future__ import annotations

import logging

from .fillers import detect_fillers
from .models import CaptionChunk, EditConfig, EditPlan, KeepRange, Word

log = logging.getLogger("reelcut.planner")
_SENTENCE_END = (".", "!", "?", "।")  # includes Devanagari danda


def build_keep_ranges(kept: list[Word], source_duration: float,
                      cfg: EditConfig) -> list[KeepRange]:
    """Keep speech (+breath pad); tighten long pauses to cfg.keep_pause."""
    if not kept:
        return []
    ranges: list[KeepRange] = []
    start = max(0.0, kept[0].start - cfg.breath_pad)
    prev_end = kept[0].end
    for word in kept[1:]:
        gap = word.start - prev_end
        if gap > cfg.max_pause:
            # Close current range keeping keep_pause/2 tail, open next with
            # keep_pause/2 head + breath, so the join still breathes.
            tail = prev_end + min(cfg.breath_pad, cfg.keep_pause / 2)
            ranges.append(KeepRange(start, min(tail, source_duration)))
            start = max(0.0, word.start - max(cfg.breath_pad, cfg.keep_pause / 2))
        prev_end = max(prev_end, word.end)
    ranges.append(KeepRange(start, min(prev_end + cfg.breath_pad, source_duration)))

    merged: list[KeepRange] = []
    for r in ranges:
        if r.duration < cfg.min_keep and merged:
            continue  # drop orphan blips (clicks, half-words)
        if merged and r.start <= merged[-1].end:
            merged[-1] = KeepRange(merged[-1].start, max(merged[-1].end, r.end))
        else:
            merged.append(r)
    return merged


def remap_words(kept: list[Word], ranges: list[KeepRange]) -> list[Word]:
    """Map source-timeline words onto the concatenated output timeline."""
    out: list[Word] = []
    offset = 0.0  # output time where current range begins
    idx = 0
    for r in ranges:
        while idx < len(kept) and kept[idx].end <= r.start:
            idx += 1  # word fell in a removed gap (shouldn't happen for kept)
        j = idx
        while j < len(kept) and kept[j].start < r.end:
            w = kept[j]
            new_start = offset + max(0.0, w.start - r.start)
            new_end = offset + min(r.duration, w.end - r.start)
            if new_end > new_start:
                out.append(Word(w.text, round(new_start, 3),
                                round(new_end, 3), w.confidence))
            j += 1
        offset += r.duration
    return out


def chunk_captions(words: list[Word], cfg: EditConfig) -> list[CaptionChunk]:
    """Group output words into short-form chunks (2-5 words).

    Breaks on: word cap, char cap, sentence end, or a >0.6s pause —
    long-held captions are the top complaint against naive pipelines.
    """
    chunks: list[CaptionChunk] = []
    current: list[Word] = []

    def flush() -> None:
        if current:
            chunks.append(CaptionChunk(list(current), style=cfg.caption_style))
            current.clear()

    for word in words:
        if current:
            pause = word.start - current[-1].end
            chars = sum(len(w.text) + 1 for w in current) + len(word.text)
            if (len(current) >= cfg.max_words_per_caption
                    or chars > cfg.max_caption_chars or pause > 0.6):
                flush()
        current.append(word)
        if word.text.rstrip().endswith(_SENTENCE_END):
            flush()
    flush()
    return chunks


def plan_edit(words: list[Word], source_duration: float | None = None,
              config: EditConfig | None = None) -> EditPlan:
    """Full plan: filler cut + silence tightening + caption remap/chunk."""
    cfg = config or EditConfig()
    if not words:
        raise ValueError("no words to plan from — empty transcript")
    words = sorted(words, key=lambda w: (w.start, w.end))
    duration = source_duration if source_duration is not None else words[-1].end
    if duration < words[-1].end:
        raise ValueError("source_duration is before the last word ends")

    warnings: list[str] = []
    if cfg.remove_fillers:
        kept, removed = detect_fillers(
            words, aggressive=cfg.aggressive_fillers,
            remove_repeats=cfg.remove_repeats)
    else:
        kept, removed = list(words), []
    if not kept:
        raise ValueError("every word was classified as filler — refusing to "
                         "plan an empty edit; disable filler removal")
    low_conf = [w for w in kept if w.confidence is not None and w.confidence < 0.5]
    if low_conf:
        warnings.append(f"{len(low_conf)} kept word(s) below 0.5 transcription "
                        "confidence — check captions before publishing")

    ranges = build_keep_ranges(kept, duration, cfg)
    if not ranges:
        raise ValueError("no keep-ranges produced")
    output_words = remap_words(kept, ranges)
    captions = chunk_captions(output_words, cfg)
    plan = EditPlan(source_duration=duration, keep_ranges=ranges,
                    kept_words=kept, output_words=output_words,
                    captions=captions, removed_fillers=removed,
                    config=cfg, warnings=warnings)
    log.info("plan: %.1fs -> %.1fs, %d ranges, %d fillers, %d captions",
             duration, plan.output_duration, len(ranges), len(removed),
             len(captions))
    return plan
