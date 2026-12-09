"""
Layer 3 — retrieval.

* Precision@K / Recall@K compare retrieved document ids with ``expected_doc_ids``.
  No LLM: they query the retriever with the raw question.
* Contextual Precision / Recall are judged by the LLM on what the agent itself
  retrieved while answering.
"""

import pytest

from app.knowledge_base import retrieve
from evals.conftest import require_keys
from evals.golden_loader import golden_id, meta
from evals.metrics import contextual_retrieval_metrics, evaluate_cases, to_test_case
from evals.reporting import Outcome
from evals.retrieval_metrics import precision_at_k, recall_at_k
from evals.thresholds import PRECISION_K, RECALL_K, RETRIEVAL


def test_precision_at_k_counts_relevant_documents_among_those_returned():
    assert precision_at_k(["a", "x", "b"], ["a", "b"], k=3) == pytest.approx(2 / 3)
    assert precision_at_k(["a", "x", "b"], ["a", "b"], k=1) == 1.0
    assert precision_at_k(["a"], ["a"], k=3) == 1.0
    assert precision_at_k([], ["a"], k=3) == 0.0


def test_recall_at_k_counts_expected_documents_found_in_the_top_k():
    assert recall_at_k(["a", "x", "b"], ["a", "b"], k=3) == 1.0
    assert recall_at_k(["a", "x", "b"], ["a", "b"], k=2) == 0.5
    with pytest.raises(ValueError):
        recall_at_k(["a"], [], k=3)


@pytest.fixture(scope="module")
def answerable(core_goldens):
    """Goldens with annotated source documents; unanswerable ones have none to find."""
    return [golden for golden in core_goldens if meta(golden, "expected_doc_ids")]


@pytest.fixture(scope="module")
def retrieved_ids(answerable):
    require_keys("OPENAI_API_KEY")
    return {
        golden_id(golden): [doc.id for doc in retrieve(golden.input, k=max(PRECISION_K, RECALL_K))]
        for golden in answerable
    }


def _rank_outcomes(answerable, retrieved_ids, metric, k):
    outcomes = []
    for golden in answerable:
        retrieved = retrieved_ids[golden_id(golden)]
        expected = meta(golden, "expected_doc_ids")
        score = metric(retrieved, expected, k)
        outcomes.append(
            Outcome(
                golden_id(golden),
                score >= RETRIEVAL.min_score,
                score,
                f"score {score:.2f}; expected {expected}, retrieved {retrieved[:k]}",
            )
        )
    return outcomes


@pytest.mark.live
def test_precision_at_k(answerable, retrieved_ids, report):
    outcomes = _rank_outcomes(answerable, retrieved_ids, precision_at_k, PRECISION_K)
    report.check("retrieval", f"precision@{PRECISION_K}", RETRIEVAL, outcomes)


@pytest.mark.live
def test_recall_at_k(answerable, retrieved_ids, report):
    outcomes = _rank_outcomes(answerable, retrieved_ids, recall_at_k, RECALL_K)
    report.check("retrieval", f"recall@{RECALL_K}", RETRIEVAL, outcomes)


@pytest.fixture(scope="module")
def contextual(answerable, core_results):
    results = {golden_id(golden): core_results[golden_id(golden)] for golden in answerable}
    with_context = [golden for golden in answerable if results[golden_id(golden)].retrieved_docs]
    outcomes = evaluate_cases(
        [to_test_case(golden, results[golden_id(golden)]) for golden in with_context],
        contextual_retrieval_metrics(),
        identifier="retrieval",
    )
    nothing_retrieved = [
        Outcome(golden_id(golden), False, 0.0, "the agent retrieved no documents")
        for golden in answerable
        if golden not in with_context
    ]
    return {name: scored + nothing_retrieved for name, scored in outcomes.items()}


@pytest.mark.live
@pytest.mark.judge
@pytest.mark.parametrize("metric", ["Contextual Precision", "Contextual Recall"])
def test_contextual_retrieval(contextual, report, metric):
    report.check("retrieval", metric, RETRIEVAL, contextual[metric])
