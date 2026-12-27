"""ClearTake — local voice cleanup + platform loudness matching."""
from .audio import Audio, read_wav, write_wav
from .analysis import analyse, loudness_estimate_lufs
from .pipeline import CleanConfig, CleanResult, PRESETS, clean, clean_file, report_markdown
__version__ = "0.1.0"
__all__ = ["Audio", "read_wav", "write_wav", "analyse", "loudness_estimate_lufs",
           "CleanConfig", "CleanResult", "PRESETS", "clean", "clean_file", "report_markdown"]
