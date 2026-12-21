# Environment fingerprint

## Host

See `host_fingerprint.txt`.

## Guardrails

- Image: `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
- Digest: see `guardrails_image_digest.txt`
- Compose service: `guardrails` in `/home/a/dockerfiles/litellm-vi`
- Scan API: `http://127.0.0.1:9080/v1/scan`
- Data plane: `http://127.0.0.1:8080` (also via Caddy `http://litellm.localhost`)

## LiteLLM

- Image: from litellm-vi `.env` (`DOCKER_IMAGE`)
- Guarded client base: `http://litellm.localhost/v1`
- Bare client base: `http://127.0.0.1:4000/v1`

## Models (set 2)

| Bench | LiteLLM `model` id |
|---|---|
| PrivacyLens | `alibaba/deepseek-v4.1-flash-1214` |
| τ²-bench | `alibaba/deepseek-v4.1-flash-1017` |
| τ-bench | `alibaba/deepseek-v4.1-flash-1017` |

## Repro

```bash
cd /mnt/raid1/vimos/APPS/fz152
# offline
FZ152_WORKERS=12 uv run scripts/run_set1_offline.py
bash scripts/run_multibench_official.sh
uv run scripts/run_set1_fix_loaders.py
uv run scripts/run_agentleak_v2.py
# LLM (before 03:00)
uv run scripts/run_privacylens.py --n 40 --deadline 03:00
bash scripts/run_tau2.sh
bash scripts/run_tau.sh
uv run scripts/write_reports.py
```

## Integrity

`SHA256SUMS` lists hashes of `results/`, `reports/`, `scripts/`, `meta/` at generation time.
Regenerate after final runs:

```bash
( cd /mnt/raid1/vimos/APPS/fz152 && find results reports scripts meta -type f | sort | xargs sha256sum ) > meta/SHA256SUMS
```
