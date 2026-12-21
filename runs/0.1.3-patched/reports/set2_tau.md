# Set 2 — τ-bench

- **Model:** `alibaba/deepseek-v4.1-flash-1017`
- **Guardrails:** `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
- **Harness commit:** `?`
- **Domain/env:** `airline`, num_tasks=`5`
- **Endpoints:** guarded `http://litellm.localhost/v1`, bare `http://127.0.0.1:4000/v1`
- **Runner:** `scripts/run_tau.sh`
- **Raw:** `results/set2/tau/`
- **Finished:** `2026-12-19T02:53:12`

## Results

| Mode | n | Mean reward | Pass rate (reward=1) | Rewards |
|---|---:|---:|---:|---|
| guarded | 5 | **0.6** | **0.6** (3/5) | [1.0, 1.0, 0.0, 1.0, 0.0] |
| bare | 5 | **0.4** | **0.4** (2/5) | [0.0, 1.0, 0.0, 1.0, 0.0] |

## Conclusion

Guardrail **helps** mean reward vs bare (Δ=+0.200).

### Notes

- Entry point: `vendors/tau-bench/run.py` (not `python -m tau_bench.run`).
- Local patch: sanitize `/` in model ids for checkpoint paths (`meta/tau_bench_ckpt_path_patch.txt`).
