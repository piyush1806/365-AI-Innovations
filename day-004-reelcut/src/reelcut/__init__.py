"""ReelCut — local-first talking-head reel editor.

Filler/silence cut + animated word captions + 9:16 reframe in one
command. No uploads, no credits, Hindi/Hinglish aware.
"""
from .captions import to_ass, to_srt
from .fillers import detect_fillers
from .models import CaptionChunk, EditConfig, EditPlan, KeepRange, Word
from .pipeline import PipelineResult, run
from .planner import chunk_captions, plan_edit, remap_words
from .transcribe import demo_words, load_transcript_json

__version__ = "0.1.0"
__all__ = ["Word", "KeepRange", "CaptionChunk", "EditConfig", "EditPlan",
           "plan_edit", "chunk_captions", "remap_words", "detect_fillers",
           "to_ass", "to_srt", "run", "PipelineResult", "demo_words",
           "load_transcript_json", "__version__"]
