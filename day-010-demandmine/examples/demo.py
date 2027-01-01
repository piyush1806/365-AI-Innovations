"""Run the bundled sample: PYTHONPATH=src python3 examples/demo.py"""
from pathlib import Path
from demandmine import analyze, render_markdown
from demandmine.ingest import load_comments, load_catalog

here = Path(__file__).parent
report = analyze(load_comments(here / "sample_comments.json"), load_catalog(here / "catalog.json"))
print(render_markdown(report))
