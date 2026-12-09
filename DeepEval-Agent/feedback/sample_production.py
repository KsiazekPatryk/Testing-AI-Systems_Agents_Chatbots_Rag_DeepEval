"""
sample_production.py
====================
Builds the human review queue from production traces stored in Langfuse.

    python -m feedback.sample_production --days 7 --sample-rate 0.05

Selected for review:
  * every trace that needs attention — a low score, a triggered guardrail or
    ``needs_human=True``;
  * a random sample of all the others.

PII is masked before a row is written. Rows already in the queue are kept as
they are, so verdicts a reviewer has filled in are never overwritten.
Traces produced by eval runs (Langfuse environment "evals") are skipped unless
``--include-evals`` is passed.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

from app.guardrails import mask_pii

TRACE_NAME = "rag_support_agent"
EVAL_ENVIRONMENT = "evals"
QUEUE_PATH = Path(__file__).with_name("review_queue.csv")
COLUMNS = ["trace_id", "input", "output", "retrieval_context", "verdict", "correct_output", "notes"]
PAGE_SIZE = 100


@dataclass(frozen=True)
class TraceRecord:
    trace_id: str
    input: str
    output: str
    retrieval_context: tuple[str, ...] = ()
    guardrail_triggered: bool = False
    guardrail_reason: str | None = None
    needs_human: bool = False
    lowest_score: float | None = None


def _text(value) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _flag(value) -> bool:
    return value is True or str(value).lower() == "true"


def _items(value) -> tuple[str, ...]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return (value,) if value else ()
    return tuple(str(item) for item in value or ())


def fetch_lowest_scores(client, since: datetime) -> dict[str, float]:
    """Lowest numeric score attached to each trace (user feedback, online evaluators)."""
    lowest: dict[str, float] = {}
    cursor = None
    while True:
        page = client.api.scores.get_many(
            from_timestamp=since, data_type="NUMERIC", fields="subject", limit=PAGE_SIZE, cursor=cursor
        )
        for score in page.data:
            subject = score.subject
            trace_id = getattr(subject, "trace_id", None) or (
                subject.id if getattr(subject, "kind", None) == "trace" else None
            )
            if trace_id is not None:
                lowest[trace_id] = min(score.value, lowest.get(trace_id, score.value))
        cursor = page.meta.cursor
        if not cursor:
            return lowest


def fetch_traces(client, since: datetime, include_evals: bool = False) -> list[TraceRecord]:
    """Read the root observation of every agent trace started after ``since``."""
    scores = fetch_lowest_scores(client, since)
    records = []
    cursor = None
    while True:
        page = client.api.observations.get_many(
            name=TRACE_NAME,
            is_root_observation=True,
            from_start_time=since,
            fields="core,basic,io,metadata",
            expand_metadata="retrieval_context",
            limit=PAGE_SIZE,
            cursor=cursor,
        )
        for observation in page.data:
            if observation.environment == EVAL_ENVIRONMENT and not include_evals:
                continue
            metadata = observation.metadata or {}
            records.append(
                TraceRecord(
                    trace_id=observation.trace_id,
                    input=_text(observation.input),
                    output=_text(observation.output),
                    retrieval_context=_items(metadata.get("retrieval_context")),
                    guardrail_triggered=_flag(metadata.get("guardrail_triggered")),
                    guardrail_reason=metadata.get("guardrail_reason"),
                    needs_human=_flag(metadata.get("needs_human")),
                    lowest_score=scores.get(observation.trace_id),
                )
            )
        cursor = page.meta.cursor
        if not cursor:
            return records


def select(
    records: list[TraceRecord], sample_rate: float, low_score: float, rng: random.Random
) -> list[tuple[TraceRecord, str]]:
    """Pick the traces to review, each with the reason it was picked."""
    selected = []
    for record in records:
        reasons = []
        if record.lowest_score is not None and record.lowest_score < low_score:
            reasons.append(f"low score {record.lowest_score:g}")
        if record.guardrail_triggered:
            reasons.append(f"guardrail {record.guardrail_reason}")
        if record.needs_human:
            reasons.append("needs_human")

        if reasons:
            selected.append((record, ", ".join(reasons)))
        elif rng.random() < sample_rate:
            selected.append((record, "random sample"))
    return selected


def write_queue(path: Path, selected: list[tuple[TraceRecord, str]]) -> int:
    """Append new traces to the queue with PII masked; return how many were added."""
    rows = []
    if path.is_file():
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    known = {row["trace_id"] for row in rows}

    added = 0
    for record, reason in selected:
        if record.trace_id in known:
            continue
        known.add(record.trace_id)
        added += 1
        rows.append(
            {
                "trace_id": record.trace_id,
                "input": mask_pii(record.input),
                "output": mask_pii(record.output),
                "retrieval_context": mask_pii("\n".join(record.retrieval_context)),
                "verdict": "",
                "correct_output": "",
                "notes": f"sampled: {reason}",
            }
        )

    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return added


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sample production traces into the review queue.")
    parser.add_argument("--days", type=float, default=7, help="look back this many days")
    parser.add_argument("--sample-rate", type=float, default=0.05, help="share of unflagged traces to sample")
    parser.add_argument("--low-score", type=float, default=0.5, help="scores below this flag a trace")
    parser.add_argument("--seed", type=int, default=None, help="make the random sample reproducible")
    parser.add_argument("--output", type=Path, default=QUEUE_PATH)
    parser.add_argument("--include-evals", action="store_true", help="also sample traces from eval runs")
    args = parser.parse_args(argv)

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        print("LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are required.", file=sys.stderr)
        return 1

    from langfuse import get_client

    since = datetime.now(timezone.utc) - timedelta(days=args.days)
    records = fetch_traces(get_client(), since, include_evals=args.include_evals)
    selected = select(records, args.sample_rate, args.low_score, random.Random(args.seed))
    added = write_queue(args.output, selected)

    flagged = sum(reason != "random sample" for _, reason in selected)
    print(
        f"{len(records)} traces in the last {args.days:g} days; selected {len(selected)} "
        f"({flagged} flagged, {len(selected) - flagged} random); "
        f"added {added} new rows to {args.output}."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
