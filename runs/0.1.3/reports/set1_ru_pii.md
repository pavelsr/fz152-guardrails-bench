# metrika-labs/ru-pii

## Status: not runnable as a dataset eval

[`metrika-labs/ru-pii`](https://github.com/metrika-labs/ru-pii) is a **model card / README**
pointing at Hugging Face collection
[Russian PII](https://huggingface.co/collections/metrika-labs/russian-pii).

What exists publicly:

- Model: `metrika-labs/ru-pii-ner-gliner2.5`
- Related dataset on Hub (OCR, not the 4097-example PII set): `metrika-labs/ru-ocr-benchmark-hard`

The 4 097-example synthetic/manual PII dataset described in the README is **not**
published as a loadable HF dataset under the probed ids (`metrika-labs/ru-pii`,
`metrika-labs/russian-pii`, `metrika-labs/ru_pii`).

## What we did instead

Documented the gap in `results/set1/ru_pii_hf.error.json` and covered Russian PII
via overlapping public sets already in MULTIBENCH / custom harness:

- `hivetrace/pii-bench`
- `redmadrobot-rnd/pii_benchmark`
- `just-ai/jayguard-ner-benchmark`
- `alrosait/pii-synthetic-ru`

## Guardrails version

`ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`
