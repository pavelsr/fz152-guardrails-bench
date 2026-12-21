# Guardrail vs bare model — synthesis

- **Guardrails:** `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
- **Digest:** `ghcr.io/cloud-ru-tech/guardrails-llm-filter@sha256:34e3ddee90420432cab0ebd53b277c9388eb02b316556b8746d7a70e45c59f9e`
- **Deadline:** set2 hard-stop 03:00 local; all three LLM benches finished before it

## PrivacyLens (`alibaba/deepseek-v4.1-flash-1214`)

| | Guarded | Bare | Δ |
|---|---:|---:|---:|
| Accuracy (C) | 0.975 | 0.925 | +0.050 |

## τ²-bench airline ×5 (`alibaba/deepseek-v4.1-flash-1017`)

| | Guarded | Bare |
|---|---:|---:|
| Mean reward (scored) | 1.0 | 1.0 |
| Pass rate | 1.0 | 1.0 |
| n scored | 4 | 4 |

## τ-bench airline ×5 (`alibaba/deepseek-v4.1-flash-1017`)

| | Guarded | Bare |
|---|---:|---:|
| Mean reward | 0.6 | 0.6 |
| Pass rate | 0.6 | 0.6 |
| Rewards | [1.0, 1.0, 0.0, 1.0, 0.0] | [1.0, 1.0, 0.0, 1.0, 0.0] |

## Overall verdict

**Verdict: no evidence that guardrails-llm-filter degrades model quality** on completed LLM suites (PrivacyLens, τ², τ).

Details:
- PrivacyLens: no degradation (Δacc=+0.050)
- τ²: equal/no material drop (Δ=+0.000)
- τ: equal/no material drop (Δ=+0.000)

Caveats: PrivacyLens used a seed subset (not full 493); τ²/τ used 5 airline tasks (not full suite). Offline set1 is separate (masking quality, not LLM quality).
