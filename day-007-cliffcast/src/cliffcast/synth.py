"""Seeded SYNTHETIC history for the demo/tests.

Ground truth baked in: this fake audience punishes sponsor reads and
long silences, tolerates Hinglish. It proves the learning loop works;
it is not evidence about any real channel.
"""
from __future__ import annotations
import random
from .models import Segment, RetentionPoint, VideoHistory

GOOD = ["yeh galti sab karte hain, dekho kyun",
        "sirf 3 steps mein result milega, sach mein",
        "ruko, pehle yeh number dekho phir decide karo",
        "kaise hua? main dikhata hoon abhi",
        "yeh wala point sabse important hai, dhyaan se"]
SLOW = ["toh matlab basically hum log generally yeh cheez dekhte hain aur phir sochte hain ki aage kya hoga",
        "um basically matlab woh cheez hai jo humne pehle bhi discuss ki thi shayad"]
SPONSOR = ["is video ka sponsor hai ek brand, link description mein hai, discount offer ke saath price check karo",
           "subscribe karo channel ko aur bell icon dabao, comment mein batao"]

def make_history(n_videos: int = 8, seed: int = 7) -> list[VideoHistory]:
    rng = random.Random(seed)
    out = []
    for v in range(n_videos):
        segs, t, pct, points = [], 0.0, 100.0, [RetentionPoint(0.0, 100.0)]
        for i in range(14):
            kind = rng.choices(["good", "slow", "sponsor"], [0.6, 0.2, 0.2])[0]
            text = rng.choice(GOOD if kind == "good" else
                              SLOW if kind == "slow" else SPONSOR)
            dur = rng.uniform(2.5, 4.0) if kind == "good" else rng.uniform(5.0, 8.0)
            gap = rng.uniform(0.8, 1.6) if kind == "slow" else rng.uniform(0.0, 0.25)
            segs.append(Segment(t, t + dur, text,
                                cuts=rng.randint(1, 3) if kind == "good" else 0,
                                energy_db=-14.0 if kind == "good" else -20.0))
            drop = {"good": rng.uniform(0.4, 1.4), "slow": rng.uniform(3.5, 6.0),
                    "sponsor": rng.uniform(4.0, 7.0)}[kind]
            pct = max(5.0, pct - drop)
            t += dur + gap
            points.append(RetentionPoint(t, pct))
        out.append(VideoHistory(f"synthetic-{v}", segs, points, t))
    return out

def demo_draft() -> list[Segment]:
    return [
        Segment(0.0, 3.0, "yeh galti sab karte hain, dekho kyun", cuts=2, energy_db=-14),
        Segment(3.0, 10.0, SLOW[0], cuts=0, energy_db=-21),
        Segment(11.4, 14.0, "sirf 3 steps mein result milega", cuts=2, energy_db=-14),
        Segment(14.0, 20.0, SPONSOR[0], cuts=0, energy_db=-18),
        Segment(20.0, 23.0, "kaise hua? main dikhata hoon abhi", cuts=2, energy_db=-14),
    ]
