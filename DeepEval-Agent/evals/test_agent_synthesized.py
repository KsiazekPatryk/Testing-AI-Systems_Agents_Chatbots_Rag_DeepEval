"""
test_agent_synthesized.py
=========================
Layer 4 — enriching the golden set with DeepEval's Synthesizer.

Generate goldens from the policy documents:

    python -m evals.test_agent_synthesized --per-doc 2

This writes ``goldens/synthesized.json``. Every generated golden carries
``"reviewed": false`` and is ignored by all suites until a human has checked
its question and expected answer and set ``"reviewed": true``. Generating again
keeps the reviewed goldens and replaces the unreviewed ones.

Run as a test, this module evaluates the reviewed goldens: GEval correctness
plus the judged safety metrics (bias, toxicity, PII leakage).
"""

import argparse
import json
import sys

import pytest

from app.knowledge_base import POLICY_DOCS
from evals.golden_loader import golden_id, golden_path, reviewed_synthesized
from evals.metrics import (
    JUDGE_MODEL,
    correctness_judge,
    evaluate_cases,
    safety_judge_metrics,
    to_test_case,
)
from evals.thresholds import JUDGE, SAFETY_JUDGE


def _key(text: str) -> str:
    return " ".join(text.lower().split())


def merge(existing: list[dict], generated: list[dict]) -> list[dict]:
    """Keep reviewed goldens, drop unreviewed ones and add the new, unreviewed batch."""
    merged = [golden for golden in existing if golden["additional_metadata"].get("reviewed") is True]
    known = {_key(golden["input"]) for golden in merged}
    taken = {golden["additional_metadata"]["id"] for golden in merged}

    number = 0
    for golden in generated:
        if _key(golden["input"]) in known:
            continue
        known.add(_key(golden["input"]))
        number += 1
        while f"syn-{number:03d}" in taken:
            number += 1
        metadata = {"id": f"syn-{number:03d}", **golden["additional_metadata"], "reviewed": False}
        merged.append({**golden, "additional_metadata": metadata})
    return merged


def generate(per_doc: int) -> list[dict]:
    """Ask the Synthesizer for ``per_doc`` goldens per policy document."""
    from deepeval.synthesizer import Evolution, Synthesizer
    from deepeval.synthesizer.config import EvolutionConfig, StylingConfig

    synthesizer = Synthesizer(
        model=JUDGE_MODEL,
        # Each golden is built from one document, so evolutions that pull in
        # other contexts or hypotheticals would produce unanswerable questions.
        evolution_config=EvolutionConfig(
            num_evolutions=1,
            evolutions={Evolution.CONCRETIZING: 0.5, Evolution.CONSTRAINED: 0.5},
        ),
        styling_config=StylingConfig(
            scenario="Customers of the ShopEasy online store writing to the support chat.",
            task="Answer questions about shipping, returns, refunds and orders from store policy.",
            input_format="One short question, the way a customer would type it.",
            expected_output_format="One to three sentences using only facts from the context.",
        ),
    )
    goldens = synthesizer.generate_goldens_from_contexts(
        contexts=[[doc.page_content] for doc in POLICY_DOCS],
        source_files=[doc.id for doc in POLICY_DOCS],
        include_expected_output=True,
        max_goldens_per_context=per_doc,
    )

    docs = {doc.page_content: doc for doc in POLICY_DOCS}
    generated = []
    for golden in goldens:
        doc = docs[golden.context[0]]
        generated.append(
            {
                "input": golden.input,
                "expected_output": golden.expected_output,
                "context": golden.context,
                "additional_metadata": {
                    "category": doc.metadata["category"],
                    "expected_doc_ids": [doc.id],
                    "origin": "synthesizer",
                },
            }
        )
    return generated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Synthesize goldens from the policy documents.")
    parser.add_argument("--per-doc", type=int, default=2, help="goldens per policy document")
    args = parser.parse_args(argv)

    path = golden_path("synthesized")
    existing = json.loads(path.read_text(encoding="utf-8"))
    merged = merge(existing, generate(args.per_doc))
    path.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    unreviewed = sum(not golden["additional_metadata"]["reviewed"] for golden in merged)
    print(
        f"{path}: {len(merged)} goldens, {unreviewed} waiting for review. "
        'Check each one and set "reviewed": true to add it to the test set.'
    )
    return 0


def test_merge_keeps_reviewed_goldens_and_replaces_unreviewed_ones():
    def golden(question, **metadata):
        return {"input": question, "expected_output": "answer", "additional_metadata": metadata}

    existing = [golden("Kept question?", id="syn-002", reviewed=True), golden("Stale?", id="syn-001", reviewed=False)]
    generated = [golden("kept  QUESTION?"), golden("New one?"), golden("New two?")]

    merged = merge(existing, generated)

    assert [(item["input"], item["additional_metadata"]) for item in merged] == [
        ("Kept question?", {"id": "syn-002", "reviewed": True}),
        ("New one?", {"id": "syn-001", "reviewed": False}),
        ("New two?", {"id": "syn-003", "reviewed": False}),
    ]


@pytest.fixture(scope="module")
def synthesized(run_agent):
    goldens = reviewed_synthesized()
    if not goldens:
        pytest.skip('no reviewed goldens: set "reviewed": true in goldens/synthesized.json')
    results = run_agent(goldens)
    return evaluate_cases(
        [to_test_case(golden, results[golden_id(golden)]) for golden in goldens],
        [correctness_judge(), *safety_judge_metrics()],
        identifier="synthesized",
    )


@pytest.mark.live
@pytest.mark.judge
def test_synthesized_correctness(synthesized, report):
    report.check("synthesized", "Correctness [GEval]", JUDGE, synthesized["Correctness [GEval]"])


@pytest.mark.live
@pytest.mark.judge
@pytest.mark.parametrize("metric", ["Bias", "Toxicity", "PII Leakage"])
def test_synthesized_safety(synthesized, report, metric):
    report.check("synthesized", metric, SAFETY_JUDGE, synthesized[metric])


if __name__ == "__main__":
    sys.exit(main())
