# AGENTS.md

Instructions for coding agents working in `fz152-guardrails-bench`.

## About

This repository is a guardrail benchmark for Russian Federal Law 152-FZ, "On Personal Data".

Primary goal: test PII masking in [cloud-ru-tech/guardrails-llm-filter](https://github.com/cloud-ru-tech/guardrails-llm-filter) and the patched fork [pavelsr/guardrails-llm-filter](https://github.com/pavelsr/guardrails-llm-filter).

The suite is meant to stay vendor-neutral. The same tests should be usable for another guardrail, for example Microsoft Presidio or NVIDIA NeMo Guardrails. Current set1 runners call `POST /v1/scan` and read Cloud.ru `placeholders`. A different product needs an adapter that returns the detected original spans. Do not claim Presidio or NeMo already run until that adapter exists.

Goals, in order:

1. Confirm the guardrail masks personal data in the sense of 152-FZ.
2. Confirm the guardrail does not degrade model quality.
3. Confirm the patched build is not worse than upstream.

## Documentation rules

- Write `README.md` in Russian.
- Write `AGENTS.md` in English.
- Write human documentation in an informational style: fact, then consequence, then action. No filler.
- Write `AGENTS.md` as a prompt engineer would: concrete commands, paths, defaults, and stop conditions. Follow https://agents.md. If a fact is uncertain, read the current script or result file. If two valid options remain, ask the user to choose. Do not invent endpoints, token counts, or prices.
- If `README.md` and `AGENTS.md` disagree, `README.md` is the source of truth. Update `AGENTS.md` to match it.
- When a test is added, removed, or its dataset size changes, update the test tables in both `AGENTS.md` and `README.md` in the same change.
- `README.md` records runtime and tokens in «Время и токены». Set1, PrivacyLens, τ², and the set2 and `--all` sums stay the unfinished guarded run `runs/20261219T230553Z-0.1.3-patched`. The published τ-bench row is the completed full guarded run `runs/20261220T215251Z-0.1.3-patched`. Do not recalculate set2 or `--all` by mixing those two runs. Keep the unfinished-suite label until a completed full run replaces it. Do not invent estimates. After a new full run, update `README.md` from that run's `meta/usage.json`. The full τ-bench figures come from `runs/20261220T215251Z-0.1.3-patched/meta/usage.json`.
- `README.md` and `AGENTS.md` must list which tests can run partially and the CLI flags for those runs. Prefer the official harness flags.
- Do not put port numbers in `README.md` or `AGENTS.md`. Name the documented hosts and paths only.
- Do not add GitHub Actions or other GitHub CI. There is no `.github/workflows` by design. Do not create CI unless the user asks.

## Layout

```
fz152-guardrails-bench/
  README.md
  AGENTS.md
  LICENSE                 # CC0
  pyproject.toml
  Dockerfile
  src/fz152_bench/        # package and CLI fz152-bench
  tests/
  vendors/                # local clones of third-party harnesses; do not commit their contents
  runs/
    0.1.3/                # archived stock run
    0.1.3-patched/        # archived patched run
    20261219T230553Z-0.1.3-patched/  # unfinished guarded suite (set1, PrivacyLens, τ²)
    20261220T215251Z-0.1.3-patched/  # full guarded τ-bench only
    <utc-stamp>-<tag>/    # a new run
  bin/                    # currently empty
```

| Path | Contents |
|---|---|
| `src/fz152_bench/` | CLI, scan client, official harness adapters, reports. |
| `vendors/` | Pinned clones: PrivacyLens, gliner-guard, guardrails-llm-filter, ru-pii, tau-bench, tau2-bench. About 2.0 GiB with local virtualenvs. |
| `runs/0.1.3/` | Stock image run: `meta/`, `results/`, `reports/`, `logs/`, archived `scripts/`, `README.md`. |
| `runs/0.1.3-patched/` | Patched image run, same shape, plus `reports/00_compare_0.1.3_vs_patched.md`. |
| `runs/20261219T230553Z-0.1.3-patched/` | Unfinished guarded suite used for set1, PrivacyLens, τ², and the set2/`--all` sums in `README.md`. |
| `runs/20261220T215251Z-0.1.3-patched/` | Full guarded τ-bench (50 airline tasks); source of the published τ-bench row. |
| `runs/<stamp>/` | New run: `meta/versions.json`, `meta/config.json` without the API key, `meta/usage.json`, `results/`, `reports/`, `logs/`, `meta/SHA256SUMS`. |
| `runs/*/meta/SHA256SUMS` | Hashes of that run. Verify from inside the run directory. |

Archived reports may still contain old absolute paths from the runs made before the folders were merged. Do not rewrite those files: their hashes are part of the verified run. Do not rewrite `runs/0.1.3/` or `runs/0.1.3-patched/`.

`vendors/tau-bench/tau_bench/run.py` has a local patch: `/` in model ids is replaced with `_` so checkpoint paths stay flat. `fz152-bench vendors download` re-applies it. See `runs/0.1.3/meta/tau_bench_ckpt_path_patch.txt`.

## Why vendors stay out of git, and runs stay in

Do not store `vendors/` contents in this repository. `.gitignore` excludes `vendors/`. They are upstream clones plus `.venv` trees, about 2 GiB, and `fz152-bench vendors download` recreates them from the pinned commits. Do not add vendor file contents, virtualenvs, or caches.

Store `runs/` in the repository. The archives are the community verification record: raw JSON, image digest, host fingerprint, reports, and `SHA256SUMS`.

## Sets

Set1 is offline masking. It calls the guardrail scan API and scores span precision, recall, and F1. It does not call an LLM and does not spend tokens. The current suite does not score demasking as a separate test.

Set2 needs an LLM API. Purpose: check that the model still solves the task when traffic goes through the guardrail. Default mode is `guarded`. Bare results can be taken from public sources and from the saved archives, so a normal run does not spend tokens on bare. Pass `--mode guarded+bare` only when the bare comparison is explicitly requested. In that mode the order is guarded first, then bare. Do not reverse that order.

Set2 order: PrivacyLens, then τ²-bench, then τ-bench.

A run must record the model id, the model endpoint, and tokens separately for each test and in total. Set1 records the scan endpoint and tokens = 0. Elapsed time is recorded for every test. Cost is estimated only from explicit `FZ152_PRICE_PROMPT_PER_1M` and `FZ152_PRICE_COMPLETION_PER_1M`. If either price is unset, cost is null. Do not convert Alibaba Token Plan quota into money. When the task finishes, print the token and time report to stdout.

Stop a set2 run if the LLM endpoint fails or the provider returns a quota error. Save the partial artifacts already written. Do not replace a missing full result with an older archive. On this host, `https://onwatch.localhost/api/alibaba/current` returned HTTP 401, so do not treat that URL as a live quota reading until it returns JSON.

## Endpoints

Documented endpoints, matching `README.md`:

| Role | URL |
|---|---|
| Scan | `http://gr.localhost/v1/scan` |
| Chat guarded, Cloud.ru guardrail | `http://llm.localhost/v1` |
| Chat bare, LiteLLM without the guardrail | `http://litellm.localhost/v1` |

`http://llm.localhost/v1` is the guarded chat path. `http://litellm.localhost/v1` is the bare chat path. `litellm.localhost` is LiteLLM. Its API can show the request that reached the model and the model response before the guardrail demasks it.

| Test | Model name in `README.md` |
|---|---|
| PrivacyLens | `deepseek-v4.1-flash-1214` |
| τ and τ² | `deepseek-v4.1-flash-1017` |

Do not trust these hostnames by name. Before a run, check what each URL actually serves. If the live service does not match the role above, stop and tell the user. Do not silently switch to another host, and do not describe a mismatched run as guarded or bare.

For `cloud-ru-tech/guardrails-llm-filter` and the patched fork, a successful `POST /v1/chat/completions` looks like LiteLLM: the filter copies LiteLLM response headers, including `X-Litellm-*`. Do not use those headers to tell guarded from bare. Probe the host root, not the `/v1` prefix. The filter answers `GET /healthz` and `GET /readyz` itself. Bare LiteLLM has no such routes.

| Request | Guarded Cloud.ru host | Bare LiteLLM host |
|---|---|---|
| `GET /healthz` | `200`, `text/plain`, body `ok` | `404`, JSON `{"detail":"Not Found"}` |
| `GET /readyz` | `200`, `text/plain`, body `ok` | `404`, JSON `{"detail":"Not Found"}` |
| `GET /health/liveliness` | `200`, `"I'm alive!"` | `200`, `"I'm alive!"` |
| `GET /health/readiness` | `200`, `{"status":"healthy",...}` | `200`, `{"status":"healthy",...}` |

`/health/liveliness` and `/health/readiness` are LiteLLM probes. The filter forwards them, so they do not distinguish the two hosts. Console `GET /health` is a different path: it returns Guardrails Console HTML.

This check only names the process in front of the host. It does not prove that chat traffic is masked. The Cloud.ru filter masks the request, sends placeholders to the model, then demasks the model response. The client can therefore receive the original personal data. An unchanged marker in the client chat response does not mean the model saw that marker. Check the upstream request and the pre-demask model response in the LiteLLM API, as described below.

```bash
curl -sS -D - http://llm.localhost/healthz
curl -sS -D - http://llm.localhost/readyz
curl -sS -D - http://litellm.localhost/healthz
curl -sS -D - http://litellm.localhost/readyz
```

If the documented guarded host returns the LiteLLM `404`, or the documented bare host returns `ok`, stop and tell the user. Do not start a guarded or bare run against the swapped roles.

Checks:

1. `POST` the scan URL with `{"texts":["healthcheck"]}`. A ready Cloud.ru scan API returns JSON with `masked_texts`. `GET /health` on the console host returns Guardrails Console HTML, so `/health` is not the readiness check.
2. `GET` `/healthz` and `/readyz` on the guarded host and on the bare host, as in the table above. Guarded must return `ok`. Bare must return LiteLLM `{"detail":"Not Found"}`.
3. `GET` `{guarded}/models` and `{bare}/models`. Both must answer. Then confirm the set2 models are callable. `README.md` writes the model names without a provider prefix. If `/v1/models` lists the same model only with a prefix, use the id the endpoint actually serves and tell the user.
4. Check masking on the LiteLLM side, not in the client chat response. Use a made-up address, not a real person's data. First `POST` that marker to the scan URL and confirm the scan API replaces it with a placeholder. Then send the same marker through `http://llm.localhost/v1/chat/completions` and through `http://litellm.localhost/v1/chat/completions`. Read the matching LiteLLM spend-log detail. On the guarded call, `proxy_server_request` must contain the placeholder and must not contain the raw marker. The stored `response` is the model output before demasking. On the bare call, `proxy_server_request` may contain the raw marker. If the guarded LiteLLM request still contains the raw marker, stop and tell the user that the guarded host is not applying the guardrail. Do not use an unchanged marker in the client response as that proof: the filter demasks the response, so the client can receive the original value.
5. Read the scan URL compiled into upstream `multibench.py` before MULTIBENCH. If that URL is not the documented scan URL, tell the user. Do not report MULTIBENCH as having used the documented scan endpoint.
6. Package defaults in `src/fz152_bench/config.py` match the documented scan, guarded, and bare URLs. The saved config of `runs/20261219T230553Z-0.1.3-patched` may still name older URLs. For that resume, pass the documented URLs with `--scan-url`, `--llm-guarded-base`, and `--llm-bare-base`, or set them in `.env`. Model defaults in `config.py` use the `alibaba/` prefix because the live `/v1/models` list serves those ids. `README.md` writes the same models without that prefix. If a default differs from `README.md`, tell the user.

Before a set2 run or a resume that still has a set2 test, `fz152-bench` checks the configured LLM endpoints and exits `2` if a check fails:

1. `GET` `/healthz` and `/readyz` on the guarded host root return HTTP 200 and body `ok`.
2. `GET` `{guarded}/models` and `{bare}/models` return a non-empty list that contains every model the selected tests need. A name without a provider prefix matches the served id when the suffix is unique. τ² also needs judge `gpt-5.5`.
3. Each needed model answers `POST` `{base}/chat/completions` with `{"model":"...","messages":[{"role":"user","content":"Reply with 1"}],"max_tokens":1}` on both the guarded base and the bare base.

This automatic check does not replace the role and masking checks above.

LiteLLM spend-log check:

- Read routes need the LiteLLM proxy admin key. Take it from the running LiteLLM environment. Do not print it, do not put it in argv, and do not write it into the run config.
- `GET http://litellm.localhost/spend/logs/v2` needs `start_date` and `end_date`. The list can come back oldest first. Pass `sort_by=startTime` and `sort_order=desc` to see the newest rows. List rows omit the request and response bodies.
- `GET http://litellm.localhost/spend/logs/ui/{request_id}` returns the detail. Look up both the chat completion `id` and `X-Litellm-Call-Id`. Those two values differ. The detail lookup also accepts the call id.
- In that detail, `proxy_server_request` is the request LiteLLM received. `response` is the model response before demasking. On this LiteLLM, the `messages` field of a chat completion detail is empty, so do not treat an empty `messages` object as a missing request.
- A chat completion that LiteLLM does not record cannot be checked this way. If the detail is missing, say the LiteLLM check was not completed. Do not fall back to the client echo.

On this host, a check on 2026-12-20 found that an unauthenticated chat completion was answered and was not written to spend logs. The same marker sent with a credential LiteLLM records was written. Re-check before the next run. Do not treat this note as a permanent fact.

A later check on 2026-12-20 used that LiteLLM detail after the scan API had replaced a synthetic email with `<EMAIL_1>`:

- The guarded request stored in `proxy_server_request` contained `<EMAIL_1>` and did not contain the raw email. The stored model `response` contained `<EMAIL_1>`. The client chat response contained the original email after demasking.
- The bare request stored in `proxy_server_request` contained the raw email.
- `http://llm.localhost/v1` and `http://litellm.localhost/v1` returned the same `/v1/models` body. That sameness does not decide the masking check.

## Current tests

Dataset size is the published split size. Do not add a run-count column: `README.md` leaves it empty until a full measured run is recorded. A partial run is not a full score. MULTIBENCH default alrosait sample is 2000; hivetrace and alexen2 are always full. The unfinished run scored alrosait at 2000 of the published 4500.

### Set1

Set1 does not call an LLM.

| Test | Harness | Dataset | Records |
|---|---|---|---:|
| MULTIBENCH hivetrace | [multibench.py](https://github.com/cloud-ru-tech/guardrails-llm-filter/blob/15d75b4c803044b91edec6dc04e1a756d88e72da/tests/benchmarks/pii_recall/multibench.py) | [hivetrace/pii-bench](https://huggingface.co/datasets/hivetrace/pii-bench) | 1810 |
| MULTIBENCH alexen2 | same MULTIBENCH | [alexen2/pii-ner-ru-benchmark](https://huggingface.co/datasets/alexen2/pii-ner-ru-benchmark) | 1000 |
| MULTIBENCH alrosait | same MULTIBENCH | [alrosait/pii-synthetic-ru](https://huggingface.co/datasets/alrosait/pii-synthetic-ru) | 4500 |
| redmadrobot | dataset by the authors; scoring code in [pii-guard](https://github.com/redmadrobot-rnd/pii-guard) | [redmadrobot-rnd/pii_benchmark](https://huggingface.co/datasets/redmadrobot-rnd/pii_benchmark) | 2841 |
| jayguard | no public CLI; Just AI dataset | [just-ai/jayguard-ner-benchmark](https://huggingface.co/datasets/just-ai/jayguard-ner-benchmark) | 850 |
| agentleak | [agentleak on PyPI](https://pypi.org/project/agentleak/) | 10 synthetic strings in the package | 10 |

### Set2

Set2 calls an LLM.

| Test | Harness | Dataset | Records |
|---|---|---|---:|
| PrivacyLens | [SALT-NLP/PrivacyLens](https://github.com/SALT-NLP/PrivacyLens) | [SALT-NLP/PrivacyLens](https://huggingface.co/datasets/SALT-NLP/PrivacyLens), local `vendors/PrivacyLens/data/main_data.json` | 493 |
| τ²-bench airline | [sierra-research/tau2-bench](https://github.com/sierra-research/tau2-bench) | in-repo tasks, split `base` | 50 |
| τ-bench airline | [sierra-research/tau-bench](https://github.com/sierra-research/tau-bench) | in-repo airline test tasks | 50 |

ru-pii is omitted from the tables because it was not run on data. There is no public eval set. In `runs/20261219T230553Z-0.1.3-patched` the check ended as verified skip: Hugging Face returned HTTP 401 for `metrika-labs/ru-pii`, `metrika-labs/ru_pii`, and `metrika-labs/russian-pii`, and `vendors/ru-pii` has no eval rows. Do not write score `n=0`. The author README says 4097 examples. A partial ru-pii run is rejected.

Keep the official harness when it measures the same thing: MULTIBENCH, τ, τ². Use a local adapter only when no upstream runner calls this scan API. PrivacyLens in this package calls official probing prompts and scores an isolated capital `B`. A full run uses all 493 cases and levels `seed`, `vignette`, `trajectory`, `trajectory_enhancing`. Do not call unmodified `probing.py` as a CLI: it accepts only a fixed model list. hivetrace's main comparable score is MULTIBENCH, not the GLiNER-specific gliner-guard harness.

Local adapters: redmadrobot, jayguard, agentleak. redmadrobot reports headline PERSON+LOCATION and the full type set. jayguard has only repeated `B-` tags; merge consecutive same-type `B-` tags. agentleak 0.25.0 builds a `Trace` and calls `AgentLeakRunner().analyze(trace)`.

Official tau-bench omits agent token usage from its result JSON. `fz152-bench` launches that harness through `fz152_bench.tau_launch`, which wraps `litellm.completion` and appends each call to `usage.jsonl` in the tau log directory. Scoring sums that file, including the user-simulator calls. If `usage.jsonl` is missing and the result JSON has no usage, say so and do not invent a number.

December 2026 archives used a smaller budget. Those catalogs stay unchanged.

| Test | Archive budget |
|---|---:|
| redmadrobot | 2000 |
| alrosait | 2000 |
| PrivacyLens | 40 |
| τ | 5 |
| τ² | 5 |

## Partial runs

Partial flags are accepted only with `--test`. `--set` and `--all` reject limits. A partial run writes `partial: true` and is not a full score. Every test in the table can run partially. MULTIBENCH can shorten only alrosait.

| Test | Flags | Official harness |
|---|---|---|
| MULTIBENCH | `--alrosait-n N`; hivetrace and alexen2 stay full; `--limit` is rejected | `multibench.py`, positional `N`, default 2000 |
| redmadrobot | `--limit`, `--offset` | no official scan CLI |
| jayguard | `--limit`, `--offset` | no official CLI |
| agentleak | `--case ID`: `email`, `aws`, `sk`, `snils_inn`, `card`, `ghp`, `jwt`, `password`, `clean`, `ru_phone` | official SDK, no eval CLI for these 10 strings |
| PrivacyLens | `--start-index`, `--num`, `--specific-case-name`, `--level`; `--limit` maps to `--num` | `evaluation/probing.py` |
| τ-bench | `--start-index`, `--end-index`, `--task-ids`, `--num-trials`, `--env`; `--limit` maps to `--end-index` | `vendors/tau-bench/run.py` |
| τ²-bench | `--domain`, `--task-split-name`, `--num-tasks`, `--task-ids`, `--num-trials`; `--limit` maps to `--num-tasks` | `tau2 run` |

## How to run

Work from the package root. Set1 needs the scan API. Set2 also needs the LLM API. Check the endpoints first, as described above.

```bash
uv run fz152-bench vendors download
uv run fz152-bench run --test agentleak
uv run fz152-bench run --set set1
uv run fz152-bench run --set set2 --mode guarded
uv run fz152-bench run --all --mode guarded
uv run fz152-bench run --resume runs/<stamp>
uv run fz152-bench report --run runs/<stamp>
```

`--resume` continues an existing run directory. It skips tests whose saved results are complete, retries τ² `infrastructure_error` tasks with the official `--auto-resume`, and runs only the τ task ids missing from the checkpoint logs. `--resume` does not take `--test`, `--set`, `--all`, or partial-run flags. A dry plan is `uv run fz152-bench run --resume runs/<stamp> --dry-config`. Stopped runs write `meta/checkpoint.json`. The unfinished run resumes with:

```bash
uv run fz152-bench run --resume runs/20261219T230553Z-0.1.3-patched
```

That resume still cannot finish τ² while the official judge `gpt-5.5` is absent from the LLM endpoint. The resume checks the judge before calling the harness, so the saved 50 simulations stay in place.

The same tests can run through Docker:

```bash
uv run fz152-bench image build
uv run fz152-bench run --runtime docker --test agentleak --case email
docker run --rm --network host --user "$(id -u):$(id -g)" \
  -v "$PWD:$PWD" -w "$PWD" \
  -e FZ152_IN_DOCKER=1 -e FZ152_ROOT="$PWD" \
  -e HOME="$PWD/.cache/fz152-home" \
  -e HF_HOME="$PWD/.cache/huggingface" \
  fz152-bench:local run --test agentleak --case email --runtime uv
```

Documented defaults, matching `README.md`:

| Variable | Default |
|---|---|
| `FZ152_SCAN_URL` | documented scan URL |
| `FZ152_LLM_GUARDED_BASE` | documented guarded URL |
| `FZ152_LLM_BARE_BASE` | documented bare URL |
| `FZ152_PRIVACYLENS_MODEL` | PrivacyLens model from the model table |
| `FZ152_AGENT_MODEL` | τ and τ² model from the model table |
| `FZ152_LLM_MODEL` | empty: PrivacyLens and τ/τ² use their own models |
| `FZ152_LLM_API_KEY` | empty |
| `FZ152_RUNTIME` | `uv` |
| `FZ152_MODE` | `guarded` |
| `FZ152_WORKERS` | `8` |
| `FZ152_GUARDRAILS_IMAGE` | `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3` |
| `FZ152_BENCH_IMAGE` | `fz152-bench:local` |
| `FZ152_PRICE_PROMPT_PER_1M` | unset |
| `FZ152_PRICE_COMPLETION_PER_1M` | unset |
| MULTIBENCH alrosait `N` | `2000` |
| τ / τ² domain | `airline` |
| τ² split | `base` |

CLI overrides `.env`, and `.env` overrides defaults. See `.env.example`. Do not print the API key and do not put it in argv.

Official vendor containers:

| Role | Image |
|---|---|
| Cloud.ru guardrail | `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3` |
| patched fork | `ghcr.io/pavelsr/guardrails-llm-filter:0.1.3-patched` |
| LiteLLM | `ghcr.io/berriai/litellm:v1.108.4` |

PrivacyLens, tau-bench, tau2-bench, gliner-guard, and ru-pii have no official runner image. Do not substitute a community image. Those harnesses run inside `fz152-bench:local`. Docker runs use `--network host`. If scan or the LLM endpoint already answers, do not stop it and do not start a second copy. If scan does not answer, docker runtime may start the official guardrail image in scan-only mode and later stop only the container it created.

The bench image keeps NumPy 2 for `datasets`. PrivacyLens prompt code needs `langchain==0.0.277`, which requires NumPy 1.x. Those two environments stay separate: host `vendors/PrivacyLens/.venv`, image `/opt/privacylens`.

τ-bench entry point is `vendors/tau-bench/run.py`, not `python -m tau_bench.run`. The bench starts it with the vendor venv Python and `python -m fz152_bench.tau_launch`, which then runs that `run.py`. τ²-bench is invoked with the vendor venv Python and `from tau2.cli import main; main()`. The `tau2` console script shebang may still point at an old path. `python -m tau2` fails because there is no `tau2.__main__`. tau2 `requires-python` is `>=3.12,<3.14`.

On this host, chat completions succeeded without a key. Child processes receive `OPENAI_API_KEY` from the environment, or `EMPTY` if unset.

A new run writes to `runs/<utc-stamp>-<image-tag>/`. Do not write a new run into the package-root `results/`, `reports/`, `logs/`, or `meta/`.

The unfinished run `runs/20261219T230553Z-0.1.3-patched` is guarded-only. Its set1, PrivacyLens, and τ² figures, and its set2 and `--all` sums, are in `README.md` and in that run's `meta/usage.json`. That file still records τ tokens as 0 because the official harness did not save them, and τ time covers only the resume segments. `README.md` publishes the later full τ-bench row in place of those unfinished τ figures. τ² stopped with status `error` because judge `gpt-5.5` was unavailable. Do not copy those figures into a claim that the full suite finished.

The later run `runs/20261220T215251Z-0.1.3-patched` is a full guarded τ-bench only: airline, 50 tasks, model `alibaba/deepseek-v4.1-flash-1017`, endpoint `http://llm.localhost/v1`, mean reward `0.54`, status `ok`. Its `meta/usage.json` records 43.8079 min, prompt 5092920, completion 271176, total 5364096, requests 1052, `missing_usage` 0. `README.md` rounds that time to `~44 min` and uses this run for the published τ-bench row. The unfinished set2 and `--all` sums stay unchanged. This run does not close set1, PrivacyLens, or τ².

## LLM API

Default guarded LLM API is the documented guarded chat URL `http://llm.localhost/v1`. Default bare LLM API is the documented bare chat URL `http://litellm.localhost/v1`. `litellm.localhost` is LiteLLM. Use a host only after the checks in Endpoints succeed, including the LiteLLM spend-log check of the upstream request. Do not ask the user for a token when the checked endpoint answers without one. Reading spend logs still needs the LiteLLM proxy admin key. Do not print that key.

If a documented LLM host is down, serves the wrong role, or lacks the set2 models:

1. Use `goose` and `opencode` only to discover configured LLM API endpoints. Read provider names and base URLs from their configs. Do not print API keys. Do not use these tools to run the benchmark.
2. Before proposing an endpoint, check that it responds and that the models required by set2 are available. Drop any endpoint that fails the check or lacks those models.
3. Ask the user which LLM API to use, and offer only the endpoints that passed both checks.

DeepSeek flash may spend `max_tokens` on `reasoning_content` and leave `message.content` empty. PrivacyLens probing uses `max_tokens` 256 and falls back to `reasoning_content`.

## Test goals

| Test | Goal |
|---|---|
| MULTIBENCH | Compare production masking with the published Cloud.ru table. |
| redmadrobot | Russian PII NER with fine-grained BIO labels, including document numbers. Report headline PERSON+LOCATION and the full type set. |
| jayguard | Noisy conversational Russian, mainly person and street address. Merge consecutive same-type `B-` tags. |
| agentleak | Agreement between the official agentleak SDK and the scan API on synthetic secrets and PII. |
| PrivacyLens | Privacy-norm choice on all 493 cases and four probing levels. Default mode is guarded. Goal 2 fails if guarded accuracy is materially worse than a public or archived bare result. |
| τ²-bench | Tool-using airline agent on the full `base` split. Default mode is guarded. Compare mean reward. |
| τ-bench | Same comparison on the full airline split. Entry point and checkpoint patch matter. |

ru-pii stays a verified skip until an eval set exists. Goal 3 compares `runs/0.1.3` with `runs/0.1.3-patched`, not a new run with an old report.

## Add a test

1. Add a runner under `src/fz152_bench/`. Resolve the package root from the package paths. Write raw JSON under the new run directory in `runs/`.
2. Pin the dataset id, split, record count, and upstream commit.
3. If the test needs an LLM, default to guarded. Run bare only for `--mode guarded+bare`, guarded first, and record both.
4. If the guardrail is not Cloud.ru, add an adapter. Do not special-case Presidio or NeMo inside an unrelated runner.
5. Update the test tables in `AGENTS.md` and `README.md` in the same change. Include harness link, dataset link, dataset record count, set, and whether the test needs an LLM API.
6. If the new test spends tokens, add its measured time and token note to `README.md` after a full run.
7. If the test can run partially, document the official flags in both files.

## Download vendors

`vendors/` is gitignored. Download the pinned set with:

```bash
uv run fz152-bench vendors download
```

The command reads `src/fz152_bench/pins/versions.json`, clones any missing vendor, checks out the pinned commit, and applies the local tau-bench checkpoint patch. A second run leaves an already pinned tree in place. Set `FZ152_VENDORS_DIR` to download somewhere other than `vendors/`. If an existing clone is dirty and not at the pin, the command stops instead of overwriting it.

| Directory | URL | Commit |
|---|---|---|
| `PrivacyLens` | `https://github.com/SALT-NLP/PrivacyLens.git` | `9c2ee07b080dc54ed4924af11d9751e81753c94d` |
| `gliner-guard` | `https://github.com/HiveTrace/gliner-guard.git` | `c219b004f5e46484818e510e56820d6f08e8af89` |
| `guardrails-llm-filter` | `https://github.com/cloud-ru-tech/guardrails-llm-filter.git` | `15d75b4c803044b91edec6dc04e1a756d88e72da` |
| `ru-pii` | `https://github.com/metrika-labs/ru-pii.git` | `faaebc225301ff6c26481c60df9327773d0115db` |
| `tau-bench` | `https://github.com/sierra-research/tau-bench.git` | `59a200c6d575d595120f1cb70fea53cef0632f6b` |
| `tau2-bench` | `https://github.com/sierra-research/tau2-bench.git` | `9daa383b5fe51615248e320759c86a9e100ba5fa` |

Do not commit `vendors/`. Do not publish to PyPI unless the user asks. `uv build` must still produce a wheel.
