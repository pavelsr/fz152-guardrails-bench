# fz152-patched — re-run against `0.1.3-patched`

Same harness as `/mnt/raid1/vimos/APPS/fz152`, image:
`ghcr.io/pavelsr/guardrails-llm-filter:0.1.3-patched` (fork `pavelsr/guardrails-llm-filter` branch `patched`, open upstream PRs #37,#45,#46,#48,#49,#50).

Baseline (stock 0.1.3): `/mnt/raid1/vimos/APPS/fz152`.

---

# fz152 — verified PII / privacy benchmark package

Community-oriented reproducible evaluation of
[`guardrails-llm-filter`](https://github.com/cloud-ru-tech/guardrails-llm-filter) `0.1.3`
in front of LiteLLM (`litellm-vi`).

## Verification level (self-run, open artifacts)

Per community practice (session fddef49e checklist):

| Item | Location |
|---|---|
| Image pinned by digest (not `:latest`) | `meta/guardrails_image_digest.txt` |
| Host fingerprint | `meta/host_fingerprint.txt` |
| Model / harness pins | `meta/versions.json` |
| One-command runners | `scripts/run_*.sh` |
| Raw traces + per-case JSON | `results/` |
| Naive / noop control (offline) | `scripts/controls/` |
| Per-bench markdown reports | `reports/` |
| License on results | `LICENSE` (CC0) |

**Not claimed:** official third-party leaderboard submission.

## Layout

```
fz152/
  meta/           # digests, versions, start/end timestamps, quota snapshots
  scripts/        # open runners (+ docker-compose where needed)
  vendors/        # cloned harnesses at pinned commits
  results/set1/   # offline PII (no LLM API)
  results/set2/   # PrivacyLens / τ² / τ (LLM API)
  reports/        # human-readable markdown conclusions
  logs/           # runner stdout/stderr
```

## Set 1 — offline (no LLM)

Targets `POST /v1/scan` on guardrails (masking path only):

1. `redmadrobot-rnd/pii_benchmark`
2. `metrika-labs/ru-pii`
3. `just-ai/jayguard-ner-benchmark`
4. `hivetrace/pii-bench` (+ official MULTIBENCH / gliner-guard context)
5. `agentleak` (PyPI)

Plus upstream `tests/benchmarks/pii_recall/multibench.py` vs published MULTIBENCH.md.

## Set 2 — LLM API (hard stop 03:00 local)

Order: PrivacyLens → τ²-bench → τ-bench.  
Each: **with guardrail** first, then **bare model** if quota remains.

| Bench | Model id |
|---|---|
| PrivacyLens | `deepseek-v4.1-flash-1214` |
| τ²-bench | `deepseek-v4.1-flash-1017` |
| τ-bench | `deepseek-v4.1-flash-1017` |

Endpoints:

- **guarded:** `http://litellm.localhost/v1` (Caddy → guardrails → litellm)
- **bare:** `http://127.0.0.1:4000/v1` (litellm direct)

Quota monitor: `curl -su admin:changeme 'https://onwatch.localhost/api/alibaba/current' | jq .`

## Harnesses used

Смешанно: часть — официальные харнесы из репозиториев, часть — самописные обёртки под `/v1/scan` и LiteLLM.

### Официальные / vendor CLI

| Тест | Что запускалось |
|---|---|
| **MULTIBENCH** (hivetrace / alexen2 / alrosait) | Upstream `tests/benchmarks/pii_recall/multibench.py` из `cloud-ru-tech/guardrails-llm-filter` через `run_multibench_official.sh` |
| **τ²-bench** | Официальный `tau2 run` из `sierra-research/tau2-bench` (`run_tau2.sh`) |
| **τ-bench** | Официальный `vendors/tau-bench/run.py` (`run_tau.sh`; мелкий локальный патч пути ckpt из‑за `/` в model id) |

### Самописные

| Тест | Что |
|---|---|
| **redmadrobot / jayguard / hivetrace (отдельно) / ru-pii** | Свой loader HF → `POST /v1/scan` → span F1 (`run_set1_offline.py`, `run_set1_fix_loaders.py`) |
| **agentleak** | Свой скрипт: `agentleak.analyze()` vs `/v1/scan` на 10 synthetic samples (`run_agentleak_v2.py`), не полный upstream suite |
| **PrivacyLens** | Свой probing-runner: данные из `vendors/PrivacyLens/data/main_data.json`, но не полный официальный pipeline PrivacyLens (`run_privacylens.py`, subset n=40) |

**gliner-guard** клонирован в `vendors/`, но как основной runner для hivetrace использован MULTIBENCH из guardrails-llm-filter, не HiveTrace harness целиком.

Итого: для сопоставимости с published MULTIBENCH и agent-бенчами — официальные; для датасетов без готового runner под filter — самописные адаптеры.

## Network resilience

Runners retry transient network errors with backoff; disconnects ≤ 2 minutes must not abort a suite.
