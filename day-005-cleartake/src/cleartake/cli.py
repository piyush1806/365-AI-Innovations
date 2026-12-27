"""CLI: cleartake clean|analyse|batch"""
from __future__ import annotations
import argparse, json, logging, sys
from pathlib import Path
from .audio import read_wav
from .analysis import analyse
from .pipeline import CleanConfig, PRESETS, clean_file, report_markdown

def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    p = argparse.ArgumentParser(prog="cleartake", description="Local voice cleanup + platform loudness. No upload, no credits.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("clean", "batch"):
        s = sub.add_parser(name); s.add_argument("input"); s.add_argument("-o", "--output", required=True)
        s.add_argument("--preset", default="youtube", choices=sorted(PRESETS))
        s.add_argument("--strength", type=float, default=0.8, help="denoise blend 0..1")
        s.add_argument("--backend", default="spectral", choices=["spectral", "deepfilternet"])
        s.add_argument("--no-compress", action="store_true"); s.add_argument("--report")
    a = sub.add_parser("analyse"); a.add_argument("input")
    args = p.parse_args(argv)
    try:
        if args.cmd == "analyse":
            print(json.dumps(analyse(read_wav(args.input)), indent=2)); return 0
        cfg = CleanConfig(preset=args.preset, strength=args.strength, backend=args.backend,
                          compress=not args.no_compress)
        if args.cmd == "clean":
            result = clean_file(args.input, args.output, cfg)
            print(report_markdown(result, cfg))
            if args.report: Path(args.report).write_text(report_markdown(result, cfg))
            return 0
        src, dst = Path(args.input), Path(args.output); dst.mkdir(parents=True, exist_ok=True)
        exts = {".wav", ".mp3", ".m4a", ".mp4", ".mov", ".mkv", ".webm"}
        files = sorted(f for f in src.iterdir() if f.suffix.lower() in exts)
        if not files: print(f"no media files in {src}", file=sys.stderr); return 2
        for f in files:  # batch: the other thing the free tier will not do
            result = clean_file(f, dst / f.name, cfg)
            print(f"{f.name}: SNR {result.before['snr_db_est']}->{result.after['snr_db_est']} dB, "
                  f"LUFS {result.before['loudness_lufs_est']}->{result.after['loudness_lufs_est']}")
        return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr); return 1

if __name__ == "__main__":
    raise SystemExit(main())
