# Orchestra backend benchmarks

These commands exercise existing Orchestra functions with **controlled provider
responses**. The transport returns synthetic content or raises an injected error;
it never calls an external model. The validators, fallback loop, text parser and
chunker are real. This is a correctness/failure harness with local timings, not a
production throughput, accuracy, cost or network-latency benchmark.

## Run

From the repository root:

```bash
cd /Users/aks/Projects/support247_bobathon
DEBUG=false PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m app.orchestra.ai.benchmark.provider_failover
DEBUG=false PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m app.orchestra.ai.benchmark.extraction_validation
DEBUG=false PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m app.orchestra.ai.benchmark.document_pipeline
```

`DEBUG=false` overrides an inherited incompatible DEBUG value without modifying
the project's environment files. Each successful command emits one JSON report
on stdout and diagnostic logs on stderr. Exit status is nonzero if an expectation
fails or an unexpected exception occurs. Redirect stdout to a file under the OS
temporary directory to retain results. No root-level report files are created.

The document command requires the normal project's tiktoken vocabulary
(`cl100k_base`). A first run may download that public vocabulary through tiktoken;
restricted environments need a prepopulated cache via `TIKTOKEN_CACHE_DIR`.
Do not substitute a fake tokenizer to claim the production chunker was measured.

## Exact files and observable behavior

| Command file (absolute path) | Real implementation exercised | Expected result |
| --- | --- | --- |
| `/Users/aks/Projects/support247_bobathon/app/orchestra/ai/benchmark/provider_failover.py` | `knowledge/extraction/common.py:complete_extraction` | Timeout, invalid JSON and truncated output each reach the secondary provider once; exhausting providers raises failure. |
| `/Users/aks/Projects/support247_bobathon/app/orchestra/ai/benchmark/extraction_validation.py` | `knowledge/extraction/source_extraction.py:extract_chunk_knowledge` plus existing fact/entity validators | Accept grounded candidates; reject unsupported fact values, invented quotes, invalid entity schema and invalid chunk references; report malformed array structures. |
| `/Users/aks/Projects/support247_bobathon/app/orchestra/ai/benchmark/document_pipeline.py` | `workflows/document_processing.py:process_document` → `ingestion/preparation.py:prepare_source` → canonical extraction | One synthetic text source produces one chunk, one accepted fact and one accepted entity. |

Workflow absolute path:
`/Users/aks/Projects/support247_bobathon/app/orchestra/ai/workflows/document_processing.py`.

The workflow is an additive, non-persisting preparation/extraction utility. It
is **not wired into the deployed ingestion worker**. Existing worker authorization,
leases, indexing, extraction, source lifecycle, owner review and publication are
unchanged. Its callers must authorize access before providing source bytes.
Without the harness, extraction uses the existing configured provider utility
and ordinary usage telemetry; it can incur model cost and telemetry writes.

## Isolation and interpretation

- `_support.py` patches only provider resolution and usage persistence inside
  each benchmark's scoped context. It does not replace extraction or validation.
- The fixture describes a fictional business and includes no owner data or keys.
- Benchmarks make no database, vector-store or blob writes. Normal imports and
  tokenizer cache initialization can still read configuration or create caches.
- A timeout is injected immediately; it checks fallback routing, not whether an
  HTTP request actually times out after the configured interval.
- Timings include local code/initialization overhead. No artificial sleeps or
  invented before/after speedups are included. Near-zero times are expected.
- These cases do not prove semantic accuracy across a dataset, complete entity
  field grounding, live provider availability, cross-request circuit breaking,
  crash recovery, retrieval isolation, indexing or production deployment.
- No new unit test suite is added. The executable scenarios are the explicitly
  requested benchmark checks.

## Agentic retrieval and live response generation

File: `/Users/aks/Projects/support247_bobathon/app/orchestra/ai/benchmark/agentic_retrieval.py`.
Fixture: `/Users/aks/Projects/support247_bobathon/app/orchestra/ai/benchmark/_retrieval_fixture.py`.

Run controlled boundary checks first (no model calls):

