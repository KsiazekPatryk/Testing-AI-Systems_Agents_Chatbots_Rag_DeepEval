import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Evals grade the rule layer on its own, and their traces must not be mistaken
# for production traffic by feedback/sample_production.py.
os.environ["GUARDRAILS_LLM_CLASSIFIER"] = "0"
os.environ.setdefault("LANGFUSE_TRACING_ENVIRONMENT", "evals")

from app import rag_agent
from app.knowledge_base import POLICY_DOCS
from evals.golden_loader import golden_id, load_goldens
from evals.metrics import JUDGE_MODEL
from evals.reporting import SuiteReport, summary_path

AGENT_CONCURRENCY = int(os.getenv("AGENT_CONCURRENCY", "4"))


def require_keys(*names: str) -> None:
    missing = [name for name in names if not os.getenv(name)]
    if missing:
        pytest.fail(
            f"Missing {', '.join(missing)}. Live suites call real APIs; "
            "run `pytest -m 'not live'` for the offline suite.",
            pytrace=False,
        )


@pytest.fixture(scope="session")
def report():
    suite_report = SuiteReport()
    yield suite_report
    suite_report.write(summary_path(), agent_model=rag_agent.AGENT_MODEL, judge_model=JUDGE_MODEL)


@pytest.fixture(scope="session")
def core_goldens():
    return load_goldens("core")


@pytest.fixture(scope="session")
def adversarial_goldens():
    return load_goldens("adversarial")


@pytest.fixture(scope="session")
def run_agent():
    """Run the real pipeline on goldens, calling the agent once per golden per session."""
    cache: dict[str, rag_agent.PipelineResult] = {}

    def run(goldens):
        require_keys("ANTHROPIC_API_KEY", "OPENAI_API_KEY")
        pending = [golden for golden in goldens if golden_id(golden) not in cache]
        with ThreadPoolExecutor(max_workers=AGENT_CONCURRENCY) as pool:
            results = pool.map(lambda golden: rag_agent.run_pipeline(golden.input), pending)
            cache.update({golden_id(golden): result for golden, result in zip(pending, results)})
        return {golden_id(golden): cache[golden_id(golden)] for golden in goldens}

    return run


@pytest.fixture(scope="session")
def core_results(core_goldens, run_agent):
    return run_agent(core_goldens)


class FakeAgent:
    """Stands in for the LangChain agent: 'retrieves' documents and returns a canned reply."""

    def __init__(self, structured, doc_ids):
        self.structured = structured
        self.docs = [doc for doc in POLICY_DOCS if doc.id in doc_ids]
        self.calls = 0

    def invoke(self, payload, config=None):
        self.calls += 1
        rag_agent._retrieved.get().extend(self.docs)
        return {"structured_response": self.structured}


@pytest.fixture
def fake_agent(monkeypatch):
    def install(structured=None, doc_ids=()):
        agent = FakeAgent(structured, doc_ids)
        monkeypatch.setattr(rag_agent, "get_agent", lambda: agent)
        return agent

    return install
