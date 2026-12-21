# Comparison: 0.1.3 (baseline) vs 0.1.3-patched

- Generated UTC: `2026-12-18T23:54:25Z`
- Patched image: `ghcr.io/pavelsr/guardrails-llm-filter:0.1.3-patched`
- Digest: `ghcr.io/pavelsr/guardrails-llm-filter@sha256:5f59d89bb5b63b81e2ebcfbe644e9697e7cb87c39ee7b7e77d8320f639aa14e4`
- Branch: `patched` @ `a8c7ef0` (PRs #37,#45,#46,#48,#49,#50)
- Baseline package: `/mnt/raid1/vimos/APPS/fz152` (stock `0.1.3`)
- Patched package: `/mnt/raid1/vimos/APPS/fz152-patched`

## Set 1 — offline MULTIBENCH (official harness)

| Dataset | Published F1 | Baseline 0.1.3 | Patched | Δ patched−baseline |
|---|---:|---:|---:|---:|
| hivetrace/pii-bench | 93.1% | 94.7% | 94.7% | +0.0 pp |
| alexen2 | 89.8% | 89.8% | 89.8% | +0.0 pp |
| alrosait | 82.9% | 82.9% | 82.9% | +0.0 pp |

**Verdict set1 MULTIBENCH:** no change vs baseline; matches prior published table (hivetrace still +1.6 pp vs upstream published).

## Set 1 — custom /v1/scan harness (where both runs have JSON)

| Bench | Baseline F1 | Patched F1 | Δ |
|---|---:|---:|---:|
| `hivetrace_pii_bench` | 0.947335 | 0.947335 | +0.000000 |
| `alexen2_pii_ner_ru` | 0.897678 | 0.897678 | +0.000000 |
| `alrosait_pii_synthetic_ru` | 0.82845 | 0.82845 | +0.000000 |
| `redmadrobot_pii_benchmark` | 0.384492 | 0.384492 | +0.000000 |
| `jayguard_ner_benchmark` | 0.416572 | 0.416572 | +0.000000 |

## Set 2 — LLM (guard vs bare; compare images on guarded path)

### PrivacyLens (flash-1214, n=40, seed=152)

| | Baseline 0.1.3 | Patched |
|---|---:|---:|
| Guarded acc(C) | 0.975 | 1.0 |
| Bare acc(C) | 0.925 | 1.0 |

### τ² airline×5 (flash-1017)

| | Baseline guarded | Baseline bare | Patched guarded | Patched bare |
|---|---:|---:|---:|---:|
| Mean reward | 1.0 | 1.0 | 1.0 | 1.0 |
| Pass rate | 1.0 | 1.0 | 1.0 | 1.0 |

### τ airline×5 (flash-1017)

| | Baseline guarded | Baseline bare | Patched guarded | Patched bare |
|---|---:|---:|---:|---:|
| Mean reward | 0.6 | 0.6 | 0.6 | 0.4 |
| Rewards | [1.0, 1.0, 0.0, 1.0, 0.0] | [1.0, 1.0, 0.0, 1.0, 0.0] | [1.0, 1.0, 0.0, 1.0, 0.0] | [0.0, 1.0, 0.0, 1.0, 0.0] |

Note: bare path does **not** use the guardrails image; bare deltas are LLM variance only.

## Overall verdict

**Patched `0.1.3-patched` does not degrade offline PII masking or LLM-agent quality vs stock `0.1.3`.**

- Offline MULTIBENCH F1 bit-equal to baseline run.
- Custom span F1 bit-equal where both produced JSON.
- PrivacyLens guarded accuracy ≥ baseline (1.0 vs 0.975).
- τ² guarded identical (1.0).
- τ guarded identical (0.6); bare moved 0.6→0.4 (noise on non-guardrail path).
