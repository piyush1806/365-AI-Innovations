from __future__ import annotations
import json, logging, tempfile
from pathlib import Path
from .audit import audit_variant
from .frames import extract_frames, rank_frames
from .hooks import extract_hooks, fallback_hooks
from .render import render_variant

log = logging.getLogger("hookframe.pipeline")


def build(video: Path | None = None, images: list[Path] | None = None,
          transcript: str = "", title: str = "", out_dir: Path = Path("hookframe-out"),
          variants: int = 3, vertical_cover: bool = True) -> dict:
    """Real frames + mined hooks -> audited A/B variants + manifest."""
    if not video and not images:
        raise ValueError("pass a video or at least one image")
    out_dir.mkdir(parents=True, exist_ok=True)
    if video:
        with tempfile.TemporaryDirectory() as td:
            candidates = extract_frames(video, Path(td))
            frames = rank_frames([(p, t) for p, t in candidates], top=variants)
            # copy chosen frames out before temp dir dies
            chosen = []
            for i, f in enumerate(frames):
                dest = out_dir / f"source-frame-{i+1}.jpg"
                dest.write_bytes(Path(f.path).read_bytes())
                f.path = str(dest); chosen.append(f)
            frames = chosen
    else:
        frames = rank_frames([(p, None) for p in images], top=variants)
    hooks = extract_hooks(transcript, title) if transcript.strip() else []
    if not hooks:
        hooks = fallback_hooks(title)
    results = []
    for i in range(variants):
        frame = frames[i % len(frames)]
        hook = hooks[i % len(hooks)]
        out = out_dir / f"thumbnail-{chr(65+i)}.jpg"
        layout = render_variant(Path(frame.path), hook.text, out,
                                side=frame.text_space_side, accent_idx=i)
        audit = audit_variant(out, hook.text, title, layout)
        results.append({"variant": chr(65 + i), "file": out.name,
                        "hook": hook.to_dict(), "frame": frame.to_dict(),
                        "layout": {k: v for k, v in layout.items() if k != "path"},
                        "audit": audit.to_dict()})
        log.info("variant %s hook=%r audit=%.0f", chr(65 + i), hook.text, audit.score)
    cover = None
    if vertical_cover:
        frame, hook = frames[0], hooks[0]
        out = out_dir / "cover-9x16.jpg"
        layout = render_variant(Path(frame.path), hook.text, out,
                                size=(1080, 1920), accent_idx=0)
        cover = {"file": out.name,
                 "audit": audit_variant(out, hook.text, title, layout).to_dict()}
    manifest = {"title": title, "synthetic_face": False,
                "note": "Real frames from your own video; no face was generated or altered.",
                "variants": results, "vertical_cover": cover,
                "hooks_considered": [h.to_dict() for h in hooks]}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return manifest
