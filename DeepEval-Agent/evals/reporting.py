"""
reporting.py
============
Turns per-golden outcomes into a pass/fail decision against a ``Gate`` and
collects every decision into ``experiments/summary.json`` for ``evals/report.py``.
"""

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Sequence

from evals.thresholds import Gate

EXPERIMENTS_DIR = Path(__file__).resolve().parent.parent / "experiments"


def summary_path() -> Path:
    return Path(os.getenv("EVALS_SUMMARY_PATH") or EXPERIMENTS_DIR / "summary.json")


@dataclass(frozen=True)
class Outcome:
    golden_id: str
    passed: bool
    score: float | None = None
    detail: str = ""


class SuiteReport:
    def __init__(self) -> None:
        self.records: list[dict] = []

    def check(self, suite: str, metric: str, gate: Gate, outcomes: Sequence[Outcome]) -> None:
        """Record the outcomes and fail unless enough goldens passed."""
        assert outcomes, f"{suite}/{metric}: no goldens were evaluated"

        failures = [outcome for outcome in outcomes if not outcome.passed]
        pass_rate = 1 - len(failures) / len(outcomes)
        scores = [outcome.score for outcome in outcomes if outcome.score is not None]
        ok = pass_rate + 1e-9 >= gate.min_pass_rate
        self.records.append(
            {
                "suite": suite,
                "metric": metric,
                "total": len(outcomes),
                "passed": len(outcomes) - len(failures),
                "pass_rate": round(pass_rate, 4),
                "min_pass_rate": gate.min_pass_rate,
                "min_score": gate.min_score,
                "mean_score": round(mean(scores), 4) if scores else None,
                "ok": ok,
                "failures": [
                    {"id": outcome.golden_id, "score": outcome.score, "detail": outcome.detail}
                    for outcome in failures
                ],
            }
        )

        listing = "\n".join(
            f"  - {outcome.golden_id}: {outcome.detail or f'score {outcome.score}'}"
            for outcome in failures
        )
        assert ok, (
            f"{suite}/{metric}: {len(outcomes) - len(failures)}/{len(outcomes)} goldens "
            f"passed ({pass_rate:.0%}), required {gate.min_pass_rate:.0%}.\n{listing}"
        )

    def write(self, path: Path, **run_info: str) -> None:
        if not self.records:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **run_info,
            "results": self.records,
        }
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
