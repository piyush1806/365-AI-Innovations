"""HookFrame: real-frame thumbnails with mined hooks and a pre-upload audit."""
from .hooks import extract_hooks, title_overlap
from .frames import rank_frames, score_frame
from .pipeline import build

__version__ = "0.1.0"
__all__ = ["extract_hooks", "title_overlap", "rank_frames", "score_frame", "build"]
