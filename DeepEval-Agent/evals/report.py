"""
report.py
=========
Renders the summaries written by the eval suites as Markdown — for the GitHub
Actions job summary or the terminal — and compares them with a previous run.

    python -m evals.report experiments/summary-full.json
    python -m evals.report experiments/summary-*.json --baseline experiments/baseline/summary-full.json

A metric whose pass rate fell by more than ``REGRESSION_TOLERANCE`` since the
baseline is flagged as a regression; ``--fail-on-regression`` turns that into
a non-zero exit code.
"""

import argparse
import json
import sys
from pathlib import Path

from evals.thresholds import REGRESSION_TOLERANCE


def load_results(paths: list[Path]) -> tuple[list[dict], dict]:
    """Merge the results of several summary files; the first file's run info wins."""
    results: list[dict] = []
    run_info: dict = {}
    for path in paths:
        if not path.is_file():
            continue
        summary = json.loads(path.read_text(encoding="utf-8"))
        results.extend(summary["results"])
        run_info = run_info or {key: value for key, value in summary.items() if key != "results"}
    return results, run_info


def find_regressions(current: list[dict], baseline: list[dict]) -> dict[tuple[str, str], float]:
    """Return the pass-rate change of every metric that dropped beyond the tolerance."""
    previous = {(row["suite"], row["metric"]): row["pass_rate"] for row in baseline}
    regressions = {}
    for row in current:
        key = (row["suite"], row["metric"])
        if key in previous and row["pass_rate"] < previous[key] - REGRESSION_TOLERANCE:
            regressions[key] = row["pass_rate"] - previous[key]
    return regressions


def render(current: list[dict], run_info: dict, baseline: list[dict] | None) -> str:
    if not current:
        return "## Eval results\n\nNo eval results were produced.\n"

    previous = {(row["suite"], row["metric"]): row["pass_rate"] for row in baseline or []}
    regressions = find_regressions(current, baseline or [])

    lines = [
        "## Eval results",
        "",
        f"Agent `{run_info.get('agent_model', '?')}` · judge `{run_info.get('judge_model', '?')}` "
        f"· {run_info.get('generated_at', '')}",
        "",
        "| Suite | Metric | Passed | Pass rate | Required | Mean score | vs previous | Status |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in current:
        key = (row["suite"], row["metric"])
        if key in regressions:
            change = f"🔻 {regressions[key] * 100:+.0f} pp"
        elif key in previous:
            change = f"{(row['pass_rate'] - previous[key]) * 100:+.0f} pp"
        else:
            change = "—"
        mean_score = "—" if row["mean_score"] is None else f"{row['mean_score']:.2f}"
        lines.append(
            f"| {row['suite']} | {row['metric']} | {row['passed']}/{row['total']} "
            f"| {row['pass_rate']:.0%} | {row['min_pass_rate']:.0%} | {mean_score} "
            f"| {change} | {'✅' if row['ok'] else '❌'} |"
        )

    failures = [(row, failure) for row in current for failure in row["failures"]]
    if failures:
        lines += ["", f"<details><summary>Failed goldens ({len(failures)})</summary>", ""]
        for row, failure in failures:
            detail = " ".join(str(failure["detail"]).split())
            lines.append(f"- **{row['suite']} / {row['metric']}** `{failure['id']}`: {detail}")
        lines += ["", "</details>"]

    if regressions:
        lines += [
            "",
            f"**Regressions** (pass rate fell by more than {REGRESSION_TOLERANCE:.0%} "
            "since the previous run): "
            + ", ".join(f"{suite} / {metric}" for suite, metric in regressions),
        ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("summaries", nargs="+", type=Path)
    parser.add_argument("--baseline", nargs="*", type=Path, default=[])
    parser.add_argument("--fail-on-regression", action="store_true")
    args = parser.parse_args(argv)

    current, run_info = load_results(args.summaries)
    baseline, _ = load_results(args.baseline)
    print(render(current, run_info, baseline))

    return 1 if args.fail_on_regression and find_regressions(current, baseline) else 0


if __name__ == "__main__":
    sys.exit(main())
