"""CliffCast — learn your own retention cliffs, audit the next draft."""
from .audit import audit, train, render_markdown
from .model import CliffModel
from .models import Segment, VideoHistory, RetentionPoint

__all__ = ["audit", "train", "render_markdown", "CliffModel",
           "Segment", "VideoHistory", "RetentionPoint"]
__version__ = "0.1.0"
