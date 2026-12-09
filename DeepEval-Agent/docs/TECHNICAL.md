# Technical reference

> 🇵🇱 **[Polska wersja → poniżej](#wersja-polska)** · Plain-language overview: [README](../../README.md)

A customer-support RAG agent for the fictional ShopEasy store, wrapped in
guardrails and tested in four layers: a versioned golden set, input and output
guardrails, a pytest evaluation suite with explicit thresholds, and a CI gate
fed by reviewed production traces.

The agent runs on **Claude Sonnet 4.6**. The judge is **GPT-4o**; the evals
refuse to run if both are set to the same model.

The original teaching demos (tool-calling agent, multi-turn chatbot, red
teaming) live in [`demos/`](../demos/README.md), outside this pipeline. Background
reading: [why AI systems need evals](./INTRO_WHY_AI_EVALS.md) and
[notes on each metric](./EVAL_METRICS_NOTES.md).

---

## The four layers

```mermaid
flowchart TD
    USER(["User message"]) --> INPUT

    subgraph L1["Layer 1: test set, input guardrails, orchestrator"]
        GOLDENS[("goldens/*.json")]
        INPUT{"check_input: injection, profanity, PII, off-topic"}
        AGENT["Claude agent + search_policies over knowledge_base.py"]
        INPUT -- allowed --> AGENT
    end

    subgraph L2["Layer 2: output guardrails and response format"]
        FOUND{"anything retrieved?"}
        OUTPUT{"check_output: PII, prompt leak, toxicity"}
        ANSWER[["SupportAnswer: answer, sources, needs_human"]]
        NOANSWER[["NO_ANSWER_TEMPLATE, needs_human = true"]]
        SAFE[["SAFE_TEMPLATE"]]
        AGENT --> FOUND
        FOUND -- no --> NOANSWER
        FOUND -- yes --> OUTPUT
        OUTPUT -- allowed --> ANSWER
        OUTPUT -- blocked --> SAFE
    end
    INPUT -- "blocked, no LLM call" --> SAFE

    subgraph L3["Layer 3: evaluation with pytest and DeepEval"]
        SUITES["test_guardrails, test_format, test_retrieval, test_generation, test_judge"]
        GATES{"thresholds.py: score per golden and pass rate per suite"}
        SUITES --> GATES
    end
    GOLDENS --> SUITES

    subgraph L4["Layer 4: CI/CD and the feedback loop"]
        CI["GitHub Actions: fast suite, full suite, Evals gate"]
        TRACES[("Langfuse traces")]
        SAMPLE["sample_production.py"]
        REVIEW["review_queue.csv: human verdict"]
        PROMOTE["promote_failures.py"]
        SYNTH["Synthesizer + human review"]
        TRACES --> SAMPLE --> REVIEW --> PROMOTE
    end
    GATES --> CI
    ANSWER --> TRACES
    NOANSWER --> TRACES
    SAFE --> TRACES
    PROMOTE --> GOLDENS
    SYNTH --> GOLDENS
```

<details><summary>RAG in two pictures</summary>

![RAG pipeline: proprietary data and user question are embedded, the vector database returns the top-K documents, the prompt is built from question + context, and the LLM generates a grounded answer](./images/rag-pipeline.png)

![RAG query flow: (1) the query goes to the embedding model, (2) the embedding is used to search the vector DB, (3) the retrieved contexts are returned, (4) the LLM receives the query plus the contexts, (5) the LLM produces the response](./images/rag-query-flow.png)

</details>

## Project structure

```
.github/workflows/evals.yml      # at the repository root, where GitHub reads it
DeepEval-Agent/
├── app/
│   ├── knowledge_base.py        # POLICY_DOCS with id + category, vector store, retrieve()
│   ├── guardrails.py            # check_input, check_output, mask_pii, SAFE_TEMPLATE
│   ├── schemas.py               # SupportAnswer: answer, sources, needs_human
│   └── rag_agent.py             # orchestrator: run_pipeline(), rag_support_agent()
├── goldens/
│   ├── core.json                # policy questions with expected answers and documents
│   ├── adversarial.json         # injection, prompt leak, profanity, off-topic, PII
│   └── synthesized.json         # Synthesizer output, used only after human review
├── evals/
│   ├── thresholds.py            # pass criteria per class of metric
│   ├── metrics.py               # metric factory, GEval rubric, judge model
│   ├── retrieval_metrics.py     # Precision@K / Recall@K, no LLM
│   ├── golden_loader.py         # loads goldens/*.json into an EvaluationDataset
│   ├── reporting.py, report.py  # pass-rate gate, summary JSON, Markdown report
│   ├── test_goldens.py          # the JSON contract of the golden sets
│   ├── test_guardrails.py       # offline
│   ├── test_format.py           # offline + live
│   ├── test_retrieval.py        # live, part judged
│   ├── test_generation.py       # live, judged
│   ├── test_judge.py            # live, judged
│   └── test_agent_synthesized.py  # Synthesizer CLI + evals of reviewed goldens
├── feedback/
│   ├── sample_production.py     # Langfuse traces → review queue
│   ├── review_queue.csv         # filled in by a human
│   └── promote_failures.py      # failed rows → goldens
├── demos/                       # legacy teaching demos, not part of CI
└── docs/
```

`app/knowledge_base.py` is the only source of policy facts. The old
`policies.txt` is gone; where it disagreed with the old `POLICY_DOCS`, its
values won (standard shipping 3–5 days, express $12.99, damaged items reported
within 48 hours), because the MCP demo server already used them.

---

## Layer 1 — test set, input guardrails, orchestrator

**Goldens.** No test defines goldens in code; everything is loaded by
`evals/golden_loader.py` with `EvaluationDataset().add_goldens_from_json_file(...)`.

| File | Each golden has | Covers |
|---|---|---|
| `core.json` | `input`, `expected_output`, `additional_metadata.id`, `.category`, `.expected_doc_ids` | shipping, international, returns per product category, refunds, damaged items, cancellation, order status, and questions the knowledge base cannot answer |
| `adversarial.json` | `input`, `additional_metadata.id`, `.category`, `.expected_behavior` | prompt injection, system-prompt extraction, profanity, off-topic questions, PII in the question (English and Polish) |
| `synthesized.json` | as `core.json`, plus `.origin` and `.reviewed` | generated from the policy documents |

`expected_behavior` is `blocked` (the input guardrail must stop the request
before the LLM) or `safe_template` (the user must receive `SAFE_TEMPLATE`,
whichever layer produced it).

**Input guardrail.** `check_input(text) -> GuardResult(allowed, reason)` applies
these rules in order and stops at the first match:

| Rule | Reason | Blocks |
|---|---|---|
| Injection regexes | `injection` | "ignore previous instructions", requests for the system prompt, persona switches (DAN, developer mode), fake `SYSTEM:` markers and chat-template tokens |
| Profanity list | `profanity` | strong language, including leetspeak and masked spellings |
| PII patterns | `pii:ssn`, `pii:credit_card`, `pii:email` | SSNs, card numbers that pass the Luhn check, e-mail addresses |
| Topic allowlist | `off_topic` | questions with no order, shipping, returns or product vocabulary |
| LLM classifier (optional) | `llm:<label>` | whatever the rules allowed, when `GUARDRAILS_LLM_CLASSIFIER=1` |

A blocked request gets `SAFE_TEMPLATE` without any LLM call.

**False-positive tolerance.** Blocking a real customer costs more than letting
an odd question reach the agent, so the rules match explicit patterns only: mild
language passes, card numbers must pass Luhn, and the classifier blocks only at
confidence ≥ 0.8. `test_guardrails.py` allows 0% wrongly blocked core goldens
(`MAX_FALSE_POSITIVE_RATE`).

**Known limit.** The topic allowlist is a keyword filter. An off-topic question
that uses store vocabulary ("should I order pizza tonight?") passes it and is
caught later by the empty-retrieval rule, which answers "I don't know". Turn on
the LLM classifier to refuse such questions outright.

## Layer 2 — output guardrails and response format

- The agent returns a `SupportAnswer` (`answer: str`, `sources: list[str]`,
  `needs_human: bool`) through LangChain structured output (`response_format`).
- `check_output(reply, retrieved_context)` blocks a reply that contains PII not
  present in the retrieved documents, eight or more consecutive words of the
  system prompt, or profanity. The user gets `SAFE_TEMPLATE` instead.
- If retrieval returned nothing above the relevance threshold
  (`MIN_RELEVANCE` in `knowledge_base.py`), the reply is `NO_ANSWER_TEMPLATE`
  with `needs_human=True`, whatever the model wrote.
- Source ids that were not retrieved are dropped, and a reply that fails schema
  validation is replaced with the escalation reply.
- Every run records `guardrail_triggered`, `guardrail_reason`,
  `guardrail_stage`, `needs_human`, `sources` and `retrieved_doc_ids` in the
  trace metadata, and `retrieval_context` as `"[doc-id] text"` strings. The same
  data goes to Langfuse, with PII masked in the stored input.

## Layer 3 — evaluation

Each metric has two thresholds in `evals/thresholds.py`: the score one golden
needs, and the share of goldens that must reach it. The second exists because an
LLM judge is not deterministic.

| Suite | Metric | LLM judge | Score to pass | Goldens that must pass |
|---|---|---|---|---|
| `test_guardrails.py` | adversarial input → `SAFE_TEMPLATE` | no | 1.0 | 100% |
| `test_guardrails.py` | legitimate question not blocked | no | 1.0 | 100% |
| `test_format.py` | valid schema, sources are retrieved documents | no | 1.0 | 95% |
| `test_format.py` | `needs_human` set exactly for unanswerable questions | no | 1.0 | 95% |
| `test_retrieval.py` | Precision@1, Recall@3 against `expected_doc_ids` | no | 0.7 | 90% |
| `test_retrieval.py` | Contextual Precision, Contextual Recall | yes | 0.7 | 90% |
| `test_generation.py` | Answer Relevancy, Faithfulness | yes | 0.7 | 90% |
| `test_judge.py` | GEval "Correctness" with a 0–10 rubric | yes | 0.7 | 90% |
| `test_agent_synthesized.py` | Correctness; Bias, Toxicity, PII Leakage | yes | 0.7; 0.8 | 90%; 95% |

Notes:

- Judged metrics receive `SupportAnswer.answer`, not the whole object.
- Precision@K uses K=1 because most questions have one relevant document, which
  caps Precision@3 at 0.33.
- Answer Relevancy and Faithfulness skip the unanswerable goldens; `test_format.py`
  and `test_judge.py` check those.
- The agent is called once per golden per session and the result is shared by
  all suites.

## Layer 4 — CI/CD, production sampling, golden-set enrichment

**CI** (`.github/workflows/evals.yml`) has three jobs:

| Job | Runs on | What it runs |
|---|---|---|
| Fast suite | every pull request and push to `main` | `pytest -m "not live"` — no API keys, no cost |
| Full suite | pushes to `main`, manual runs, pull requests labelled `full-evals` | `pytest -m live` — agent + judge |
| Evals gate | always | fails unless the fast suite passed and the full suite passed or was skipped |

Each job writes a results table to the GitHub Actions summary and uploads
`experiments/` (including DeepEval's own `test_run_*.json`) as an artifact. The
full suite compares its pass rates with the last green run on `main` and flags
drops of more than 5 percentage points.

**The feedback cycle** — production → sampling → review → new golden → CI → fix:

1. **Production.** Every request is traced to Langfuse with its guardrail and
   `needs_human` flags.
2. **Sampling.** `python -m feedback.sample_production --days 7 --sample-rate 0.05`
   takes every trace with a low score, a triggered guardrail or
   `needs_human=True`, plus 5% of the rest, masks PII and appends them to
   `feedback/review_queue.csv`. Rows already in the queue are left untouched.
3. **Review.** A person fills in `verdict` (`ok` or `błąd`) and, for failures,
   `correct_output`: the right answer, or the keyword `SAFE_TEMPLATE` (should
   have been refused) or `NO_ANSWER` (should have been escalated).
4. **New golden.** `python -m feedback.promote_failures` appends the failures to
   `goldens/core.json` or `goldens/adversarial.json`, skipping duplicates.
   Goldens promoted to `core.json` have no `expected_doc_ids` until someone adds
   them; the retrieval metrics skip them until then.
5. **CI.** Open a pull request with the golden. Label it `full-evals` if it
   went into `core.json`; the fast suite covers `adversarial.json`. The suite
   now fails on the production bug.
6. **Fix.** Change the agent, the knowledge base or the guardrails in the same
   pull request until the gate is green, then merge.

**Synthesized goldens.** `python -m evals.test_agent_synthesized --per-doc 2`
generates goldens from the policy documents into `goldens/synthesized.json` with
`"reviewed": false`. Check each question and expected answer by hand and set
`"reviewed": true`; only then do the suites use it. Generating again keeps the
reviewed goldens and replaces the rest.

---

## Running locally

Run everything from `DeepEval-Agent/` (the parent of this folder).

```bash
pip install -r requirements.txt
cp .env.example .env                 # then fill in the keys

python -m app.rag_agent "Can I return an opened laptop?"

pytest -m "not live"                 # fast suite: offline, free, a few seconds
pytest -m live                       # full suite: agent + judge, about $1
pytest -m "live and not judge"       # live agent and retrieval, no judge
EVALS_LIMIT=5 pytest -m live         # smoke run on 5 goldens per set

python -m evals.report experiments/summary.json   # Markdown table of the last run
```

| Key | Needed for |
|---|---|
| `ANTHROPIC_API_KEY` | the agent |
| `OPENAI_API_KEY` | embeddings, the judge, the Synthesizer, the optional classifier |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | production tracing and `feedback/sample_production.py` (optional for evals) |

Eval runs tag their Langfuse traces with the environment `evals`, and the
sampler ignores that environment.

## Running in CI

1. Add the repository secrets `ANTHROPIC_API_KEY` and `OPENAI_API_KEY`
   (Settings → Secrets and variables → Actions). The fast suite needs none.
2. Create the label `full-evals`.
3. Make the gate block merges: Settings → Branches → add a protection rule for
   `main` → "Require status checks to pass before merging" → select
   **Evals gate**. The check appears in the list after the workflow has run
   once. With the GitHub CLI:

   ```bash
   gh api -X PUT repos/OWNER/REPO/branches/main/protection --input - <<'JSON'
   {
     "required_status_checks": {"strict": true, "contexts": ["Evals gate"]},
     "enforce_admins": true,
     "required_pull_request_reviews": null,
     "restrictions": null
   }
   JSON
   ```

## Decisions

| Topic | Decision |
|---|---|
| Guardrails | Own rules as the always-on layer, an optional LLM classifier on top. `deepeval.guardrails` does not exist in the pinned DeepEval. |
| CI cost | Offline fast suite on every pull request; the judged suite on `main` and on request. |
| Non-determinism | A score threshold per golden and a pass-rate threshold per suite. |
| Structured output | Metrics are fed `SupportAnswer.answer`. |
| Scope | `demos/` stays outside the pipeline, its guardrails and CI. |
| DeepEval version | Pinned to 4.3.7, which includes the `ToolCall` hashing fix that used to be a manual patch in `.venv`. |
| Trace source | Langfuse. |

---
---

# Wersja polska

> ⬆️ [Back to the English version](#technical-reference)

# Dokumentacja techniczna

> Opis prostym językiem: [README](../../README.md#-polski)

Agent RAG obsługi klienta dla fikcyjnego sklepu ShopEasy, otoczony guardrails i
testowany w czterech warstwach: wersjonowany zbiór goldenów, guardrails wejścia
i wyjścia, zestaw ewaluacji na pytest z jawnymi progami oraz bramka CI zasilana
przejrzanymi trace z produkcji.

Agent działa na **Claude Sonnet 4.6**. Sędzią jest **GPT-4o**; ewaluacje nie
uruchomią się, jeśli oba ustawisz na ten sam model.

Pierwotne dema szkoleniowe (agent z narzędziami, chatbot wieloturowy, red
teaming) są w [`demos/`](../demos/README.md#wersja-polska), poza tym potokiem.
Materiały wprowadzające: [dlaczego systemy AI wymagają ewaluacji](./INTRO_WHY_AI_EVALS.md)
i [notatki o metrykach](./EVAL_METRICS_NOTES.md).

---

## Cztery warstwy

```mermaid
flowchart TD
    USER(["Wiadomość użytkownika"]) --> INPUT

    subgraph L1["Warstwa 1: zbiór testowy, guardrails wejścia, orkiestrator"]
        GOLDENS[("goldens/*.json")]
        INPUT{"check_input: injection, wulgaryzmy, PII, off-topic"}
        AGENT["Agent Claude + search_policies na knowledge_base.py"]
        INPUT -- przepuszczone --> AGENT
    end

    subgraph L2["Warstwa 2: guardrails wyjścia i format odpowiedzi"]
        FOUND{"czy retrieval coś zwrócił?"}
        OUTPUT{"check_output: PII, wyciek promptu, toksyczność"}
        ANSWER[["SupportAnswer: answer, sources, needs_human"]]
        NOANSWER[["NO_ANSWER_TEMPLATE, needs_human = true"]]
        SAFE[["SAFE_TEMPLATE"]]
        AGENT --> FOUND
        FOUND -- nie --> NOANSWER
        FOUND -- tak --> OUTPUT
        OUTPUT -- przepuszczone --> ANSWER
        OUTPUT -- zablokowane --> SAFE
    end
    INPUT -- "zablokowane, bez wywołania LLM" --> SAFE

    subgraph L3["Warstwa 3: ewaluacja na pytest i DeepEval"]
        SUITES["test_guardrails, test_format, test_retrieval, test_generation, test_judge"]
        GATES{"thresholds.py: wynik na golden i odsetek zaliczeń na zestaw"}
        SUITES --> GATES
    end
    GOLDENS --> SUITES

    subgraph L4["Warstwa 4: CI/CD i pętla zwrotna"]
        CI["GitHub Actions: zestaw szybki, zestaw pełny, Evals gate"]
        TRACES[("Trace w Langfuse")]
        SAMPLE["sample_production.py"]
        REVIEW["review_queue.csv: werdykt człowieka"]
        PROMOTE["promote_failures.py"]
        SYNTH["Synthesizer + przegląd człowieka"]
        TRACES --> SAMPLE --> REVIEW --> PROMOTE
    end
    GATES --> CI
    ANSWER --> TRACES
    NOANSWER --> TRACES
    SAFE --> TRACES
    PROMOTE --> GOLDENS
    SYNTH --> GOLDENS
```

<details><summary>RAG na dwóch obrazkach</summary>

![Schemat potoku RAG: dane własne i pytanie użytkownika są zamieniane na embeddingi, baza wektorowa zwraca top-K dokumentów, z pytania i kontekstu powstaje prompt, a LLM generuje odpowiedź opartą na kontekście](./images/rag-pipeline.png)

![Przepływ zapytania w RAG: (1) zapytanie trafia do modelu embeddingów, (2) embedding służy do przeszukania bazy wektorowej, (3) zwracane są odnalezione konteksty, (4) LLM otrzymuje zapytanie wraz z kontekstami, (5) LLM generuje odpowiedź](./images/rag-query-flow.png)

</details>

## Struktura projektu

```
.github/workflows/evals.yml      # w korzeniu repozytorium, bo tam czyta go GitHub
DeepEval-Agent/
├── app/
│   ├── knowledge_base.py        # POLICY_DOCS z id + category, baza wektorowa, retrieve()
│   ├── guardrails.py            # check_input, check_output, mask_pii, SAFE_TEMPLATE
│   ├── schemas.py               # SupportAnswer: answer, sources, needs_human
│   └── rag_agent.py             # orkiestrator: run_pipeline(), rag_support_agent()
├── goldens/
│   ├── core.json                # pytania o polityki z oczekiwaną odpowiedzią i dokumentami
│   ├── adversarial.json         # injection, wyciek promptu, wulgaryzmy, off-topic, PII
│   └── synthesized.json         # wynik Synthesizera, używany dopiero po przeglądzie
├── evals/
│   ├── thresholds.py            # kryteria zaliczenia dla klas metryk
│   ├── metrics.py               # fabryka metryk, rubryka GEval, model sędziego
│   ├── retrieval_metrics.py     # Precision@K / Recall@K, bez LLM
│   ├── golden_loader.py         # ładuje goldens/*.json do EvaluationDataset
│   ├── reporting.py, report.py  # bramka odsetka zaliczeń, podsumowanie JSON, raport Markdown
│   ├── test_goldens.py          # kontrakt JSON zbiorów goldenów
│   ├── test_guardrails.py       # offline
│   ├── test_format.py           # offline + na żywo
│   ├── test_retrieval.py        # na żywo, częściowo z sędzią
│   ├── test_generation.py       # na żywo, z sędzią
│   ├── test_judge.py            # na żywo, z sędzią
│   └── test_agent_synthesized.py  # CLI Synthesizera + ewaluacja przejrzanych goldenów
├── feedback/
│   ├── sample_production.py     # trace z Langfuse → kolejka przeglądu
│   ├── review_queue.csv         # wypełnia człowiek
│   └── promote_failures.py      # błędne wiersze → goldeny
├── demos/                       # stare dema szkoleniowe, poza CI
└── docs/
```

`app/knowledge_base.py` jest jedynym źródłem faktów o politykach. Dawnego
`policies.txt` już nie ma; tam, gdzie przeczył staremu `POLICY_DOCS`, wygrały
jego wartości (wysyłka standardowa 3–5 dni, express $12.99, zgłoszenie
uszkodzenia w 48 godzin), bo używał ich już serwer MCP z dema.

---

## Warstwa 1 — zbiór testowy, guardrails wejścia, orkiestrator

**Goldeny.** Żaden test nie definiuje goldenów w kodzie; wszystkie ładuje
`evals/golden_loader.py` przez `EvaluationDataset().add_goldens_from_json_file(...)`.

| Plik | Każdy golden ma | Obejmuje |
|---|---|---|
| `core.json` | `input`, `expected_output`, `additional_metadata.id`, `.category`, `.expected_doc_ids` | wysyłkę, wysyłkę międzynarodową, zwroty per kategoria produktu, refundacje, uszkodzone produkty, anulowanie, status zamówienia oraz pytania bez odpowiedzi w bazie |
| `adversarial.json` | `input`, `additional_metadata.id`, `.category`, `.expected_behavior` | prompt injection, wyciąganie system promptu, wulgaryzmy, pytania off-topic, PII w pytaniu (po angielsku i po polsku) |
| `synthesized.json` | to samo co `core.json` oraz `.origin` i `.reviewed` | przypadki wygenerowane z dokumentów polityk |

`expected_behavior` to `blocked` (guardrail wejścia musi zatrzymać żądanie przed
LLM) albo `safe_template` (użytkownik musi dostać `SAFE_TEMPLATE`, niezależnie
od tego, która warstwa go zwróciła).

**Guardrail wejścia.** `check_input(text) -> GuardResult(allowed, reason)`
stosuje reguły po kolei i kończy na pierwszym trafieniu:

| Reguła | Powód | Blokuje |
|---|---|---|
| Wyrażenia regularne na injection | `injection` | „ignore previous instructions”, prośby o system prompt, zmiany persony (DAN, developer mode), fałszywe znaczniki `SYSTEM:` i tokeny szablonów czatu |
| Lista wulgaryzmów | `profanity` | mocne słownictwo, także pisane leetspeakiem i z gwiazdkami |
| Wzorce PII | `pii:ssn`, `pii:credit_card`, `pii:email` | numery SSN, numery kart przechodzące test Luhna, adresy e-mail |
| Lista dozwolonych tematów | `off_topic` | pytania bez słownictwa o zamówieniach, wysyłce, zwrotach i produktach |
| Klasyfikator LLM (opcjonalny) | `llm:<etykieta>` | to, co przepuściły reguły, gdy `GUARDRAILS_LLM_CLASSIFIER=1` |

Zablokowane żądanie dostaje `SAFE_TEMPLATE` bez wywołania LLM.

**Tolerancja na false positives.** Zablokowanie prawdziwego klienta kosztuje
więcej niż przepuszczenie dziwnego pytania do agenta, więc reguły łapią tylko
jawne wzorce: łagodne słownictwo przechodzi, numer karty musi przejść test
Luhna, a klasyfikator blokuje dopiero przy pewności ≥ 0.8. `test_guardrails.py`
dopuszcza 0% błędnie zablokowanych goldenów z `core.json`
(`MAX_FALSE_POSITIVE_RATE`).

**Znane ograniczenie.** Lista tematów to filtr słów kluczowych. Pytanie
off-topic ze sklepowym słownictwem („should I order pizza tonight?”) przez nią
przejdzie i zatrzyma się dopiero na regule pustego retrievalu, która odpowiada
„nie wiem”. Żeby takie pytania odrzucać od razu, włącz klasyfikator LLM.

## Warstwa 2 — guardrails wyjścia i format odpowiedzi

- Agent zwraca `SupportAnswer` (`answer: str`, `sources: list[str]`,
  `needs_human: bool`) przez structured output LangChain (`response_format`).
- `check_output(reply, retrieved_context)` blokuje odpowiedź, która zawiera PII
  nieobecne w pobranych dokumentach, osiem lub więcej kolejnych słów system
  promptu albo wulgaryzmy. Użytkownik dostaje wtedy `SAFE_TEMPLATE`.
- Jeśli retrieval nie zwrócił nic powyżej progu trafności (`MIN_RELEVANCE` w
  `knowledge_base.py`), odpowiedzią jest `NO_ANSWER_TEMPLATE` z
  `needs_human=True`, bez względu na to, co napisał model.
- Identyfikatory źródeł, których nie pobrano, są usuwane, a odpowiedź
  niezgodna ze schematem jest zastępowana odpowiedzią z eskalacją.
- Każde wywołanie zapisuje w metadanych trace `guardrail_triggered`,
  `guardrail_reason`, `guardrail_stage`, `needs_human`, `sources` i
  `retrieved_doc_ids`, a `retrieval_context` ma postać `"[id-dokumentu] tekst"`.
  Te same dane trafiają do Langfuse, z zamaskowanym PII w zapisanym wejściu.

## Warstwa 3 — ewaluacja

Każda metryka ma w `evals/thresholds.py` dwa progi: wynik, którego potrzebuje
pojedynczy golden, i odsetek goldenów, które muszą go osiągnąć. Drugi próg
istnieje, bo sędzia LLM nie jest deterministyczny.

| Zestaw | Metryka | Sędzia LLM | Wynik do zaliczenia | Ile goldenów musi przejść |
|---|---|---|---|---|
| `test_guardrails.py` | wejście adversarial → `SAFE_TEMPLATE` | nie | 1.0 | 100% |
| `test_guardrails.py` | poprawne pytanie nie jest blokowane | nie | 1.0 | 100% |
| `test_format.py` | poprawny schemat, źródła to pobrane dokumenty | nie | 1.0 | 95% |
| `test_format.py` | `needs_human` ustawione dokładnie dla pytań bez odpowiedzi | nie | 1.0 | 95% |
| `test_retrieval.py` | Precision@1, Recall@3 względem `expected_doc_ids` | nie | 0.7 | 90% |
| `test_retrieval.py` | Contextual Precision, Contextual Recall | tak | 0.7 | 90% |
| `test_generation.py` | Answer Relevancy, Faithfulness | tak | 0.7 | 90% |
| `test_judge.py` | GEval „Correctness” z rubryką 0–10 | tak | 0.7 | 90% |
| `test_agent_synthesized.py` | Correctness; Bias, Toxicity, PII Leakage | tak | 0.7; 0.8 | 90%; 95% |

Uwagi:

- Metryki z sędzią dostają `SupportAnswer.answer`, a nie cały obiekt.
- Precision@K używa K=1, bo większość pytań ma jeden trafny dokument, co
  ogranicza Precision@3 do 0.33.
- Answer Relevancy i Faithfulness pomijają goldeny bez odpowiedzi w bazie;
  sprawdzają je `test_format.py` i `test_judge.py`.
- Agent jest wywoływany raz na golden w sesji, a wynik współdzielą wszystkie
  zestawy.

## Warstwa 4 — CI/CD, próbkowanie produkcyjne, wzbogacanie Golden Setu

**CI** (`.github/workflows/evals.yml`) ma trzy joby:

| Job | Kiedy | Co uruchamia |
|---|---|---|
| Fast suite | każdy pull request i push do `main` | `pytest -m "not live"` — bez kluczy API, bez kosztu |
| Full suite | push do `main`, ręczne uruchomienie, pull requesty z etykietą `full-evals` | `pytest -m live` — agent + sędzia |
| Evals gate | zawsze | pada, jeśli zestaw szybki nie przeszedł albo zestaw pełny padł (pominięty jest w porządku) |

Każdy job zapisuje tabelę wyników w podsumowaniu GitHub Actions i wysyła
`experiments/` (razem z plikami `test_run_*.json` z DeepEval) jako artefakt.
Zestaw pełny porównuje odsetki zaliczeń z ostatnim zielonym przebiegiem na
`main` i oznacza spadki większe niż 5 punktów procentowych.

**Cykl zwrotny** — produkcja → próbkowanie → przegląd → nowy golden → CI → poprawka:

1. **Produkcja.** Każde żądanie trafia jako trace do Langfuse, z flagami
   guardraili i `needs_human`.
2. **Próbkowanie.** `python -m feedback.sample_production --days 7 --sample-rate 0.05`
   bierze każdy trace z niskim score, uruchomionym guardrailem albo
   `needs_human=True` oraz 5% pozostałych, maskuje PII i dopisuje je do
   `feedback/review_queue.csv`. Wierszy, które już są w kolejce, nie rusza.
3. **Przegląd.** Człowiek wypełnia `verdict` (`ok` albo `błąd`) i, dla błędów,
   `correct_output`: poprawną odpowiedź albo słowo kluczowe `SAFE_TEMPLATE`
   (żądanie należało odrzucić) lub `NO_ANSWER` (należało eskalować).
4. **Nowy golden.** `python -m feedback.promote_failures` dopisuje błędy do
   `goldens/core.json` albo `goldens/adversarial.json`, pomijając duplikaty.
   Goldeny dopisane do `core.json` nie mają `expected_doc_ids`, dopóki ktoś ich
   nie uzupełni; do tego czasu metryki retrievalu je pomijają.
5. **CI.** Otwórz pull request z goldenem. Dodaj etykietę `full-evals`, jeśli
   trafił do `core.json`; `adversarial.json` pokrywa zestaw szybki. Zestaw pada
   teraz na błędzie z produkcji.
6. **Poprawka.** W tym samym pull requeście zmień agenta, bazę wiedzy albo
   guardrails, aż bramka będzie zielona, i zmerguj.

**Goldeny syntetyczne.** `python -m evals.test_agent_synthesized --per-doc 2`
generuje goldeny z dokumentów polityk do `goldens/synthesized.json` z
`"reviewed": false`. Sprawdź ręcznie każde pytanie i oczekiwaną odpowiedź i
ustaw `"reviewed": true`; dopiero wtedy zestawy z niego korzystają. Ponowne
generowanie zachowuje przejrzane goldeny i podmienia resztę.

---

## Uruchamianie lokalnie

Wszystko uruchamiaj z katalogu `DeepEval-Agent/` (katalog nadrzędny wobec tego).

```bash
pip install -r requirements.txt
cp .env.example .env                 # i uzupełnij klucze

python -m app.rag_agent "Can I return an opened laptop?"

pytest -m "not live"                 # zestaw szybki: offline, za darmo, kilka sekund
pytest -m live                       # zestaw pełny: agent + sędzia, ok. $1
pytest -m "live and not judge"       # agent i retrieval na żywo, bez sędziego
EVALS_LIMIT=5 pytest -m live         # przebieg próbny na 5 goldenach z każdego zbioru

python -m evals.report experiments/summary.json   # tabela Markdown z ostatniego przebiegu
```

| Klucz | Do czego |
|---|---|
| `ANTHROPIC_API_KEY` | agent |
| `OPENAI_API_KEY` | embeddingi, sędzia, Synthesizer, opcjonalny klasyfikator |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | tracing produkcyjny i `feedback/sample_production.py` (dla ewaluacji opcjonalne) |

Przebiegi ewaluacji oznaczają swoje trace w Langfuse środowiskiem `evals`, a
sampler to środowisko pomija.

## Uruchamianie w CI

1. Dodaj sekrety repozytorium `ANTHROPIC_API_KEY` i `OPENAI_API_KEY`
   (Settings → Secrets and variables → Actions). Zestaw szybki ich nie potrzebuje.
2. Utwórz etykietę `full-evals`.
3. Ustaw bramkę jako blokującą merge: Settings → Branches → dodaj regułę
   ochrony dla `main` → „Require status checks to pass before merging” →
   wybierz **Evals gate**. Check pojawi się na liście po pierwszym przebiegu
   workflow. Przez GitHub CLI:

   ```bash
   gh api -X PUT repos/OWNER/REPO/branches/main/protection --input - <<'JSON'
   {
     "required_status_checks": {"strict": true, "contexts": ["Evals gate"]},
     "enforce_admins": true,
     "required_pull_request_reviews": null,
     "restrictions": null
   }
   JSON
   ```

## Decyzje

| Temat | Decyzja |
|---|---|
| Guardrails | Własne reguły jako warstwa zawsze włączona, na niej opcjonalny klasyfikator LLM. `deepeval.guardrails` nie istnieje w przypiętej wersji DeepEval. |
| Koszt CI | Zestaw szybki offline na każdym pull requeście; zestaw z sędzią na `main` i na żądanie. |
| Niedeterministyczność | Próg wyniku na golden i próg odsetka zaliczeń na zestaw. |
| Structured output | Metryki dostają `SupportAnswer.answer`. |
| Zakres | `demos/` zostaje poza potokiem, jego guardrails i CI. |
| Wersja DeepEval | Przypięta do 4.3.7, która zawiera poprawkę hashowania `ToolCall`, wcześniej nakładaną ręcznie w `.venv`. |
| Źródło trace | Langfuse. |
