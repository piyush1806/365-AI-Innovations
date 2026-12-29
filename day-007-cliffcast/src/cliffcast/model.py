"""Interpretable logistic regression, pure stdlib.

Cold-start priors encode generic editorial rules of thumb. Once a
creator supplies their own retention history, training replaces the
priors with weights fitted to *their* audience — that personalisation,
plus leave-one-video-out validation, is the point of CliffCast.
"""
from __future__ import annotations
import json, math, logging
from .features import FEATURES

log = logging.getLogger("cliffcast")

# Generic priors (uncalibrated). Sign = direction of cliff risk.
PRIORS = {"wpm_dev": 0.9, "silence_ratio": 1.6, "filler_rate": 1.2,
          "repetition": 0.8, "no_question": 0.25, "no_number": 0.2,
          "cta": 0.7, "sponsor": 1.1, "hook_cue": -0.9,
          "hinglish_ratio": 0.0, "chars_per_sec": 0.3, "position": 0.2,
          "duration": 0.6, "cuts_per_min": -0.7, "energy_drop": 0.8,
          "long_sentence": 0.5}

def _sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))

class CliffModel:
    def __init__(self):
        self.weights = [PRIORS[k] for k in FEATURES]
        self.bias = -1.2
        self.mean = [0.0] * len(FEATURES)
        self.std = [1.0] * len(FEATURES)
        self.calibrated = False
        self.n_train = 0
        self.n_videos = 0

    def _z(self, x: list[float]) -> float:
        return self.bias + sum(
            w * (v - m) / s
            for w, v, m, s in zip(self.weights, x, self.mean, self.std))

    def predict(self, x: list[float]) -> float:
        return _sigmoid(self._z(x))

    def contributions(self, x: list[float]) -> list[tuple[str, float]]:
        cs = [(FEATURES[i], self.weights[i] * (x[i] - self.mean[i]) / self.std[i])
              for i in range(len(FEATURES))]
        return sorted(cs, key=lambda kv: -kv[1])

    def fit(self, X: list[list[float]], y: list[int], n_videos: int = 0,
            epochs: int = 400, lr: float = 0.15, l2: float = 0.02) -> "CliffModel":
        if len(X) < 20 or len(set(y)) < 2:
            raise ValueError(
                f"need >=20 labelled segments with both classes, got {len(X)} "
                f"segments, classes={sorted(set(y))}; keep cold-start priors "
                "or export retention for more videos")
        d = len(FEATURES)
        self.mean = [sum(r[i] for r in X) / len(X) for i in range(d)]
        self.std = []
        for i in range(d):
            var = sum((r[i] - self.mean[i]) ** 2 for r in X) / len(X)
            self.std.append(math.sqrt(var) or 1.0)
        # start from priors so small histories shrink toward sanity
        w = [PRIORS[k] for k in FEATURES]
        b = -1.2
        Xs = [[(v - self.mean[i]) / self.std[i] for i, v in enumerate(r)] for r in X]
        for _ in range(epochs):
            gw, gb = [0.0] * d, 0.0
            for x, t in zip(Xs, y):
                p = _sigmoid(b + sum(wi * xi for wi, xi in zip(w, x)))
                e = p - t
                gb += e
                for i in range(d):
                    gw[i] += e * x[i]
            n = len(Xs)
            b -= lr * gb / n
            for i in range(d):
                w[i] -= lr * (gw[i] / n + l2 * (w[i] - PRIORS[FEATURES[i]]))
        self.weights, self.bias = w, b
        self.calibrated, self.n_train, self.n_videos = True, len(X), n_videos
        log.info("trained on %d segments from %d videos", len(X), n_videos)
        return self

    def to_json(self) -> str:
        return json.dumps({"features": FEATURES, "weights": self.weights,
                           "bias": self.bias, "mean": self.mean, "std": self.std,
                           "calibrated": self.calibrated,
                           "n_train": self.n_train, "n_videos": self.n_videos}, indent=2)

    @classmethod
    def from_json(cls, text: str) -> "CliffModel":
        d = json.loads(text)
        if d.get("features") != FEATURES:
            raise ValueError("model file feature set does not match this version")
        m = cls()
        m.weights, m.bias = d["weights"], d["bias"]
        m.mean, m.std = d["mean"], d["std"]
        m.calibrated = bool(d.get("calibrated"))
        m.n_train, m.n_videos = d.get("n_train", 0), d.get("n_videos", 0)
        return m

def auc(scores: list[float], y: list[int]) -> float:
    pos = [s for s, t in zip(scores, y) if t == 1]
    neg = [s for s, t in zip(scores, y) if t == 0]
    if not pos or not neg:
        return float("nan")
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0
               for p in pos for n in neg)
    return wins / (len(pos) * len(neg))

def brier(scores: list[float], y: list[int]) -> float:
    return sum((s - t) ** 2 for s, t in zip(scores, y)) / max(1, len(y))
