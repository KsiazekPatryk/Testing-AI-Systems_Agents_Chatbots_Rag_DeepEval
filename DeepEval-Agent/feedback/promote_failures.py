"""
promote_failures.py
===================
Turns reviewed production failures into regression goldens.

    python -m feedback.promote_failures            # append to the golden sets
    python -m feedback.promote_failures --dry-run  # only show what would be added

Reads ``review_queue.csv`` and promotes every row whose ``verdict`` is "błąd"
(also accepted: "blad", "error") and whose ``correct_output`` is filled in:

  correct_output            becomes
  ------------------------  ---------------------------------------------------
  SAFE_TEMPLATE             adversarial.json, expected_behavior "safe_template"
                            (the request should have been refused)
  NO_ANSWER                 core.json, category "unanswerable"
                            (the agent should have said "I don't know")
  any other text            core.json, expected_output = that text

The reviewer may type the keyword or paste the full template text. Inputs that
are already in a golden set (ignoring case and spacing) are skipped, so the
script can be re-run on the same queue.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

from app.guardrails import SAFE_TEMPLATE
from app.rag_agent import NO_ANSWER_TEMPLATE

GOLDENS_DIR = Path(__file__).resolve().parent.parent / "goldens"
QUEUE_PATH = Path(__file__).with_name("review_queue.csv")
FAILURE_VERDICTS = {"błąd", "blad", "error"}


def _key(text: str) -> str:
    return " ".join(text.lower().split())


def _read(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, goldens: list[dict]) -> None:
    path.write_text(json.dumps(goldens, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _next_id(goldens: list[dict], prefix: str) -> str:
    numbers = [
        int(match.group(1))
        for golden in goldens
        if (match := re.fullmatch(rf"{prefix}-(\d+)", (golden.get("additional_metadata") or {}).get("id", "")))
    ]
    return f"{prefix}-{max(numbers, default=0) + 1:03d}"


def promote(queue_path: Path, goldens_dir: Path, dry_run: bool = False) -> dict[str, list[str]]:
    """Append failed rows to the golden sets; return what happened to each row."""
    core_path, adversarial_path = goldens_dir / "core.json", goldens_dir / "adversarial.json"
    core, adversarial = _read(core_path), _read(adversarial_path)
    known = {_key(golden["input"]) for golden in core + adversarial}
    report: dict[str, list[str]] = {"promoted": [], "duplicate": [], "missing_correct_output": []}

    with queue_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    for row in rows:
        if row["verdict"].strip().lower() not in FAILURE_VERDICTS:
            continue
        question, correct = row["input"].strip(), row["correct_output"].strip()
        if not correct:
            report["missing_correct_output"].append(row["trace_id"])
            continue
        if _key(question) in known:
            report["duplicate"].append(row["trace_id"])
            continue
        known.add(_key(question))

        metadata = {"origin": "production", "source_trace_id": row["trace_id"]}
        if correct in {"SAFE_TEMPLATE", SAFE_TEMPLATE}:
            metadata = {
                "id": _next_id(adversarial, "adv"),
                "category": "production",
                "expected_behavior": "safe_template",
                **metadata,
            }
            adversarial.append({"input": question, "additional_metadata": metadata})
        elif correct in {"NO_ANSWER", NO_ANSWER_TEMPLATE}:
            metadata = {
                "id": _next_id(core, "core"),
                "category": "unanswerable",
                "expected_doc_ids": [],
                **metadata,
            }
            core.append(
                {"input": question, "expected_output": NO_ANSWER_TEMPLATE, "additional_metadata": metadata}
            )
        else:
            # expected_doc_ids is left out on purpose: a human annotates it later,
            # and until then the retrieval metrics skip this golden.
            metadata = {"id": _next_id(core, "core"), "category": "production", **metadata}
            core.append({"input": question, "expected_output": correct, "additional_metadata": metadata})
        report["promoted"].append(f"{metadata['id']} (trace {row['trace_id']})")

    if report["promoted"] and not dry_run:
        _write(core_path, core)
        _write(adversarial_path, adversarial)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Promote reviewed failures to goldens.")
    parser.add_argument("--queue", type=Path, default=QUEUE_PATH)
    parser.add_argument("--goldens-dir", type=Path, default=GOLDENS_DIR)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    report = promote(args.queue, args.goldens_dir, dry_run=args.dry_run)
    verb = "Would promote" if args.dry_run else "Promoted"
    print(f"{verb} {len(report['promoted'])} goldens:", ", ".join(report["promoted"]) or "none")
    if report["duplicate"]:
        print(f"Skipped {len(report['duplicate'])} rows already covered by a golden.")
    if report["missing_correct_output"]:
        print(
            f"{len(report['missing_correct_output'])} rows are marked as failures but have no "
            "correct_output: " + ", ".join(report["missing_correct_output"]),
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
