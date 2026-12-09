# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Setup

```bash
pip install -r requirements.txt      # versions are pinned; DeepEval 4.3.7
cp .env.example .env                 # ANTHROPIC_API_KEY, OPENAI_API_KEY, optional LANGFUSE_*
```

Run every command from `DeepEval-Agent/`. Modules are run with `python -m`, so
`app`, `evals` and `feedback` import each other as packages.

## Running

```bash
python -m app.rag_agent "What is the return policy for electronics?"

pytest -m "not live"                 # offline suite: guardrails, format, tooling (no API calls)
pytest -m live                       # agent + embeddings + LLM judge (about $1)
pytest -m "live and not judge"       # live agent and retrieval, no judge
EVALS_LIMIT=5 pytest -m live         # smoke run on 5 goldens per set
python -m evals.report experiments/summary.json

python -m evals.test_agent_synthesized --per-doc 2     # generate goldens/synthesized.json
python -m feedback.sample_production --days 7          # Langfuse traces -> feedback/review_queue.csv
python -m feedback.promote_failures --dry-run          # reviewed failures -> goldens
```

Never run `pytest demos`: the files in `demos/evals/` are scripts that call LLMs
at import time. `pytest.ini` excludes them.

## Project structure

| Path | Purpose |
|---|---|
| `app/knowledge_base.py` | The only source of policy facts. `POLICY_DOCS` are LangChain `Document`s with `id` and `metadata["category"]`. Lazy `InMemoryVectorStore`; `retrieve()` drops hits below `MIN_RELEVANCE`. |
| `app/guardrails.py` | `check_input`, `check_output`, `mask_pii`, `SAFE_TEMPLATE`, `GuardResult`. Rule layer plus an optional LLM classifier (`GUARDRAILS_LLM_CLASSIFIER=1`). |
| `app/schemas.py` | `SupportAnswer(answer, sources, needs_human)`. |
| `app/rag_agent.py` | Orchestrator. `run_pipeline()` returns a `PipelineResult` (answer + guardrail details + retrieved docs); `rag_support_agent()` returns only the `SupportAnswer`. |
| `goldens/*.json` | `core`, `adversarial`, `synthesized`. Tests load them through `evals/golden_loader.py`; never define goldens in test code. |
| `evals/thresholds.py` | `Gate(min_score, min_pass_rate)` per class of metric. |
| `evals/metrics.py` | Metric factory, GEval rubric, `JUDGE_MODEL`, `evaluate_cases()`. |
| `evals/retrieval_metrics.py` | `precision_at_k`, `recall_at_k` (no LLM). |
| `evals/reporting.py`, `evals/report.py` | Pass-rate gate and `experiments/summary.json`; Markdown report with baseline comparison. |
| `evals/test_*.py` | `test_goldens`, `test_guardrails` (offline); `test_format` (offline + live); `test_retrieval`, `test_generation`, `test_judge`, `test_agent_synthesized` (live). |
| `feedback/` | `sample_production.py`, `review_queue.csv`, `promote_failures.py`. |
| `../README.md` | Repository README at the root (EN + PL, same structure in both): project description, tech stack, architecture, test types, feedback loop, run instructions, limits. Keep it in sync with `docs/TECHNICAL.md`, which holds the full detail. |
| `docs/TECHNICAL.md` | Technical reference (EN + PL): layout, guardrail rules, metric table, CI setup, feedback scripts. |
| `demos/` | Legacy teaching demos (`agent_plain.py`, `agent_instrumented.py`, `chatbot.py`, `mcp_server.py`, `demos/evals/`). Outside the pipeline and CI; see `demos/README.md`. |
| `../.github/workflows/evals.yml` | CI: fast suite, full suite, `Evals gate`. Lives at the repository root. |

## Architecture

**Pipeline** (`app/rag_agent.py`):

```
check_input -> blocked: SAFE_TEMPLATE (no LLM call)
            -> allowed: agent.invoke (Claude + search_policies, response_format=SupportAnswer)
                 -> nothing retrieved: NO_ANSWER_TEMPLATE, needs_human=True
                 -> check_output -> blocked: SAFE_TEMPLATE
                                 -> allowed: SupportAnswer
```

**Models.** The agent is Claude Sonnet 4.6 (`AGENT_MODEL`); the judge is GPT-4o
(`JUDGE_MODEL`). `evaluate_cases()` raises if they are the same model. Embeddings
are OpenAI `text-embedding-3-small`.

**Lazy construction.** The vector store, the agent and the callbacks are built
on first use, so importing `app` needs no API key and the offline suite can
replace the agent with the `fake_agent` fixture from `evals/conftest.py`.

**Retrieved documents** are collected per request in a `ContextVar` that the
`search_policies` tool appends to. Do not go back to a module-level global.

**Tracing.** `_observed_pipeline` is wrapped in DeepEval's `@observe` and calls
`update_current_trace(output, retrieval_context, metadata)`. When the
`LANGFUSE_*` keys are set, `run_pipeline` opens a Langfuse span around it and
updates that span through its handle. `get_client().update_current_span()` does
not work there: inside DeepEval's `@observe` the current OpenTelemetry span
belongs to DeepEval.

**Evaluation pattern.** Suites do not use `evals_iterator()` or `assert_test()`.
They run the pipeline once per golden (session fixture `core_results`), build
`LLMTestCase`s from `SupportAnswer.answer` and call `evaluate()`, then
`report.check(suite, metric, gate, outcomes)` asserts the pass rate. Add a new
metric by adding a factory to `metrics.py`, a `Gate` to `thresholds.py` and one
`report.check` call.

**Markers.** `live` = needs API keys; `judge` = also uses the LLM judge. Tests
without a marker must stay offline, because CI runs them on every pull request
without secrets.

## Conventions

- Policy facts change only in `app/knowledge_base.py`; then update the affected
  `expected_output`s in `goldens/core.json`.
- Golden JSON files are written with `json.dumps(indent=2, ensure_ascii=False)`
  so that `promote_failures.py` and the Synthesizer CLI produce small diffs.
- `expected_doc_ids: []` means "unanswerable"; a missing key means "not
  annotated yet" and is allowed only for goldens with `origin: production`.
- Eval runs set `LANGFUSE_TRACING_ENVIRONMENT=evals`; `sample_production.py`
  skips that environment.

## Library notes

- **Langfuse 5.3** has no trace-listing endpoint. `sample_production.py` reads
  root observations with `api.observations.get_many(is_root_observation=True)`
  and scores with `api.scores.get_many(fields="subject")`.
- **DeepEval 4.3.7** has no `deepeval.guardrails` module. `BiasMetric` and
  `ToxicityMetric` score like every other metric: 1 is a pass and `threshold` is
  the minimum.
- **LangChain 1.5**: `create_agent(..., response_format=SupportAnswer)` puts the
  parsed object in `state["structured_response"]`.
