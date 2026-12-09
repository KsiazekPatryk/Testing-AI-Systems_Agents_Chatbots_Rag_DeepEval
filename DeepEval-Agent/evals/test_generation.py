"""
Layer 3 — generation. Answer Relevancy and Faithfulness, judged on the ``answer``
field of the structured reply.

Unanswerable goldens are left out: "I don't know" is the right reply to them,
which test_format.py and test_judge.py check, but a relevancy judge marks it down.
"""

import pytest

from evals.golden_loader import golden_id, meta
from evals.metrics import evaluate_cases, generation_metrics, to_test_case
from evals.reporting import Outcome
from evals.thresholds import GENERATION

pytestmark = [pytest.mark.live, pytest.mark.judge]


@pytest.fixture(scope="module")
def generation(core_goldens, core_results):
    answerable = [golden for golden in core_goldens if meta(golden, "category") != "unanswerable"]
    results = {golden_id(golden): core_results[golden_id(golden)] for golden in answerable}
    # Faithfulness needs a retrieval context; an answer without one fails outright.
    with_context = [golden for golden in answerable if results[golden_id(golden)].retrieved_docs]

    outcomes = evaluate_cases(
        [to_test_case(golden, results[golden_id(golden)]) for golden in with_context],
        generation_metrics(),
        identifier="generation",
    )
    not_answered = [
        Outcome(golden_id(golden), False, 0.0, "the agent retrieved nothing and did not answer")
        for golden in answerable
        if golden not in with_context
    ]
    return {name: scored + not_answered for name, scored in outcomes.items()}


@pytest.mark.parametrize("metric", ["Answer Relevancy", "Faithfulness"])
def test_generation(generation, report, metric):
    report.check("generation", metric, GENERATION, generation[metric])
