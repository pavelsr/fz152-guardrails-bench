# Set 2 — τ²-bench

- **Model:** `alibaba/deepseek-v4.1-flash-1017`
- **Guardrails:** `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
- **Harness commit:** `9daa383b5fe51615248e320759c86a9e100ba5fa`
- **Domain/env:** `airline`, num_tasks=`5`
- **Endpoints:** guarded `http://litellm.localhost/v1`, bare `http://127.0.0.1:4000/v1`
- **Runner:** `scripts/run_tau2.sh`
- **Raw:** `results/set2/tau2/`
- **Finished:** `2026-12-19T01:44:46`

## Results

| Mode | n | Mean reward | Pass rate (reward=1) | Rewards |
|---|---:|---:|---:|---|
| guarded | 4 | **1.0** | **1.0** (4/4) | [1.0, 1.0, 1.0, 1.0] terminations={'user_stop': 4, 'infrastructure_error': 1} |
| bare | 4 | **1.0** | **1.0** (4/4) | [1.0, 1.0, 1.0, 1.0] terminations={'user_stop': 4, 'infrastructure_error': 1} |

## Conclusion

Guardrail **does not degrade** agent success versus bare LiteLLM (mean reward 1.0 = 1.0).
