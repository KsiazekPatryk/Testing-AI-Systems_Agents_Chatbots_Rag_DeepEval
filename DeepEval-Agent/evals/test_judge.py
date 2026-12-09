"""
Layer 3 — LLM judge. GEval "Correctness" grades every core golden against its
``expected_output`` using the rubric in metrics.py, including the unanswerable
ones, where the expected reply is to say "I don't know" and escalate.
"""

import pytest

from evals.golden_loader import golden_id
from evals.metrics import correctness_judge, evaluate_cases, to_test_case
from evals.thresholds import JUDGE

pytestmark = [pytest.mark.live, pytest.mark.judge]


def test_correctness_against_expected_output(core_goldens, core_results, report):
    judge = correctness_judge()
    outcomes = evaluate_cases(
        [to_test_case(golden, core_results[golden_id(golden)]) for golden in core_goldens],
        [judge],
        identifier="judge",
    )

    report.check("judge", judge.__name__, JUDGE, outcomes[judge.__name__])