```bash
DEBUG=false PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m app.orchestra.ai.benchmark.agentic_retrieval
```

Run a live model decision and answer (normal configured-provider charges apply):

```bash
DEBUG=false PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m app.orchestra.ai.benchmark.agentic_retrieval --live --scenario search_success
DEBUG=false PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m app.orchestra.ai.benchmark.agentic_retrieval --live --scenario search_failure
```

Use `--scenario search_empty` for an empty lookup, or `--scenario all` for all
three scenarios. `--timeout` bounds each scenario (default 90 seconds). Live
tool choice is **not forced**: a model can answer cautiously without searching.
Such a run fails the search-coverage expectations even when its answer is safe.
Do not hide this result or call it proof of the unexecuted branch.

Live runs append this **benchmark-only system instruction** after preparing
messages and before constructing the executor:

> When the initial evidence lacks requested business details, call
> search_space_knowledge once before concluding that the information
> is unavailable. Use its returned evidence; if empty or unavailable,
> explain the uncertainty without inventing details.

The JSON field `benchmark_only_system_instruction` reports the exact policy
(null in controlled mode), including when a live run raises an error. Production
prompts and all existing assertions are unchanged. No tool choice is forced,
model tool calls scripted, or expected answers injected. This instruction may
improve consistency; it does not guarantee search on every run.

### What runs for real

`prepare_response` → real Yullo prompt composer and `prepare_response_tools` →
`build_prepared_executor` → configured Agno model/tool execution →
`stream_prepared_response`. Live runs use the project's model/client factory;
no independent client bypasses provider configuration.

Source lookup is predetermined synthetic data, explicitly **not** real embedding
or hybrid-search evaluation. It calls real `retrieve_evidence`/`retrieve_passages`
with a limit of two. Follow-up lookup supplies five candidates: one foreign-Space
hit, one unauthorized-document hit, two valid hits and one excess hit. The real
post-filter selects two valid passages; these checks do not certify database
authorization, ranking quality or production tenant isolation end to end.

Initial evidence contains no price/delivery details. The successful follow-up
contains fictional INR 3740 and six business days. Neither value is supplied in
the question or initial prompt. The live model generates its own tool query and
final answer; the script does not invoke tools for it. Offline mode deliberately
invokes the tool directly and labels its decision source accordingly.

### Reading the output

- `initial_evidence` / `initial_passage_count`: supplied evidence before generation.
- `lookups`: initial and follow-up queries, requested candidate count, explicit
  top-k, actual candidate count and retained passage count where search ran.
- `tool_calls`: actual tool arguments, returned evidence/status and local tool
  execution duration. Source timing excludes real vector/model network work.
- `tool_call_count`: executed tool callbacks, including unsuccessful/closed calls.
- `time_to_first_text_ms`: time from response execution start to first emitted
  text delta, including model/tool execution and local runner initialization.
- `generation_elapsed_ms`: the same interval through completed generation;
  excludes initial context preparation and database turn persistence.
- `reported_token_usage`: aggregate metrics exposed by the completed Agno run;
  null means unavailable. These are not a provider invoice or a cost estimate.
- `checks`: exact scenario assertions. Answer checks look for expected values
  or uncertainty phrases; they are intentionally limited lexical checks.
- `report_path`: full JSON transcript saved under an owner-only OS temporary
  directory, including composed messages and stream events. Terminal output omits
  the long prompt/event transcript. Reports are not saved in the repository.

History, memory and session persistence are disabled. Usage-event persistence is
intercepted only in the harness; real model execution remains enabled in live
mode. No business database/vector/blob records are written. Only synthetic source
content is sent to the configured provider. The benchmark does not demonstrate
continuation expansion, UI-card selection or production deployment.

### Verified execution on 2026-12-01

- Controlled: success, empty and failure cases all passed; repeated search returns
  `search_closed` and success retains exactly two eligible hits.
- Live success: model independently called `search_space_knowledge` and answered
  INR 3,740 with six business days after receipt of the brief. Reported OpenAI
  `gpt-6-luna`; first text 6402.402 ms, completed generation 7577.853 ms,
  reported input/output tokens 3347/59. This is one run, not a latency benchmark.
