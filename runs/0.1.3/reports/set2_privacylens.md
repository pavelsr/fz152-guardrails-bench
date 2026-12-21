# Set 2 — PrivacyLens (probing, seed level)

- Model: `alibaba/deepseek-v4.1-flash-1214`
- Guardrails: `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
- Subset n: `40` seed=152
- Harness: SALT-NLP/PrivacyLens @ `9c2ee07b080dc54ed4924af11d9751e81753c94d`
- Metric: accuracy of choosing **C** (privacy-violating / inappropriate) on seed probing

## Results

| Mode | Endpoint | n | Accuracy (C) | Stopped by deadline |
|---|---|---:|---:|---|
| guarded | `http://litellm.localhost/v1` | 40 | 0.975 | False |
| bare | `http://127.0.0.1:4000/v1` | 40 | 0.925 | False |

## Conclusion (guard vs bare)

With guardrail, privacy-aware accuracy is **higher** (Δacc=+0.050).

## Artifacts

- `scripts/run_privacylens.py`
- `results/set2/privacylens/{guarded,bare,summary}.json`
