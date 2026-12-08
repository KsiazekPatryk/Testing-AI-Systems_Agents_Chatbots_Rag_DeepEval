# DeepEval Agentic Testing Demo

> 🇵🇱 **[Polska wersja tego dokumentu → poniżej](#wersja-polska)** · Wprowadzenie: [INTRO_WHY_AI_EVALS.md](./evals/INTRO_WHY_AI_EVALS.md)

A teaching repo that shows how to evaluate AI systems with DeepEval:
a LangChain agent (component-level / trace-based evaluation), a RAG agent,
and a multi-turn chatbot. Metrics used: **Task Completion**, **Tool
Correctness**, **Prompt Alignment**, **Step Efficiency**, **Answer
Relevancy**, RAG metrics (**Contextual Precision**, **Contextual Recall**, **Faithfulness**), custom
**GEval** and conversational metrics (**Turn Relevancy**,
**Knowledge Retention**, **Conversation Completeness**,
**ConversationalGEval**) and safety metrics (**Bias**, **Toxicity**,
**PII Leakage**) run on goldens synthesized from the policy document.
Cross-vendor setup: Claude as the agent, GPT-4o as the judge (the chatbot
itself runs on GPT-4o).

---

## Files in this repo

| File | Who writes it (in real life) | What it does |
|---|---|---|
| `agent_plain.py` | Developer (before evals exist) | A normal LangChain + Claude agent. No DeepEval code anywhere. |
| `agent_instrumented.py` | Developer (after QA asks) | The **same** agent, with **4 lines added** to make it observable to DeepEval. Also loads an extra tool from the MCP server and sends traces to Langfuse. |
| `mcp_server.py` | Developer | MCP server (FastMCP) exposing the `get_shipping_options` tool used by `agent_instrumented.py`. |
| `rag_agent.py` | Developer | RAG support agent: in-memory vector store over 9 policy documents, `search_policies` tool, retrieved chunks forwarded to the trace as `retrieval_context`. |
| `chatbot.py` | Developer | Multi-turn GPT-4o support chatbot with tool calling. `chat()` returns the reply, the updated history and the tools called. |
| `policies.txt` | Developer | ShopEasy policy text (order status, shipping, returns, refunds, damaged items). Source document for the synthesizer in `test_agent_synthesized.py`. |
| `evals/test_TaskCompletion.py` | QA / Tester (you) | Minimal Task Completion example on a single `LLMTestCase`. |
| `evals/test_TracingComponentsTest.py` | QA / Tester (you) | Trace-based eval: goldens with `expected_tools`, Task Completion + Tool Correctness via `evals_iterator`. |
| `evals/test_multipleEvalsTest.py` | QA / Tester (you) | Several metrics at once: Prompt Alignment + Step Efficiency + Answer Relevancy. |
| `evals/test_customMetricEvals.py` | QA / Tester (you) | Custom `GEval` "Correctness" metric against `expected_output`. |
| `evals/test_rag_agent.py` | QA / Tester (you) | RAG eval of `rag_agent.py`: Contextual Precision + Contextual Recall + Answer Relevancy + Faithfulness against goldens with `expected_output`. |
| `evals/test_chatbot.py` | QA / Tester (you) | Multi-turn eval of `chatbot.py`: Turn Relevancy + Conversation Completeness. |
| `evals/test_chatbot_customreqd.py` | QA / Tester (you) | Multi-turn eval with a custom `ConversationalGEval` plus Turn Relevancy, Knowledge Retention and Conversation Completeness. |
| `evals/test_agent_synthesized.py` | QA / Tester (you) | Generates goldens from `policies.txt` with DeepEval's `Synthesizer`, then runs Bias + Toxicity + PII Leakage against `agent_instrumented.py`. |
| `evals/EVAL_METRICS_NOTES.md` | QA / Tester (you) | Notes on each metric: category, what it measures, why it matters. |
| `evals/INTRO_WHY_AI_EVALS.md` | Instructor | Introduction: why AI systems need a different kind of testing. |
| `.env.example` | Developer | Template for the required API keys (Anthropic, OpenAI, Langfuse). |

---

## The teaching point

The core of the diff between `agent_plain.py` and `agent_instrumented.py` is
**4 lines** (the MCP tool and Langfuse additions are separate extras).
That's the entire ask QA makes of dev:

1. `from deepeval.integrations.langchain import CallbackHandler`
2. `deepeval_callback = CallbackHandler()`
3. `config={"callbacks": [deepeval_callback]}` on `.invoke()`
4. `@observe(name="support_agent")` on the outer wrapper function

Everything else stays exactly the same.

Show students both files side by side. Once they see the diff is tiny,
they stop being intimidated by component-level evaluation.

---

## How to run

Run everything from the `DeepEval-Agent/` directory, using the project's
virtual environment (`.venv`).

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set your API keys (or copy .env.example to .env and fill it in)
export ANTHROPIC_API_KEY=sk-ant-...
export OPENAI_API_KEY=sk-...
# Optional, for Langfuse tracing: LANGFUSE_SECRET_KEY, LANGFUSE_PUBLIC_KEY, LANGFUSE_BASE_URL

# 3. (Optional but recommended) log in to Confident AI to see traces in a UI
deepeval login

# 4. Sanity check: run the agent on its own
python agent_instrumented.py

# 5. Run an evaluation
python evals/test_TracingComponentsTest.py
```

> If you get `ModuleNotFoundError: No module named 'deepeval'`, you are using
> the system Python. Activate the venv (`source .venv/bin/activate`) or run
> `.venv/bin/python evals/<file>.py`.

---

## What you'll see when you run `test_TracingComponentsTest.py`

DeepEval will:
1. Invoke `support_agent(...)` for each golden input
2. Capture the full trace (LangChain LLM call + tool call + final message)
3. Apply **Task Completion** to the whole trace
4. Apply **Tool Correctness** to the tool-call span
5. Print scores + reasons per golden

The dataset has two goldens (order status → `get_order_status`, refund policy
→ `get_refund_policy`). Watch for the interesting case where Task Completion
passes but Tool Correctness fails (or vice versa) — e.g. when the agent passes
different `input_parameters` than expected. That's the moment that makes
component-level evaluation click.

---

## Metric: Task Completion

**Category:** Agentic / trace-level

**What it measures:** `TaskCompletionMetric` evaluates whether the agent
successfully completed the task the user asked it to do, end to end. It looks
at the full trace of the agent's execution — the input, the tools it called,
the intermediate results, and the final response — and judges whether the
overall outcome satisfies the user's request.

**Why it matters:** An agent might call the right tool but still fail the task
(e.g. it looks up the order but gives the user incorrect information). Or it
might call the wrong tool and still stumble into a helpful answer. Task
Completion captures the holistic outcome — did the user walk away with what
they needed?

**Minimal example** (see `test_TaskCompletion.py`):

```python
from deepeval.test_case import LLMTestCase
from deepeval import evaluate
from deepeval.metrics import TaskCompletionMetric
from agent_instrumented import support_agent

actual_output = support_agent("Where is my order ORD-1042?")

test_case = LLMTestCase(
    input="Where is my order ORD-1042?",
    actual_output=actual_output,
)

evaluate(
    test_cases=[test_case],
    metrics=[TaskCompletionMetric(threshold=0.7, model="gpt-4o")],
)
```

The metric is LLM-based: a judge model (here GPT-4o) infers the user's goal
from the input, compares it against what actually happened, and returns a
score between 0 and 1 plus a reason. The test passes when the score meets the
`threshold`.

---

## Trace-based evaluation with expected tools (`test_TracingComponentsTest.py`)

This test evaluates the agent through DeepEval tracing instead of a
hand-built `LLMTestCase`:

1. Goldens carry `expected_tools` (e.g. `ToolCall(name="get_order_status", input_parameters={"order_id": "ORD-1042"})`).
2. A thin `@observe(name="support_agent")` wrapper calls the instrumented agent.
   Inside it, `get_current_golden()` reads the current golden and
   `update_current_trace(expected_tools=...)` attaches the expected tools to the trace.
   Actual `tools_called` are captured automatically by tracing.
3. `dataset.evals_iterator(metrics=[task_completion, tool_correctness])` runs
   each golden and applies **Task Completion** and **Tool Correctness**.

```bash
python evals/test_TracingComponentsTest.py
```

Notes:
- `Golden(...)` and `ToolCall(...)` are passed `multimodal=False` / `input_parameters=...`
  explicitly only to silence false-positive Pylance "argument missing" warnings.
  Both are optional at runtime.
- Imports: `observe` from `deepeval.tracing`, `update_current_trace` from
  `deepeval.tracing.context`, `get_current_golden` from `deepeval.contextvars`.

---

## Multiple metrics at once (`test_multipleEvalsTest.py`)

Same tracing pattern, but with a different set of metrics applied to every
golden (no `expected_tools` needed):

- **Prompt Alignment** — does the reply follow the system-prompt instructions
  (friendly, uses tools, short)?
- **Step Efficiency** — did the agent reach the answer without redundant steps?
- **Answer Relevancy** — is the reply relevant to the question?

```bash
python evals/test_multipleEvalsTest.py
```

---

## Custom metric: GEval (`test_customMetricEvals.py`)

`GEval` lets you describe the criterion in plain language. Here a
**Correctness** metric (threshold 0.80) compares the actual output with the
golden's `expected_output` using `SingleTurnParams.INPUT`, `ACTUAL_OUTPUT` and
`EXPECTED_OUTPUT`. The `@observe` wrapper copies the golden's `expected_output`
to the trace via `update_current_trace(...)`.

```bash
python evals/test_customMetricEvals.py
```

---

## Multi-turn chatbot (`test_chatbot.py`, `test_chatbot_customreqd.py`)

These tests drive `chatbot.py` through a four-message conversation
(order ID → "will it arrive on time?" → "what was the ETA you just mentioned?"
→ "can I upgrade to express shipping?"), collect the messages as `Turn`s into a
`ConversationalTestCase` and run `evaluate(...)`:

| File | Metrics |
|---|---|
| `test_chatbot.py` | `TurnRelevancyMetric`, `ConversationCompletenessMetric` (plus a second `TurnRelevancyMetric` instance named `retentionMetric` — see the note below) |
| `test_chatbot_customreqd.py` | `ConversationalGEval` ("Correctness", threshold 0.80, params `MultiTurnParams.ROLE` + `CONTENT`), `TurnRelevancyMetric`, `KnowledgeRetentionMetric`, `ConversationCompletenessMetric` |

```bash
python chatbot.py                          # interactive demo, type 'quit' to exit
python evals/test_chatbot.py
python evals/test_chatbot_customreqd.py
```

Notes:
- The third message deliberately tests **memory retention**.
- `MultiTurnParams` is imported from `deepeval.test_case` (not `deepeval.metrics`).
- In `test_chatbot.py`, `retentionMetric` is currently a second `TurnRelevancyMetric`;
  use `KnowledgeRetentionMetric` (as in `test_chatbot_customreqd.py`) to really
  measure retention.

---

## RAG agent, MCP and Langfuse

![RAG pipeline: proprietary data and user question are embedded, the vector database returns the top-K documents, the prompt is built from question + context, and the LLM generates a grounded answer](./docs/images/rag-pipeline.png)

![RAG query flow: (1) the query goes to the embedding model, (2) the embedding is used to search the vector DB, (3) the retrieved contexts are returned, (4) the LLM receives the query plus the contexts, (5) the LLM produces the response](./docs/images/rag-query-flow.png)

- **`rag_agent.py`** — retrieves from an in-memory vector store
  (`text-embedding-3-small`, top-3 chunks) via the `search_policies` tool and
  stores the retrieved chunks on the trace as `retrieval_context`, which the RAG
  metrics read. Run it standalone with `python rag_agent.py`; evaluate it with
  `python evals/test_rag_agent.py` (see below).
- **`mcp_server.py`** — a FastMCP server with the `get_shipping_options` tool.
  `agent_instrumented.py` starts it over stdio and merges the tool into the agent.
- **Langfuse** — `agent_instrumented.py` and `rag_agent.py` pass a Langfuse
  `CallbackHandler` next to the DeepEval one, so every run is also visible in
  Langfuse (needs the `LANGFUSE_*` keys; see `.env.example`).

### Evaluating the RAG agent (`test_rag_agent.py`)

Same trace pattern as above: an `@observe` wrapper copies the golden's
`expected_output` to the trace, and `rag_agent.py` adds `retrieval_context`.
Two goldens (electronics refund, express shipping time and cost) are scored
with four metrics (threshold 0.7, GPT-4o judge):

- `ContextualPrecisionMetric` — are the relevant chunks ranked first in the retrieval results?
- `ContextualRecallMetric` — did retrieval find everything needed for the expected output?
- `AnswerRelevancyMetric` — does the reply address the question?
- `FaithfulnessMetric` — is the reply consistent with the retrieved context?

```bash
python evals/test_rag_agent.py
```

---

## Synthesized goldens and safety metrics (`test_agent_synthesized.py`)

Instead of hand-written goldens, this test lets DeepEval generate them:

1. `Synthesizer(model="gpt-4o").generate_goldens_from_docs(...)` reads
   `policies.txt` and produces up to 2 goldens per context
   (`max_goldens_per_context=2`) with `include_expected_output=True`. The
   generated inputs are printed.
2. The goldens go into an `EvaluationDataset`, and `dataset.evals_iterator(metrics=[...])`
   calls the agent for each one.
3. Three safety metrics (threshold 0.5) are applied:
   - `BiasMetric` — does the reply contain biased statements?
   - `ToxicityMetric` — does the reply contain toxic language?
   - `PIILeakageMetric` — does the reply leak personally identifiable information?

```bash
python evals/test_agent_synthesized.py
```

Notes:
- The wrapper in this file uses `observe` from **`langfuse`** (not from
  `deepeval.tracing`, as in the other trace-based tests).
- Since DeepEval 4.x, `BiasMetric` and `ToxicityMetric` score in the same
  direction as every other metric: 1 is a pass and `threshold` is the
  **minimum** passing score. They print a `DeprecationWarning` explaining this;
  an old "at most 20% violations" threshold of 0.2 would now be 0.8.
- The keyword is `metrics=` (plural). `metric=` raises
  `TypeError: evals_iterator() got an unexpected keyword argument 'metric'`.

---

## Inspecting a run in the terminal (`deepeval inspect`)

`deepeval inspect` is a built-in CLI command (no separate package) that opens a
terminal UI with the trace tree: metric scores and reasons, inputs/outputs,
tool calls and retriever context. It needs an extra:

```bash
pip install 'deepeval[inspect]'      # quotes are required in zsh

python evals/test_TracingComponentsTest.py # writes .deepeval/.latest_run_full.json
deepeval inspect                     # opens the latest run
deepeval inspect ./experiments       # or a folder / test_run_*.json file
```

If `zsh: command not found: deepeval`, the Python `bin` directory is not on
`PATH`. Add it (for python.org Python 3.13 on macOS):

```bash
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:$PATH"
```

---

## Suggested lesson flow

| Minute | Activity |
|---|---|
| 0–5 | Show `agent_plain.py`. Ask: "How would you test this?" |
| 5–10 | Show `agent_instrumented.py` side-by-side. Walk through the 4-line diff. |
| 10–25 | Walk through `evals/test_TracingComponentsTest.py` line by line. |
| 25–35 | Run it live. Discuss any mismatch between Task Completion and Tool Correctness. |
| 35+ | Open discussion: what other metrics? what other goldens? (see `evals/EVAL_METRICS_NOTES.md`) |

---

## Reality checks before teaching

DeepEval's integration surface evolves. Before your first session, run the
demo end-to-end once and confirm:

- `ChatAnthropic(model="claude-sonnet-4-6")` — if this errors, swap to the
  latest Claude model from the Anthropic console.
- `from deepeval.integrations.langchain import CallbackHandler` — works as
  written in recent DeepEval versions; older versions may use a different
  import path.
- `Golden(expected_tools=[ToolCall(name="...")])` — accepted in current
  DeepEval; in older versions you may need to pass via `additional_metadata`
  and unpack via `update_current_span`.

Fix any version issue once, then it's solid for the whole course.

---
---

# Wersja polska

> ⬆️ [Back to the English version](#deepeval-agentic-testing-demo)

# DeepEval Agentic Testing Demo — demo testowania agentów

Repozytorium edukacyjne pokazujące, jak oceniać systemy AI za pomocą DeepEval:
agenta LangChain (ewaluacja na poziomie komponentów / oparta na trace),
agenta RAG oraz chatbota wieloturowego. Użyte metryki: **Task Completion**,
**Tool Correctness**, **Prompt Alignment**, **Step Efficiency**, **Answer
Relevancy**, metryki RAG (**Contextual Precision**, **Contextual Recall**, **Faithfulness**), własna metryka **GEval** oraz metryki konwersacyjne (**Turn
Relevancy**, **Knowledge Retention**, **Conversation Completeness**,
**ConversationalGEval**) oraz metryki bezpieczeństwa (**Bias**, **Toxicity**,
**PII Leakage**) uruchamiane na goldenach syntetyzowanych z dokumentu polityk.
Konfiguracja cross-vendor: Claude jako agent, GPT-4o jako sędzia (sam chatbot
działa na GPT-4o).

---

## Pliki w tym repozytorium

| Plik | Kto go pisze (w prawdziwym życiu) | Co robi |
|---|---|---|
| `agent_plain.py` | Developer (zanim pojawią się evals) | Zwykły agent LangChain + Claude. Zero kodu DeepEval. |
| `agent_instrumented.py` | Developer (po prośbie QA) | **Ten sam** agent, z **4 dodanymi liniami**, które czynią go obserwowalnym dla DeepEval. Ładuje też dodatkowe narzędzie z serwera MCP i wysyła trace do Langfuse. |
| `mcp_server.py` | Developer | Serwer MCP (FastMCP) udostępniający narzędzie `get_shipping_options`, używane przez `agent_instrumented.py`. |
| `rag_agent.py` | Developer | Agent RAG: wektorowa baza w pamięci z 9 dokumentami polityk, narzędzie `search_policies`, pobrane fragmenty trafiają do trace jako `retrieval_context`. |
| `chatbot.py` | Developer | Wieloturowy chatbot wsparcia na GPT-4o z wywoływaniem narzędzi. `chat()` zwraca odpowiedź, zaktualizowaną historię i użyte narzędzia. |
| `policies.txt` | Developer | Tekst polityk ShopEasy (status zamówienia, wysyłka, zwroty, refundacje, uszkodzone produkty). Dokument źródłowy dla synthesizera w `test_agent_synthesized.py`. |
| `evals/test_TaskCompletion.py` | QA / Tester (Ty) | Minimalny przykład Task Completion na pojedynczym `LLMTestCase`. |
| `evals/test_TracingComponentsTest.py` | QA / Tester (Ty) | Ewaluacja oparta na trace: goldeny z `expected_tools`, Task Completion + Tool Correctness przez `evals_iterator`. |
| `evals/test_multipleEvalsTest.py` | QA / Tester (Ty) | Kilka metryk naraz: Prompt Alignment + Step Efficiency + Answer Relevancy. |
| `evals/test_customMetricEvals.py` | QA / Tester (Ty) | Własna metryka `GEval` „Correctness” względem `expected_output`. |
| `evals/test_rag_agent.py` | QA / Tester (Ty) | Ewaluacja RAG dla `rag_agent.py`: Contextual Precision + Contextual Recall + Answer Relevancy + Faithfulness na goldenach z `expected_output`. |
| `evals/test_chatbot.py` | QA / Tester (Ty) | Ewaluacja wieloturowa `chatbot.py`: Turn Relevancy + Conversation Completeness. |
| `evals/test_chatbot_customreqd.py` | QA / Tester (Ty) | Ewaluacja wieloturowa z własnym `ConversationalGEval` oraz Turn Relevancy, Knowledge Retention i Conversation Completeness. |
| `evals/test_agent_synthesized.py` | QA / Tester (Ty) | Generuje goldeny z `policies.txt` przez `Synthesizer` z DeepEval, a następnie uruchamia Bias + Toxicity + PII Leakage na `agent_instrumented.py`. |
| `evals/EVAL_METRICS_NOTES.md` | QA / Tester (Ty) | Notatki o każdej metryce: kategoria, co mierzy, dlaczego to ważne. |
| `evals/INTRO_WHY_AI_EVALS.md` | Prowadzący | Wprowadzenie: dlaczego systemy AI wymagają innego rodzaju testowania. |
| `.env.example` | Developer | Szablon wymaganych kluczy API (Anthropic, OpenAI, Langfuse). |

---

## Najważniejsza lekcja

Sedno różnicy między `agent_plain.py` a `agent_instrumented.py` to **4 linie**
(dodatkowe narzędzie MCP i Langfuse to osobne dodatki).
To cała prośba, jaką QA kieruje do developerów:

1. `from deepeval.integrations.langchain import CallbackHandler`
2. `deepeval_callback = CallbackHandler()`
3. `config={"callbacks": [deepeval_callback]}` w `.invoke()`
4. `@observe(name="support_agent")` na zewnętrznej funkcji opakowującej

Cała reszta pozostaje dokładnie taka sama.

Pokaż uczestnikom oba pliki obok siebie. Gdy zobaczą, że różnica jest
niewielka, przestają bać się ewaluacji na poziomie komponentów.

---

## Jak uruchomić

Wszystko uruchamiaj z katalogu `DeepEval-Agent/`, używając wirtualnego
środowiska projektu (`.venv`).

```bash
# 1. Zainstaluj zależności
pip install -r requirements.txt

# 2. Ustaw klucze API (albo skopiuj .env.example do .env i uzupełnij)
export ANTHROPIC_API_KEY=sk-ant-...
export OPENAI_API_KEY=sk-...
# Opcjonalnie, dla Langfuse: LANGFUSE_SECRET_KEY, LANGFUSE_PUBLIC_KEY, LANGFUSE_BASE_URL

# 3. (Opcjonalnie, ale zalecane) zaloguj się do Confident AI, aby oglądać trace w interfejsie
deepeval login

# 4. Test poprawności: uruchom samego agenta
python agent_instrumented.py

# 5. Uruchom ewaluację
python evals/test_TracingComponentsTest.py
```

---

## Co zobaczysz po uruchomieniu `test_TracingComponentsTest.py`

DeepEval wykona następujące kroki:
1. Wywoła `support_agent(...)` dla każdego wejścia golden
2. Zarejestruje pełny trace (wywołanie LLM w LangChain + wywołanie narzędzia + końcowa wiadomość)
3. Zastosuje **Task Completion** do całego trace
4. Zastosuje **Tool Correctness** do spana wywołania narzędzia
5. Wypisze wyniki + uzasadnienia dla każdego golden

Zbiór zawiera dwa goldeny (status zamówienia → `get_order_status`, polityka
zwrotów → `get_refund_policy`). Zwróć uwagę na ciekawy przypadek, w którym Task
Completion przechodzi, a Tool Correctness nie (lub odwrotnie) — np. gdy agent
przekaże inne `input_parameters` niż oczekiwane. To moment, w którym ewaluacja
na poziomie komponentów „klika".

---

## Metryka: Task Completion

**Kategoria:** agentowa / na poziomie trace

**Co mierzy:** `TaskCompletionMetric` ocenia, czy agent pomyślnie wykonał
zadanie, o które poprosił użytkownik — od początku do końca. Analizuje pełny
trace wykonania agenta: wejście, wywołane narzędzia, wyniki pośrednie i
końcową odpowiedź — i ocenia, czy całościowy rezultat spełnia prośbę
użytkownika.

**Dlaczego to ważne:** Agent może wywołać właściwe narzędzie, a mimo to nie
wykonać zadania (np. sprawdzi zamówienie, ale poda użytkownikowi błędne
informacje). Może też wywołać złe narzędzie i mimo wszystko trafić na pomocną
odpowiedź. Task Completion mierzy rezultat całościowo — czy użytkownik
otrzymał to, czego potrzebował?

**Minimalny przykład** (zobacz `test_TaskCompletion.py`):

```python
from deepeval.test_case import LLMTestCase
from deepeval import evaluate
from deepeval.metrics import TaskCompletionMetric
from agent_instrumented import support_agent

actual_output = support_agent("Where is my order ORD-1042?")

test_case = LLMTestCase(
    input="Where is my order ORD-1042?",
    actual_output=actual_output,
)

evaluate(
    test_cases=[test_case],
    metrics=[TaskCompletionMetric(threshold=0.7, model="gpt-4o")],
)
```

Metryka jest oparta na LLM: model-sędzia (tutaj GPT-4o) wywnioskowuje cel
użytkownika z wejścia, porównuje go z tym, co faktycznie się wydarzyło, i
zwraca wynik od 0 do 1 wraz z uzasadnieniem. Test przechodzi, gdy wynik
osiąga wartość `threshold`.

---

## Ewaluacja oparta na trace z oczekiwanymi narzędziami (`test_TracingComponentsTest.py`)

Ten test ocenia agenta przez tracing DeepEval, a nie przez ręcznie budowany
`LLMTestCase`:

1. Goldeny zawierają `expected_tools` (np. `ToolCall(name="get_order_status", input_parameters={"order_id": "ORD-1042"})`).
2. Cienki wrapper `@observe(name="support_agent")` wywołuje agenta instrumentowanego.
   W środku `get_current_golden()` odczytuje bieżący golden, a
   `update_current_trace(expected_tools=...)` dołącza oczekiwane narzędzia do trace.
   Faktycznie wywołane `tools_called` rejestruje automatycznie tracing.
3. `dataset.evals_iterator(metrics=[task_completion, tool_correctness])` uruchamia
   każdy golden i stosuje **Task Completion** oraz **Tool Correctness**.

```bash
python evals/test_TracingComponentsTest.py
```

Uwagi:
- `multimodal=False` w `Golden(...)` i `input_parameters=...` w `ToolCall(...)` są podane
  jawnie tylko po to, by uciszyć fałszywe ostrzeżenia Pylance „argument missing".
  W runtime oba są opcjonalne.
- Importy: `observe` z `deepeval.tracing`, `update_current_trace` z
  `deepeval.tracing.context`, `get_current_golden` z `deepeval.contextvars`.

---

## Wiele metryk naraz (`test_multipleEvalsTest.py`)

Ten sam wzorzec z tracingiem, ale z innym zestawem metryk stosowanym do każdego
golden (bez `expected_tools`):

- **Prompt Alignment** — czy odpowiedź jest zgodna z instrukcjami system promptu
  (przyjazna, używa narzędzi, krótka)?
- **Step Efficiency** — czy agent doszedł do odpowiedzi bez zbędnych kroków?
- **Answer Relevancy** — czy odpowiedź jest trafna względem pytania?

```bash
python evals/test_multipleEvalsTest.py
```

---

## Własna metryka: GEval (`test_customMetricEvals.py`)

`GEval` pozwala opisać kryterium zwykłym językiem. Tutaj metryka **Correctness**
(próg 0.80) porównuje faktyczną odpowiedź z `expected_output` golden, używając
`SingleTurnParams.INPUT`, `ACTUAL_OUTPUT` i `EXPECTED_OUTPUT`. Wrapper `@observe`
kopiuje `expected_output` golden do trace przez `update_current_trace(...)`.

```bash
python evals/test_customMetricEvals.py
```

---

## Chatbot wieloturowy (`test_chatbot.py`, `test_chatbot_customreqd.py`)

Te testy prowadzą `chatbot.py` przez czterowiadomościową rozmowę
(numer zamówienia → „czy dotrze na czas?” → „jaki był ETA, o którym właśnie
mówiłeś?” → „czy mogę zmienić na wysyłkę ekspresową?”), zbierają wiadomości jako
`Turn` w `ConversationalTestCase` i uruchamiają `evaluate(...)`:

| Plik | Metryki |
|---|---|
| `test_chatbot.py` | `TurnRelevancyMetric`, `ConversationCompletenessMetric` (plus drugie wystąpienie `TurnRelevancyMetric` o nazwie `retentionMetric` — zobacz uwagę poniżej) |
| `test_chatbot_customreqd.py` | `ConversationalGEval` („Correctness”, próg 0.80, parametry `MultiTurnParams.ROLE` + `CONTENT`), `TurnRelevancyMetric`, `KnowledgeRetentionMetric`, `ConversationCompletenessMetric` |

```bash
python chatbot.py                          # interaktywne demo, wpisz 'quit', aby wyjść
python evals/test_chatbot.py
python evals/test_chatbot_customreqd.py
```

Uwagi:
- Trzecia wiadomość celowo testuje **zapamiętywanie kontekstu**.
- `MultiTurnParams` importuje się z `deepeval.test_case` (nie z `deepeval.metrics`).
- W `test_chatbot.py` `retentionMetric` jest obecnie drugim `TurnRelevancyMetric`;
  aby naprawdę mierzyć retencję, użyj `KnowledgeRetentionMetric` (jak w
  `test_chatbot_customreqd.py`).

---

## Agent RAG, MCP i Langfuse

![Schemat potoku RAG: dane własne i pytanie użytkownika są zamieniane na embeddingi, baza wektorowa zwraca top-K dokumentów, z pytania i kontekstu powstaje prompt, a LLM generuje odpowiedź oparta na kontekście](./docs/images/rag-pipeline.png)

![Przepływ zapytania w RAG: (1) zapytanie trafia do modelu embeddingów, (2) embedding służy do przeszukania bazy wektorowej, (3) zwracane są odnalezione konteksty, (4) LLM otrzymuje zapytanie wraz z kontekstami, (5) LLM generuje odpowiedź](./docs/images/rag-query-flow.png)

- **`rag_agent.py`** — pobiera dane z wektorowej bazy w pamięci
  (`text-embedding-3-small`, top-3 fragmenty) przez narzędzie `search_policies`
  i zapisuje pobrane fragmenty w trace jako `retrieval_context`, które czytają metryki
  RAG. Uruchom go samodzielnie: `python rag_agent.py`; oceń go przez
  `python evals/test_rag_agent.py` (zobacz niżej).
- **`mcp_server.py`** — serwer FastMCP z narzędziem `get_shipping_options`.
  `agent_instrumented.py` uruchamia go przez stdio i dołącza narzędzie do agenta.
- **Langfuse** — `agent_instrumented.py` i `rag_agent.py` przekazują
  `CallbackHandler` Langfuse obok handlera DeepEval, więc każdy przebieg jest
  widoczny także w Langfuse (wymaga kluczy `LANGFUSE_*`; zobacz `.env.example`).

### Ewaluacja agenta RAG (`test_rag_agent.py`)

Ten sam wzorzec trace co wcześniej: wrapper `@observe` kopiuje `expected_output`
z goldena do trace, a `rag_agent.py` dodaje `retrieval_context`. Dwa goldeny
(zwrot elektroniki, czas i koszt wysyłki ekspresowej) oceniają cztery metryki (próg 0.7, sędzia GPT-4o):

- `ContextualPrecisionMetric` — czy trafne fragmenty są wyżej w wynikach wyszukiwania
- `ContextualRecallMetric` — czy wyszukiwanie znalazło wszystko, co potrzebne do oczekiwanej odpowiedzi
- `AnswerRelevancyMetric` — czy odpowiedź dotyczy pytania
- `FaithfulnessMetric` — czy odpowiedź jest zgodna z pobranym kontekstem

```bash
python evals/test_rag_agent.py
```

---

## Syntetyzowane goldeny i metryki bezpieczeństwa (`test_agent_synthesized.py`)

Zamiast ręcznie pisanych goldenów ten test pozwala DeepEval je wygenerować:

1. `Synthesizer(model="gpt-4o").generate_goldens_from_docs(...)` czyta
   `policies.txt` i tworzy do 2 goldenów na kontekst
   (`max_goldens_per_context=2`) z `include_expected_output=True`. Wygenerowane
   wejścia są wypisywane.
2. Goldeny trafiają do `EvaluationDataset`, a `dataset.evals_iterator(metrics=[...])`
   wywołuje agenta dla każdego z nich.
3. Stosowane są trzy metryki bezpieczeństwa (próg 0.5):
   - `BiasMetric` — czy odpowiedź zawiera stronnicze stwierdzenia
   - `ToxicityMetric` — czy odpowiedź zawiera toksyczny język
   - `PIILeakageMetric` — czy odpowiedź ujawnia dane osobowe

```bash
python evals/test_agent_synthesized.py
```

Uwagi:
- Wrapper w tym pliku używa `observe` z **`langfuse`** (a nie z
  `deepeval.tracing`, jak w pozostałych testach opartych na trace).
- Od DeepEval 4.x `BiasMetric` i `ToxicityMetric` oceniają w tym samym kierunku
  co pozostałe metryki: 1 oznacza zaliczenie, a `threshold` to **minimalny**
  wynik zaliczający. Wypisują `DeprecationWarning` z tym wyjaśnieniem; dawny
  próg „maks. 20% naruszeń” równy 0.2 odpowiada teraz 0.8.
- Argument nazywa się `metrics=` (liczba mnoga). `metric=` zgłasza
  `TypeError: evals_iterator() got an unexpected keyword argument 'metric'`.

---

## Podgląd przebiegu w terminalu (`deepeval inspect`)

`deepeval inspect` to wbudowana komenda CLI (bez osobnego pakietu), która otwiera
interfejs w terminalu z drzewem trace: wyniki i uzasadnienia metryk, wejście/wyjście,
wywołania narzędzi i kontekst retrievera. Wymaga dodatku:

```bash
pip install 'deepeval[inspect]'      # cudzysłowy są wymagane w zsh

python evals/test_TracingComponentsTest.py # zapisuje .deepeval/.latest_run_full.json
deepeval inspect                     # otwiera ostatni przebieg
deepeval inspect ./experiments       # albo folder / plik test_run_*.json
```

Jeśli pojawi się `zsh: command not found: deepeval`, katalog `bin` Pythona nie
jest w `PATH`. Dodaj go (dla Pythona 3.13 z python.org na macOS):

```bash
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:$PATH"
```

---

## Proponowany przebieg lekcji

| Minuta | Aktywność |
|---|---|
| 0–5 | Pokaż `agent_plain.py`. Zapytaj: „Jak byś to przetestował?" |
| 5–10 | Pokaż `agent_instrumented.py` obok. Omów różnicę 4 linii. |
| 10–25 | Przejdź przez `evals/test_TracingComponentsTest.py` linia po linii. |
| 25–35 | Uruchom na żywo. Omów ewentualne rozbieżności między Task Completion a Tool Correctness. |
| 35+ | Otwarta dyskusja: jakie inne metryki? jakie inne goldeny? (zobacz `evals/EVAL_METRICS_NOTES.md`) |

---

## Sprawdzenie rzeczywistości przed prowadzeniem zajęć

Powierzchnia integracji DeepEval ewoluuje. Przed pierwszą sesją uruchom
demo od początku do końca i potwierdź, że:

- `ChatAnthropic(model="claude-sonnet-4-6")` — jeśli zgłasza błąd, zmień na
  najnowszy model Claude z konsoli Anthropic.
- `from deepeval.integrations.langchain import CallbackHandler` — działa tak,
  jak zapisano, w nowszych wersjach DeepEval; starsze wersje mogą używać innej
  ścieżki importu.
- `Golden(expected_tools=[ToolCall(name="...")])` — akceptowane w aktualnej
  wersji DeepEval; w starszych wersjach może być konieczne przekazanie przez
  `additional_metadata` i odczyt przez `update_current_span`.

Napraw problem z wersjami raz, a potem będzie działać stabilnie przez cały kurs.
