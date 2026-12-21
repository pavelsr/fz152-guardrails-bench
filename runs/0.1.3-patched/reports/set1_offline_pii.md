# Set 1 — offline PII masking (no LLM API)

- Generated (UTC): `2026-12-18T23:54:25Z`
- Guardrails image: `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
- Digest: `ghcr.io/pavelsr/guardrails-llm-filter@sha256:5f59d89bb5b63b81e2ebcfbe644e9697e7cb87c39ee7b7e77d8320f639aa14e4`
- Scan API: `http://127.0.0.1:9080/v1/scan`
- Vendor pin: `{}`

## Method

Each example is sent to `POST /v1/scan` (production masking path).
Span-level micro precision/recall/F1 vs gold entities. Overlap = TP.
Naive control (predict nothing) stored beside each bench as `*.naive_control.json`.
Raw per-case JSON under `results/set1/`.

## Results

| Bench | n | Precision | Recall | F1 | Notes |
|---|---:|---:|---:|---:|---|
| `alexen2_pii_ner_ru` | 1000 | 0.988636 | 0.822047 | 0.897678 | ΔF1 vs MULTIBENCH.md published -0.000 |
| `alrosait_pii_synthetic_ru` | 2000 | 0.923604 | 0.751071 | 0.82845 | ΔF1 vs MULTIBENCH.md published -0.001 |
| `hivetrace_pii_bench` | 1810 | 0.99867 | 0.90102 | 0.947335 | ΔF1 vs MULTIBENCH.md published +0.016 |
| `jayguard_ner_benchmark` | 850 | 0.7851 | 0.283497 | 0.416572 |  |
| `redmadrobot_pii_benchmark` | 2000 | 0.980533 | 0.23913 | 0.384492 |  |
| `ru_pii_hf` | — | — | — | — | ERROR: ru-pii HF dataset not found (Dataset 'metrika-labs/ru_pii' doesn't exist on the  |
| `ru_pii_local` | 0 | 0.0 | 0.0 | 0.0 |  |

## Comparison to published MULTIBENCH.md

Upstream published (span-level):

| Dataset | Published F1 | Published P | Published R |
|---|---:|---:|---:|
| hivetrace/pii-bench | 93.1% | 99.9% | 87.2% |
| alexen2 | 89.8% | 98.9% | 82.2% |
| alrosait | 82.9% | 92.4% | 75.1% |

Significant difference threshold used here: |ΔF1| ≥ 0.03 (3 pp).

## Artifacts

- Runner: `scripts/run_set1_offline.py`, `scripts/run_set1_fix_loaders.py`
- Official harness: `scripts/run_multibench_official.sh`
- agentleak: `scripts/run_agentleak_v2.py` → `results/set1/agentleak/`
- License: `LICENSE` (CC0)
