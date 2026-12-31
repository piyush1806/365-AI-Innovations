from __future__ import annotations
import csv, json, logging, sqlite3, statistics
from pathlib import Path
from .models import Prediction, Outcome

log = logging.getLogger("calledit.ledger")

class LedgerError(Exception):
    pass

class Ledger:
    """SQLite-backed, append-only prediction ledger.

    Invariants (the whole point):
    - A prediction is sealed (SHA-256) at registration and never updated.
    - An outcome cannot predate its prediction (no hindsight / leakage).
    - The outperform baseline for a post uses only outcomes recorded for
      predictions created *before* it — never future posts.
    """
    def __init__(self, db_path: str | Path = ":memory:"):
        # check_same_thread=False: FastAPI serves sync endpoints from a threadpool;
        # writes are serialised by SQLite itself for this single-user store.
        self.db = sqlite3.connect(str(db_path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS predictions(
              video_id TEXT PRIMARY KEY, created_at TEXT, seal TEXT, payload TEXT);
            CREATE TABLE IF NOT EXISTS outcomes(
              video_id TEXT, horizon_hours REAL, recorded_at TEXT, payload TEXT,
              PRIMARY KEY(video_id, horizon_hours));
        """)

    # -- writes ---------------------------------------------------------
    def register(self, pred: Prediction) -> Prediction:
        if not pred.verify_seal():
            raise LedgerError("prediction seal does not verify — refusing to register")
        try:
            self.db.execute(
                "INSERT INTO predictions VALUES (?,?,?,?)",
                (pred.video_id, pred.created_at, pred.seal, json.dumps(pred.__dict__)))
        except sqlite3.IntegrityError:
            raise LedgerError(f"prediction for {pred.video_id!r} already exists; "
                              "predictions are immutable — register a new video_id") from None
        self.db.commit()
        log.info("registered prediction %s p=%.2f", pred.video_id, pred.p_outperform)
        return pred

    def record_outcome(self, out: Outcome) -> Outcome:
        pred = self.get_prediction(out.video_id)
        if pred is None:
            raise LedgerError(f"no prediction for {out.video_id!r}; register the call first")
        if out.recorded_at < pred.created_at:
            raise LedgerError("outcome predates prediction (leakage) — refused")
        try:
            self.db.execute("INSERT INTO outcomes VALUES (?,?,?,?)",
                            (out.video_id, out.horizon_hours, out.recorded_at,
                             json.dumps(out.__dict__)))
        except sqlite3.IntegrityError:
            raise LedgerError(f"outcome at {out.horizon_hours}h already recorded for "
                              f"{out.video_id!r}") from None
        self.db.commit()
        return out

    # -- reads ----------------------------------------------------------
    def get_prediction(self, video_id: str) -> Prediction | None:
        row = self.db.execute("SELECT payload FROM predictions WHERE video_id=?",
                              (video_id,)).fetchone()
        return Prediction(**json.loads(row["payload"])) if row else None

    def predictions(self) -> list[Prediction]:
        rows = self.db.execute("SELECT payload FROM predictions ORDER BY created_at").fetchall()
        return [Prediction(**json.loads(r["payload"])) for r in rows]

    def outcomes(self, horizon_hours: float | None = None) -> dict[str, Outcome]:
        q = "SELECT payload FROM outcomes"
        args: tuple = ()
        if horizon_hours is not None:
            q += " WHERE horizon_hours=?"; args = (horizon_hours,)
        return {o.video_id: o for o in
                (Outcome(**json.loads(r["payload"])) for r in self.db.execute(q, args))}

    def joined(self, horizon_hours: float = 168.0) -> list[dict]:
        """Predictions with outcomes + leakage-free outperform label."""
        outs = self.outcomes(horizon_hours)
        rows, prior_views = [], []
        for pred in self.predictions():          # chronological
            out = outs.get(pred.video_id)
            if out is None:
                continue
            baseline = statistics.median(prior_views) if len(prior_views) >= 3 else None
            rows.append({
                "prediction": pred, "outcome": out,
                "baseline_median_views": baseline,
                # label only when a fair prior baseline exists
                "outperformed": (out.views > baseline) if baseline is not None else None,
                "views_ratio": (out.views / baseline) if baseline else None,
            })
            prior_views.append(out.views)
        return rows

    # -- CSV ------------------------------------------------------------
    def import_outcomes_csv(self, path: str | Path, horizon_hours: float = 168.0) -> int:
        """Import platform-export CSV: video_id,views[,likes,shares,comments,avg_retention_pct]."""
        n = 0
        with open(path, newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
                if not row.get("video_id") or not row.get("views"):
                    continue
                def num(key):
                    try: return float(row[key].replace(",", ""))
                    except (KeyError, ValueError): return None
                self.record_outcome(Outcome(
                    video_id=row["video_id"], views=num("views") or 0.0,
                    likes=num("likes") or 0.0, shares=num("shares") or 0.0,
                    comments=num("comments") or 0.0,
                    avg_retention_pct=num("avg_retention_pct"),
                    horizon_hours=horizon_hours))
                n += 1
        return n

    def export_csv(self, path: str | Path, horizon_hours: float = 168.0) -> int:
        rows = self.joined(horizon_hours)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["video_id","title","platform","variant","p_outperform",
                        "predicted_views","views","baseline_median_views",
                        "outperformed","views_ratio","seal"])
            for r in rows:
                p, o = r["prediction"], r["outcome"]
                w.writerow([p.video_id, p.title, p.platform, p.variant, p.p_outperform,
                            p.predicted_views, o.views, r["baseline_median_views"],
                            r["outperformed"], r["views_ratio"], p.seal])
        return len(rows)
