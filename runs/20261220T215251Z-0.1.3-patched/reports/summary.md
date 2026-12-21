# Сводка прогона

Каталог: `/mnt/raid1/vimos/APPS/fz152-guardrails-bench/runs/20261220T215251Z-0.1.3-patched`

## Тесты

- `tau`: ok
  - метрика: `{"guarded": {"n": 50, "mean_reward": 0.54}}`

## Время и токены

```
test | set | model | endpoint | min | hours | prompt | completion | total | cost
tau | set2 | alibaba/deepseek-v4.1-flash-1017 | http://llm.localhost/v1 | 43.8079 min | 0.730131 hours | 5092920 | 271176 | 5364096 | null
set1 | min 0.0 | hours 0.0 | prompt 0 | completion 0 | total 0
set2 | min 43.8079 | hours 0.730131 | prompt 5092920 | completion 271176 | total 5364096
--all | min 43.8079 | hours 0.730131 | prompt 5092920 | completion 271176 | total 5364096
cost: null (price not set: FZ152_PRICE_PROMPT_PER_1M and FZ152_PRICE_COMPLETION_PER_1M)
```
