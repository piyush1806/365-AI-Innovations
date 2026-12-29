"""Synthetic end-to-end: train on a fake channel, audit a draft."""
import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from cliffcast.audit import train, audit, render_markdown
from cliffcast.synth import make_history, demo_draft

model, metrics = train(make_history())
print("SYNTHETIC metrics:", json.dumps(metrics))
print(render_markdown(audit(demo_draft(), model)))
