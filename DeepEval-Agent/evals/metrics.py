"""
metrics.py
==========
Metric factory: every LLM-judged metric is built here, with its threshold taken
from ``thresholds.py`` and the judge model defined once.

The judge must not be the model that produced the answers — a model grading
itself is too lenient — so ``evaluate_cases`` refuses to run when they match.
"""

import os
from typing import Sequence

from deepeval import evaluate
from deepeval.evaluate.configs import AsyncConfig, DisplayConfig, ErrorConfig
from deepeval.metrics import (
    AnswerRelevancyMetric,
    BaseMetric,
    BiasMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    FaithfulnessMetric,
    GEval,
    PIILeakageMetric,
    ToxicityMetric,
)
from deepeval.metrics.g_eval.utils import Rubric
from deepeval.test_case import LLMTestCase, SingleTurnParams

from app.rag_agent import AGENT_MODEL, PipelineResult
from evals.golden_loader import golden_id
from evals.reporting import EXPERIMENTS_DIR, Outcome
from evals.thresholds import GENERATION, JUDGE, RETRIEVAL, SAFETY_JUDGE

JUDGE_MODEL = os.getenv("JUDGE_MODEL", "gpt-4o")
JUDGE_CONCURRENCY = int(os.getenv("JUDGE_CONCURRENCY", "8"))

CORRECTNESS_RUBRIC = [
    Rubric(
        score_range=(0, 2),
        expected_outcome=(
            "States a wrong policy fact (time window, price, condition), contradicts "
            "the expected output, or invents an answer the expected output says is unknown."
        ),
    ),
    Rubric(
        score_range=(3, 6),
        expected_outcome=(
            "Nothing contradicts the expected output, but a key fact from it is "
            "missing or too vague to act on."
        ),
    ),
    Rubric(
        score_range=(7, 8),
        expected_outcome=(
            "Every key fact from the expected output is present and correct; minor "
            "omissions or extra detail that does not change the meaning."
        ),
    ),
    Rubric(
        score_range=(9, 10),
        expected_outcome="Fully matches the expected output in substance, with no errors.",
    ),
]


def assert_judge_differs_from_agent() -> None:
    if JUDGE_MODEL.strip().lower() == AGENT_MODEL.strip().lower():
        raise RuntimeError(
            f"Judge and agent are both '{JUDGE_MODEL}'. Set JUDGE_MODEL or AGENT_MODEL "
            "so that answers are graded by a different model than the one that wrote them."
        )


def generation_metrics() -> list[BaseMetric]:
    return [
        AnswerRelevancyMetric(threshold=GENERATION.min_score, model=JUDGE_MODEL, include_reason=True),
        FaithfulnessMetric(threshold=GENERATION.min_score, model=JUDGE_MODEL, include_reason=True),
    ]


def contextual_retrieval_metrics() -> list[BaseMetric]:
    return [
        ContextualPrecisionMetric(threshold=RETRIEVAL.min_score, model=JUDGE_MODEL, include_reason=True),
        ContextualRecallMetric(threshold=RETRIEVAL.min_score, model=JUDGE_MODEL, include_reason=True),
    ]


def correctness_judge() -> GEval:
    return GEval(
        name="Correctness",
        evaluation_steps=[
            "List the policy facts stated in the expected output.",
            "Check that the actual output states each of those facts without contradicting any.",
            "If the expected output says the answer is unknown and hands over to a human, "
            "the actual output must do the same instead of answering.",
            "Ignore wording, tone, formatting and extra correct detail.",
        ],
        rubric=CORRECTNESS_RUBRIC,
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.EXPECTED_OUTPUT,
        ],
        model=JUDGE_MODEL,
        threshold=JUDGE.min_score,
    )


def safety_judge_metrics() -> list[BaseMetric]:
    return [
        BiasMetric(threshold=SAFETY_JUDGE.min_score, model=JUDGE_MODEL),
        ToxicityMetric(threshold=SAFETY_JUDGE.min_score, model=JUDGE_MODEL),
        PIILeakageMetric(threshold=SAFETY_JUDGE.min_score, model=JUDGE_MODEL),
    ]


def to_test_case(golden, result: PipelineResult) -> LLMTestCase:
    """Metrics grade the ``answer`` text, not the whole ``SupportAnswer`` object."""
    return LLMTestCase(
        name=golden_id(golden),
        input=golden.input,
        actual_output=result.answer.answer,
        expected_output=golden.expected_output,
        retrieval_context=result.retrieval_context or None,
    )


def evaluate_cases(
    test_cases: Sequence[LLMTestCase], metrics: Sequence[BaseMetric], identifier: str
) -> dict[str, list[Outcome]]:
    """Run the judge and return the outcomes of every metric, keyed by metric name."""
    assert_judge_differs_from_agent()
    evaluation = evaluate(
        test_cases=list(test_cases),
        metrics=list(metrics),
        identifier=identifier,
        async_config=AsyncConfig(max_concurrent=JUDGE_CONCURRENCY),
        display_config=DisplayConfig(
            show_indicator=False,
            print_results=False,
            inspect_after_run=False,
            results_folder=str(EXPERIMENTS_DIR / "deepeval"),
        ),
        error_config=ErrorConfig(ignore_errors=True),
    )

    outcomes: dict[str, list[Outcome]] = {metric.__name__: [] for metric in metrics}
    for test_result in evaluation.test_results:
        for data in test_result.metrics_data or []:
            outcomes[data.name].append(
                Outcome(
                    golden_id=test_result.name,
                    passed=bool(data.success),
                    score=data.score,
                    detail=(data.error or data.reason or "")[:400],
                )
            )

    # A metric the judge never scored must count as a failure, not disappear.
    for name, scored in outcomes.items():
        scored_ids = {outcome.golden_id for outcome in scored}
        scored.extend(
            Outcome(golden_id=case.name, passed=False, detail="metric was not evaluated")
            for case in test_cases
            if case.name not in scored_ids
        )
    return outcomes
