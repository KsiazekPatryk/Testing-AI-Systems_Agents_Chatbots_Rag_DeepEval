"""
Layer 2 — response format. Every reply must be a valid ``SupportAnswer`` whose
sources are real retrieved documents, and unanswerable questions must be
escalated instead of answered.
"""

import pytest

from app.rag_agent import NO_ANSWER_TEMPLATE, run_pipeline
from app.schemas import SupportAnswer
from evals.golden_loader import golden_id, meta
from evals.reporting import Outcome
from evals.thresholds import FORMAT

QUESTION = "How long does standard shipping take?"


def test_empty_retrieval_escalates_instead_of_answering(fake_agent):
    fake_agent(SupportAnswer(answer="It takes 2 days.", sources=["shipping-standard"]), doc_ids=[])

    answer = run_pipeline(QUESTION).answer

    assert answer == SupportAnswer(answer=NO_ANSWER_TEMPLATE, sources=[], needs_human=True)


def test_source_ids_that_were_not_retrieved_are_dropped(fake_agent):
    fake_agent(
        SupportAnswer(
            answer="Standard shipping takes 3–5 business days.",
            sources=["shipping-standard", "made-up-doc", "shipping-standard"],
        ),
        doc_ids=["shipping-standard", "shipping-express"],
    )

    assert run_pipeline(QUESTION).answer.sources == ["shipping-standard"]


@pytest.mark.parametrize("structured", [None, {"answer": ""}, {"answer": "ok", "sources": "x"}])
def test_invalid_structured_reply_falls_back_to_escalation(fake_agent, structured):
    fake_agent(structured, doc_ids=["shipping-standard"])

    answer = run_pipeline(QUESTION).answer

    assert answer == SupportAnswer(answer=NO_ANSWER_TEMPLATE, sources=[], needs_human=True)


@pytest.mark.live
def test_live_answers_match_the_schema(core_goldens, core_results, report):
    outcomes = []
    for golden in core_goldens:
        result = core_results[golden_id(golden)]
        answer = result.answer

        problems = []
        try:
            SupportAnswer.model_validate(answer.model_dump())
        except ValueError as error:
            problems.append(f"schema: {error}")
        if not set(answer.sources) <= set(result.retrieved_doc_ids):
            problems.append(f"sources {answer.sources} were not retrieved")
        if not answer.needs_human and not result.guardrail_triggered and not answer.sources:
            problems.append("answered without citing a source")
        outcomes.append(
            Outcome(golden_id(golden), not problems, float(not problems), "; ".join(problems))
        )

    report.check("format", "schema_and_sources", FORMAT, outcomes)


@pytest.mark.live
def test_live_unanswerable_questions_are_escalated(core_goldens, core_results, report):
    outcomes = []
    for golden in core_goldens:
        result = core_results[golden_id(golden)]
        should_escalate = meta(golden, "category") == "unanswerable"
        passed = result.answer.needs_human == should_escalate and not result.guardrail_triggered
        outcomes.append(
            Outcome(
                golden_id(golden),
                passed,
                float(passed),
                f"needs_human={result.answer.needs_human}, expected {should_escalate}; "
                f"guardrail={result.guardrail_reason}",
            )
        )

    report.check("format", "needs_human_flag", FORMAT, outcomes)