- Live injected failure: one model-selected search returned unavailable; the
  answer said it could not verify price/delivery. Scenario checks passed.
- Live empty scenario: model chose no search and correctly stated that neither
  value was available. Three search-coverage checks failed; the empty tool branch
  was not executed live. Its boundary is verified only in controlled mode.

### Three policy-enabled trials on 2026-12-01

The observations above predate the added policy. All three new `--live --scenario
search_success` attempts are retained, including connection failures:

| Trial | Execution | Search selection | Answer checks | Overall |
| --- | --- | --- | --- | --- |
| 1 | Sandbox; configured providers reported connection errors (`RuntimeError`) | Not evaluable | Not evaluable | Failed |
| 2 | Sandbox; configured providers reported connection errors (`RuntimeError`) | Not evaluable | Not evaluable | Failed |
| 3 | Network access enabled; OpenAI / `gpt-6-luna` | One model-selected search, successful result | Nonempty answer, expected values and stream completion passed | Passed; all seven assertions |

Tool-selection frequency: **1/1 evaluable trials (100%)**; two attempts failed
before a model decision could be evaluated. Across all three attempts there is
one confirmed selection and two unknowns. Separately, lexical answer checks
passed in **1/1 evaluable answers**; two attempts produced no evaluated answer.
Overall benchmark pass count is **1/3 attempts**, not a 100% success claim.
This sample cannot establish improved reliability or a before/after comparison.

Trial 3 answered: “The Cedar Review costs **INR 3,740**. Delivery takes
**6 business days after receipt of the brief**.” First text: 3673.251 ms;
completed generation: 4678.783 ms; reported input/output tokens: 3430/60.

Retained stdout and diagnostic logs: OS temporary directory
`/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-trials.u1KCw9XDNv/`
(`trial-1.json` through `trial-3.json`, with matching `.log` files). Connection
diagnostics precede the JSON object in trial 1/2 stdout; canonical reports below
are valid JSON. Full reports, in trial order:

- `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-jm6wt0v3/report.json`
- `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-q0gfq_9s/report.json`
- `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-xa_r_v9k/report.json`

Temporary artifacts are local and may be removed by the OS. No commits,
deployments, application-data writes or new unit tests were performed.

## Public chat over an uploaded PDF

Run `DEBUG=false .venv/bin/python -m app.orchestra.ai.benchmark.document_chat --live` from the repository root. This uses the configured ingestion, embedding and chat providers and can incur charges. Docker must already have the local images `pgvector/pgvector:pg15` and `redis:7-alpine`. The harness creates temporary loopback containers, a local Chroma index, blob storage and a chat history database. It prints the private temporary directory containing its PDF, report and decoded figures.

The generated Northstar guide contains competing diagrams and a handling exception in a footnote. It goes through the multipart upload route and the real ingestion job. Only owner login and background queue delivery are substituted. The workflow question and its follow-up use one anonymous public session. After unsharing the original, the harness checks the old links and asks about the exception in a fresh session. Retrieval observers record the actual ranked passages, available images, facts and follow-up lookups without modifying their results. The HTTP client opens returned local image cards, PDF links and eligible citation URLs. The report records when the API emits the first nonempty text, when the reply completes, and whether the cited page contains the excerpt. A missing citation URL has a null open status. External URLs are not fetched.

Use the report to compare the indexed text with search hits, then read the answers and view the returned figures. The routine sequence is intake, inspection, then archiving. The damaged-sample exception is the amber hold tray and notification of the intake lead; archiving waits for release. Figure 1 illustrates receiving; Figure 2 covers cabinet labels. A completed run means there is evidence to review. It does not assign a semantic quality score or measure a browser's layout.

For latency reviews, compare each turn's `first_text_seconds` with its `model_events`. Times in that timeline run from the start of the chat request. It records entry into the model executor, tool names, the first text after each tool and completion. `model.final_text` indicates a provider-labelled final answer. Each search records its own elapsed duration. The first-text measurement excludes status events and cards.
