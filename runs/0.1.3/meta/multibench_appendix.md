
## Official MULTIBENCH.py vs published MULTIBENCH.md

| Dataset | Published F1 | This run F1 | ΔF1 | ΔRecall |
|---|---:|---:|---:|---:|
| hivetrace/pii-bench | 93.1% | 94.7% | **+1.6 pp** | +2.9 pp |
| alexen2 | 89.8% | 89.8% | 0.0 | 0.0 |
| alrosait | 82.9% | 82.9% | 0.0 | 0.0 |

**Verdict:** no significant regressions. Only notable change is **higher** recall/F1 on hivetrace (not a drop). alexen2/alrosait bit-exact match to published table.

### Other benches (custom harness → /v1/scan)

| Bench | F1 | Notes |
|---|---:|---|
| redmadrobot-rnd/pii_benchmark | 38.4% | Fine-grained BIO (STREET/HOUSE/URL…); regex covers structured PII more than NER address parts |
| just-ai/jayguard-ner-benchmark | 41.7% | Many GPE/STREET_ADDRESS spans; partial overlap with regex rules |
| metrika-labs/ru-pii | n/a | Vendor README/model card only; no public HF eval set (`metrika-labs/ru-pii-ner-gliner2.5` is a model) |
| agentleak 0.24.1 | see `results/set1/agentleak/` | Local detector vs /v1/scan on 10 synthetic samples |

