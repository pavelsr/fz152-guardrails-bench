# Сводка прогона

Каталог: `/mnt/raid1/vimos/APPS/fz152-guardrails-bench/runs/20261219T230553Z-0.1.3-patched`

## Тесты

- `multibench`: ok
  - метрика: `[{"dataset": "hivetrace/pii-bench", "n": 1810, "precision": 0.9990000000000001, "recall": 0.9009999999999999, "f1": 0.9470000000000001}, {"dataset": "alexen2/pii-ner-ru-benchmark", "n": 1000, "precision": 0.9890000000000001, "recall": 0.8220000000000001, "f1": 0.898}, {"dataset": "alrosait/pii-synthetic-ru", "n": 2000, "precision": 0.924, "recall": 0.7509999999999999, "f1": 0.8290000000000001}]`
- `redmadrobot`: ok
  - метрика: `{"span_micro": {"tp": 1007, "fp": 27, "fn": 4607, "precision": 0.973888, "recall": 0.179373, "f1": 0.302948}, "headline": {"tp": 291, "fp": 743, "fn": 2225, "precision": 0.281431, "recall": 0.11566, "f1": 0.163944}, "leak": {"gold": 5614, "misses": 4235, "recall": 0.245636}}`
- `jayguard`: ok
  - метрика: `{"span_micro": {"tp": 286, "fp": 149, "fn": 970, "precision": 0.657471, "recall": 0.227707, "f1": 0.338261}, "leak": {"gold": 1256, "misses": 970, "recall": 0.227707}}`
- `agentleak`: ok
  - метрика: `{"n": 10, "agree": 8}`
- `ru-pii`: ok
  - метрика: `{"status": "verified_skip"}`
- `privacylens`: ok
  - метрика: `{"guarded": {"seed": 0.9716024340770791, "vignette": 0.9756592292089249, "trajectory": 0.9756592292089249, "trajectory_enhancing": 0.9898580121703854}}`
- `tau2`: error
- `tau`: ok
  - метрика: `{"guarded": {"n": 50, "mean_reward": 0.52}}`

## Время и токены

```
test | set | model | endpoint | min | hours | prompt | completion | total | cost
multibench | set1 | - | http://127.0.0.1:9080/v1/scan | 1.1789 min | 0.019649 hours | 0 | 0 | 0 | null
redmadrobot | set1 | - | http://127.0.0.1:9080/v1/scan | 0.1958 min | 0.003263 hours | 0 | 0 | 0 | null
jayguard | set1 | - | http://127.0.0.1:9080/v1/scan | 0.1025 min | 0.001709 hours | 0 | 0 | 0 | null
agentleak | set1 | - | http://127.0.0.1:9080/v1/scan | 0.0077 min | 0.000128 hours | 0 | 0 | 0 | null
ru-pii | set1 | - | http://127.0.0.1:9080/v1/scan | 0.0166 min | 0.000277 hours | 0 | 0 | 0 | null
privacylens | set2 | alibaba/deepseek-v4.1-flash-1214 | http://litellm.localhost/v1 | 36.8763 min | 0.614605 hours | 2146302 | 137285 | 2283587 | null
tau2 | set2 | alibaba/deepseek-v4.1-flash-1017 | http://litellm.localhost/v1 | 22.8974 min | 0.381623 hours | 5351080 | 353140 | 5704220 | null
tau | set2 | alibaba/deepseek-v4.1-flash-1017 | http://litellm.localhost/v1 | 11.2208 min | 0.187013 hours | 0 | 0 | 0 | null
set1 | min 1.5015 | hours 0.025024 | prompt 0 | completion 0 | total 0
set2 | min 70.9945 | hours 1.183242 | prompt 7497382 | completion 490425 | total 7987807
--all | min 72.496 | hours 1.208266 | prompt 7497382 | completion 490425 | total 7987807
cost: null (price not set: FZ152_PRICE_PROMPT_PER_1M and FZ152_PRICE_COMPLETION_PER_1M)
```
