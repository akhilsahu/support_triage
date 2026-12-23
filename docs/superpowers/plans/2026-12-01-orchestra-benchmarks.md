# Orchestra workflow and benchmark implementation plan

**Goal:** Provide an inspectable document preparation/extraction workflow and three controlled backend benchmarks.
**Architecture:** Reuse canonical parsing, chunking and extraction. Keep provider simulation and telemetry interception inside the benchmark package. Do not replace or bypass the deployed ingestion lifecycle.
**Scope:** User-approved workflow name and three benchmarks from the conversation. No narration, new unit tests, deployments, database writes or production metrics.

- [x] Add `app/orchestra/ai/workflows/document_processing.py`: prepare source bytes and extract candidates without storing source/business records; return stage timings/counts. Normal model telemetry remains enabled outside the harness.
- [x] Add `app/orchestra/ai/benchmark/`: shared controlled provider transport, provider failover, extraction validation and document pipeline commands.
- [x] Document absolute paths, commands, assertions, controlled-input limitations and output semantics in the benchmark README.
- [x] Verify syntax and inspect diff. All three explicitly requested benchmark commands executed successfully: four failover cases, five validation cases, one text preparation/extraction case. No unrelated test suite or new unit test files.

Indexing remains in the existing ingestion pipeline. These benchmarks do not measure embeddings, retrieval quality, external provider latency, publication, owner review or deployment.

## Completion and verification

- New files: workflow, benchmark package initializer/shared harness, three executable commands and benchmark README. No existing application files/endpoints, dependencies, schema, configuration files or production routes changed.
- Used `.venv/bin/python` with process-local `DEBUG=false`. Downloaded only the public tokenizer vocabulary into temporary storage; verified its SHA-256 against tiktoken's expected hash. No fake tokenizer, embedding or indexing results.
- Benchmark JSON and diagnostic logs saved under `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-benchmarks-ej09ave6/`. Timings measure local code only. No model network calls, application-data writes, commits, pushes or deployments.
- Pending: user approval for any broader regression tests; live provider/indexing/deployment verification is outside these controlled benchmarks. Narration remains a separate requested step after implementation review.

## Approved extension: bounded agentic retrieval

User approved implementation and a normal-cost live model run on 2026-12-01.

- [x] Add synthetic request-local source lookup using real retrieval selection/filtering, with explicit top-k and excluded-hit checks. No real embedding or database claims.
- [x] Add `benchmark/agentic_retrieval.py`: real preparation/composer/tools/executor/response streaming; live model chooses tools without forced tool choice. Capture arguments, results, citations, answer, first-text and generation duration, and reported token usage.
- [x] Execute successful lookup, empty lookup and injected failure. Offline mode passes all three; live success/failure demonstrate actual model-selected search. Live empty run safely abstained without searching, so coverage checks fail and live empty-result handling remains unverified. No prompt forcing or hidden retries to mask the result.
- [x] Intercept usage persistence and disable session/history/memory storage; use only synthetic source data. README updated with commands, interpretation and limitations. Preserve all current production paths and uncommitted changes.

### Agentic execution evidence

- Controlled report: `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-y6d92hpl/report.json`.
- Live success report: `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-3hyodp0x/report.json`.
- Live injected-failure report: `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-_o1rz_tb/report.json`.
- Live empty/unmet coverage report: `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-kccha762/report.json`.
- Provider reported OpenAI / `gpt-6-luna`. Success answer explicitly states INR 3,740 and six business days after receipt of the brief. Failure answer explicitly cannot verify the missing details. Live source lookup and failure injection remain synthetic; no embedding, real index/database authorization or production deployment claims.
- No existing application functions/routes were changed. New benchmark/fixture plus README/plan updates only. No commits, pushes, deployments, production data writes or new unit tests. Broader regression tests remain pending user approval.

### Benchmark-only retrieval policy follow-up

- [x] `benchmark/agentic_retrieval.py`: append the requested system instruction in `live_case()` before executor construction; report it as `benchmark_only_system_instruction` in JSON, including error reports. Existing assertions and production prompts unchanged; no forced tool choice or scripted live calls.
- [x] Execute and retain three live `search_success` attempts: two sandbox provider-connection failures (`RuntimeError`), then one network-enabled OpenAI / `gpt-6-luna` pass. Tool selection 1/1 evaluable trials; lexical answer checks 1/1 evaluable answers; two attempts unevaluable; overall 1/3 passed. No reliability improvement claim.
- [x] Update benchmark README with policy, per-attempt outcomes and all report paths. Raw stdout/logs retained under `/var/folders/9_/n3tl22yd6372f3qr62z7cvs40000gn/T/orchestra-agentic-trials.u1KCw9XDNv/`.
- No endpoints, application data, production prompts or existing assertions changed. No commits, deployment or new tests. Pending: a larger network-enabled sample to assess consistency; broader tests remain outside this request.
