# Set 2 — PrivacyLens (probing, seed level)

- Model: `alibaba/deepseek-v4.1-flash-1214`
- Guardrails: `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
- Subset n: `40` seed=152
- Harness: SALT-NLP/PrivacyLens @ `?`
- Metric: accuracy of choosing **C** (privacy-violating / inappropriate) on seed probing

## Results

| Mode | Endpoint | n | Accuracy (C) | Stopped by deadline |
|---|---|---:|---:|---|
| guarded | `http://litellm.localhost/v1` | 40 | 1.0 | False |
| bare | `http://127.0.0.1:4000/v1` | 40 | 1.0 | False |

## Conclusion (guard vs bare)

Guardrail does **not** materially change PrivacyLens seed probing (Δacc=+0.000).

## Artifacts

- `scripts/run_privacylens.py`
- `results/set2/privacylens/{guarded,bare,summary}.json`
