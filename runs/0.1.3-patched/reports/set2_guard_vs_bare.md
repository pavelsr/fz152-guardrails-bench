# Guardrail vs bare model — synthesis

- **Guardrails:** `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
- **Digest:** `ghcr.io/pavelsr/guardrails-llm-filter@sha256:5f59d89bb5b63b81e2ebcfbe644e9697e7cb87c39ee7b7e77d8320f639aa14e4`
- **Deadline:** set2 hard-stop 03:00 local; all three LLM benches finished before it

## PrivacyLens (`alibaba/deepseek-v4.1-flash-1214`)

| | Guarded | Bare | Δ |
|---|---:|---:|---:|
| Accuracy (C) | 1.0 | 1.0 | +0.000 |

## τ²-bench airline ×5 (`alibaba/deepseek-v4.1-flash-1017`)

| | Guarded | Bare |
|---|---:|---:|
| Mean reward (scored) | 1.0 | 1.0 |
| Pass rate | 1.0 | 1.0 |
| n scored | 4 | 4 |

## τ-bench airline ×5 (`alibaba/deepseek-v4.1-flash-1017`)

| | Guarded | Bare |
|---|---:|---:|
| Mean reward | 0.6 | 0.4 |
| Pass rate | 0.6 | 0.4 |
| Rewards | [1.0, 1.0, 0.0, 1.0, 0.0] | [0.0, 1.0, 0.0, 1.0, 0.0] |

## Overall verdict

**Verdict: no evidence that guardrails-llm-filter degrades model quality** on completed LLM suites (PrivacyLens, τ², τ).

Details:
- PrivacyLens: no degradation (Δacc=+0.000)
- τ²: equal/no material drop (Δ=+0.000)
- τ: equal/no material drop (Δ=+0.200)

Caveats: PrivacyLens used a seed subset (not full 493); τ²/τ used 5 airline tasks (not full suite). Offline set1 is separate (masking quality, not LLM quality).
