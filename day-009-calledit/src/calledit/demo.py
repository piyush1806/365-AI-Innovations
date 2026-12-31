"""Labelled SYNTHETIC demo data — proves the loop, not a real channel."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from .ledger import Ledger
from .models import Prediction, Outcome
from .calibration import calibration_report, hook_similarity_score

# (hook, hook_score, cliff_risk, thumb_score, p_call, actual_views)
_DEMO = [
    ("monday ko motivation dhund raha hu",    62, 0.5, 90, 0.35, 5200),
    ("boss ne bola overtime free hai",        88, 0.2, 80, 0.80, 42000),
    ("meeting me camera off kyun rakha",      70, 0.4, 66, 0.45, 9800),
    ("salary aayi aur gayi same din",         85, 0.25, 74, 0.75, 31000),
    ("chai bina code nahi chalta bhai",       66, 0.45, 95, 0.40, 6100),
    ("work from home ya work for home",       90, 0.15, 72, 0.85, 56000),
    ("standup me kal bhi wahi bola tha",      58, 0.6, 88, 0.30, 4300),
    ("increment letter khola dil toota",      84, 0.3, 68, 0.70, 27000),
    ("deadline kal hai kaam aaj shuru",       78, 0.35, 70, 0.60, 15000),
    ("office party me boss dance karega",     92, 0.2, 78, 0.82, 48000),
    ("emi kat gayi salary se pehle",          86, 0.28, 64, 0.72, 24000),
    ("friday evening deploy kar diya galti",  81, 0.3, 71, 0.65, 19000),
]

def run_demo(led: Ledger) -> dict:
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for i, (hook, hs, cr, ts, p, views) in enumerate(_DEMO):
        created = base + timedelta(days=i)
        led.register(Prediction(
            video_id=f"demo-{i+1:02d}", title=hook, hook=hook, p_outperform=p,
            features={"hook_score": hs, "cliff_risk": cr, "thumb_score": ts},
            created_at=created.isoformat()))
        led.record_outcome(Outcome(
            video_id=f"demo-{i+1:02d}", views=views,
            recorded_at=(created + timedelta(days=7)).isoformat()))
    rows = led.joined()
    return {"note": "SYNTHETIC demo data — mechanics proof only",
            "report": calibration_report(rows),
            "draft_hook_check": hook_similarity_score(
                "boss ne bola weekend bhi kaam hai", rows)}
