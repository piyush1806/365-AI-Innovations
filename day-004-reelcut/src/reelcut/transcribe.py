"""Transcription backends: local faster-whisper, JSON import, demo mock.

Everything runs on-device. No audio ever leaves the machine — that is
the privacy differentiator against Descript/Submagic/CapCut cloud
credits. faster-whisper is an optional extra; the core planner, caption
and render pipeline work from any word-timestamp JSON (WhisperX,
whisper.cpp, cloud export) with zero dependencies.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .models import Word

log = logging.getLogger("reelcut.transcribe")

# Biases Whisper toward Hinglish spellings instead of forcing pure
# English or pure Devanagari — the mode paid tools handle worst.
HINGLISH_PROMPT = ("Yeh video Hinglish mein hai. Matlab, basically, "
                   "aapko samajhna hoga ki AI agents kaise kaam karte hain. "
                   "Toh chaliye shuru karte hain.")
LANGUAGE_HINTS = {"en": "en", "hi": "hi", "hinglish": "hi", "auto": None}


class TranscribeError(RuntimeError):
    pass


def words_from_payload(payload: Any) -> list[Word]:
    """Accept: [word,...] | {words:[...]} | {segments:[{words:[...]}]}."""
    raw: list[dict] = []
    if isinstance(payload, list):
        raw = payload
    elif isinstance(payload, dict) and isinstance(payload.get("words"), list):
        raw = payload["words"]
    elif isinstance(payload, dict) and isinstance(payload.get("segments"), list):
        for seg in payload["segments"]:
            if isinstance(seg.get("words"), list) and seg["words"]:
                raw.extend(seg["words"])
            elif seg.get("text"):
                # Segment without word timings: spread evenly (marked by
                # low confidence so the planner warns).
                toks = str(seg["text"]).split()
                start, end = float(seg["start"]), float(seg["end"])
                step = (end - start) / max(1, len(toks))
                raw.extend({"text": t, "start": start + i * step,
                            "end": start + (i + 1) * step, "confidence": 0.4}
                           for i, t in enumerate(toks))
    else:
        raise TranscribeError("unrecognised transcript shape; expected a word "
                              "list, {words:[...]} or {segments:[...]}")
    words = [Word.from_dict(w) for w in raw if str(w.get("text", w.get("word", ""))).strip()]
    if not words:
        raise TranscribeError("transcript contained no words")
    return sorted(words, key=lambda w: (w.start, w.end))


def load_transcript_json(path: str | Path) -> list[Word]:
    p = Path(path)
    if not p.exists():
        raise TranscribeError(f"transcript not found: {path}")
    try:
        payload = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TranscribeError(f"invalid JSON in {path}: {exc}") from exc
    return words_from_payload(payload)


def transcribe_faster_whisper(media_path: str | Path, model_size: str = "small",
                              language: str = "auto",
                              device: str = "auto") -> list[Word]:
    """Local transcription with word timestamps. Needs reelcut[whisper]."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise TranscribeError(
            "faster-whisper not installed: pip install 'reelcut[whisper]' "
            "(or supply --transcript words.json)") from exc
    if language not in LANGUAGE_HINTS:
        raise TranscribeError(f"unknown language {language!r}")
    compute = "float16" if device == "cuda" else "int8"
    log.info("loading faster-whisper %s (%s) — first run downloads weights",
             model_size, device)
    model = WhisperModel(model_size, device=device, compute_type=compute)
    segments, info = model.transcribe(
        str(media_path), language=LANGUAGE_HINTS[language],
        word_timestamps=True, vad_filter=False,  # keep silences: we cut them
        initial_prompt=HINGLISH_PROMPT if language == "hinglish" else None)
    words: list[Word] = []
    for seg in segments:
        for w in seg.words or []:
            if w.word.strip():
                words.append(Word(w.word.strip(), float(w.start), float(w.end),
                                  float(w.probability)))
    if not words:
        raise TranscribeError("faster-whisper returned no words — check audio")
    log.info("transcribed %d words, detected language=%s", len(words),
             getattr(info, "language", "?"))
    return words


def demo_words() -> list[Word]:
    """Offline Hinglish demo transcript (fillers, pause, stutter included)."""
    script = [
        ("Um,", 0.20, 0.55), ("aaj", 0.70, 0.95), ("hum", 0.97, 1.15),
        ("AI", 1.17, 1.45), ("agents", 1.47, 1.85), ("samjhenge.", 1.87, 2.35),
        ("Matlab", 3.60, 3.95), ("agent", 4.00, 4.35), ("khud", 4.37, 4.60),
        ("decide", 4.62, 5.00), ("karta", 5.02, 5.30), ("hai", 5.32, 5.50),
        ("ki", 5.52, 5.65), ("next", 5.67, 5.90), ("step", 5.92, 6.15),
        ("kya", 6.17, 6.35), ("hoga.", 6.37, 6.70),
        ("Uh", 7.90, 8.15), ("the", 8.30, 8.45), ("the", 8.50, 8.70),
        ("tool", 8.72, 9.00), ("call", 9.02, 9.30), ("budget", 9.32, 9.75),
        ("check", 9.77, 10.10), ("karo,", 10.12, 10.40),
        ("phir", 10.42, 10.65), ("execute", 10.67, 11.10),
        ("karo.", 11.12, 11.45),
    ]
    return [Word(t, s, e, 0.95) for t, s, e in script]
