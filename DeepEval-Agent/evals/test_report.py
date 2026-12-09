from evals.report import find_regressions, render
from evals.thresholds import REGRESSION_TOLERANCE


def _row(metric, pass_rate, ok=True):
    return {
        "suite": "judge", "metric": metric, "total": 20, "passed": round(20 * pass_rate),
        "pass_rate": pass_rate, "min_pass_rate": 0.9, "min_score": 0.7, "mean_score": 0.8,
        "ok": ok, "failures": [],
    }


def test_only_drops_beyond_the_tolerance_are_regressions():
    baseline = [_row("big drop", 1.0), _row("small drop", 1.0), _row("improved", 0.8)]
    current = [
        _row("big drop", 1.0 - REGRESSION_TOLERANCE - 0.05),
        _row("small drop", 1.0 - REGRESSION_TOLERANCE),
        _row("improved", 0.9),
        _row("new metric", 0.5),
    ]

    assert list(find_regressions(current, baseline)) == [("judge", "big drop")]


def test_report_lists_failed_goldens_and_marks_the_failing_metric():
    row = _row("Correctness", 0.5, ok=False)
    row["failures"] = [{"id": "core-007", "score": 0.3, "detail": "wrong\nprice"}]

    markdown = render([row], {"agent_model": "agent", "judge_model": "judge"}, baseline=None)

    assert "| judge | Correctness | 10/20 | 50% | 90% | 0.80 | — | ❌ |" in markdown
    assert "`core-007`: wrong price" in markdown
