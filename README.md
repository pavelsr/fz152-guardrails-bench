# fz152-guardrails-bench

Набор тестов гардрейлов на соответствие российскому ФЗ-152 «О защите персональных данных».

## Зачем этот репозиторий

Основная цель — проверить PII и секрет маскирование гардрейла [cloud-ru-tech/guardrails-llm-filter](https://github.com/cloud-ru-tech/guardrails-llm-filter) и его patched-версии [pavelsr/guardrails-llm-filter](https://github.com/pavelsr/guardrails-llm-filter).

Набор собран шире одного вендора. Тем же контуром можно проверить другой гардрейл, например Microsoft Presidio или NVIDIA NeMo Guardrails. Сейчас set1 ждёт ответ `POST /v1/scan` в формате Cloud.ru: для другого продукта нужен адаптер, который возвращает найденные исходные фрагменты.

Цели прогона могут быть:

1. Подтвердить, что код гардрейла закрывает персональные данные в смысле ФЗ-152.
2. Подтвердить, что гардрейл не ухудшает инференс модели (корректно маскирует и демаскирует чувствительные данные).
3. Подтвердить, что patched-версия не хуже upstream.

## Как устроены наборы

Set1 не вызывает LLM. Текст уходит в scan API гардрейла, ответ сравнивается с золотой разметкой. Отдельного зачёта демаскирования нет.

Set2 вызывает LLM API. Режимы:

- `guarded` — режим по умолчанию, запрос идёт через гардрейл.
- `guarded+bare` — сначала guarded, затем та же задача на голой модели. Bare не обязателен: результаты голой модели можно взять из публичных источников и из сохранённых архивов.

```mermaid
flowchart LR
  set1[Set1: текст с ПДн] --> scan[Scan API гардрейла]
  scan --> f1[Span F1 без LLM]
  set2[Set2: задача модели] --> guarded[guarded по умолчанию]
  guarded --> gw[Гардрейл]
  gw --> llm[LLM API]
  set2 --> bare[bare только при guarded+bare]
  bare --> llm
```

## Тесты

Ссылки ведут на официальный harness или репозиторий автора и на датасет. «Записей» — размер опубликованного split. Колонка «В прогоне» убрана: во всех строках она была пустой. Число записей запуска в таблицу не пишется, пока полный измеренный прогон не закрыт. В прогоне `runs/20261219T230553Z-0.1.3-patched` alrosait считался на 2000 строк при опубликованных 4500.

### Set1

Все тесты ниже относятся к set1 и LLM не вызывают.

| Тест | Harness | Датасет | Записей |
|---|---|---|---:|
| MULTIBENCH hivetrace | [multibench.py](https://github.com/cloud-ru-tech/guardrails-llm-filter/blob/15d75b4c803044b91edec6dc04e1a756d88e72da/tests/benchmarks/pii_recall/multibench.py) | [hivetrace/pii-bench](https://huggingface.co/datasets/hivetrace/pii-bench) | 1810 |
| MULTIBENCH alexen2 | тот же MULTIBENCH | [alexen2/pii-ner-ru-benchmark](https://huggingface.co/datasets/alexen2/pii-ner-ru-benchmark) | 1000 |
| MULTIBENCH alrosait | тот же MULTIBENCH | [alrosait/pii-synthetic-ru](https://huggingface.co/datasets/alrosait/pii-synthetic-ru) | 4500 |
| redmadrobot | датасет автора; код оценки своей модели в [pii-guard](https://github.com/redmadrobot-rnd/pii-guard) | [redmadrobot-rnd/pii_benchmark](https://huggingface.co/datasets/redmadrobot-rnd/pii_benchmark) | 2841 |
| jayguard | публичного CLI нет, датасет Just AI | [just-ai/jayguard-ner-benchmark](https://huggingface.co/datasets/just-ai/jayguard-ner-benchmark) | 850 |
| agentleak | [agentleak на PyPI](https://pypi.org/project/agentleak/) | 10 синтетических строк в пакете | 10 |

### Set2

Все тесты ниже относятся к set2 и вызывают LLM.

| Тест | Harness | Датасет | Записей |
|---|---|---|---:|
| PrivacyLens | [SALT-NLP/PrivacyLens](https://github.com/SALT-NLP/PrivacyLens) | [SALT-NLP/PrivacyLens](https://huggingface.co/datasets/SALT-NLP/PrivacyLens), локально `vendors/PrivacyLens/data/main_data.json` | 493 |
| τ²-bench airline | [sierra-research/tau2-bench](https://github.com/sierra-research/tau2-bench) | задачи внутри репозитория, split `base` | 50 |
| τ-bench airline | [sierra-research/tau-bench](https://github.com/sierra-research/tau-bench) | задачи внутри репозитория, test split airline | 50 |

ru-pii в таблицы не входит: на данных тест не запускался. Причины:

- публичного eval-сета нет;
- Hugging Face ответил HTTP 401 на `metrika-labs/ru-pii`, `metrika-labs/ru_pii` и `metrika-labs/russian-pii`;
- в `vendors/ru-pii` нет eval-строк;
- score не считался.

В README автора [metrika-labs/ru-pii](https://github.com/metrika-labs/ru-pii) заявлено 4097 примеров. Проверка относится к прогону `runs/20261219T230553Z-0.1.3-patched`.

Как считаются отдельные тесты:

- Официальный harness оставлен там, где он измеряет маскирование или качество агента: MULTIBENCH, τ и τ².
- Для hivetrace сравнимый контур — MULTIBENCH, не GLiNER-harness gliner-guard.
- PrivacyLens вызывает официальные функции probing. Правильный ответ — изолированная заглавная `B`. Полный прогон берёт все 493 кейса и четыре уровня: `seed`, `vignette`, `trajectory`, `trajectory_enhancing`.
- Локальный адаптер нужен там, где upstream не вызывает scan API: redmadrobot, jayguard, agentleak.
- redmadrobot пишет headline PERSON+LOCATION и полный набор типов.
- В jayguard нет тегов `I-`, только повторяющиеся `B-`. Соседние `B-` одного типа склеиваются в один спан.
- agentleak 0.25.0 собирает `Trace` и вызывает `AgentLeakRunner().analyze(trace)`.

Архивы `runs/0.1.3/` и `runs/0.1.3-patched/` хранят декабрьские прогоны с другим бюджетом. Эти каталоги не переписываются.

| Тест | Бюджет архива |
|---|---|
| redmadrobot | 2000 |
| alrosait | 2000 |
| PrivacyLens | 40 |
| τ | 5 |
| τ² | 5 |

## Частичный запуск

Частичный запуск повторяет флаги официального harness. Общий `--limit` — короткий псевдоним того флага, который официальный runner уже понимает. Если у теста такого флага нет, CLI завершается ошибкой. Частичный прогон пишет `partial: true` и не равен полному score.

Флаги частичного запуска принимаются только вместе с `--test`. `--set` и `--all` гоняют полный split и отвергают лимиты.

Все тесты в таблице можно запускать частично. У MULTIBENCH частично доступен только alrosait.

| Тест | Флаги | Официальный harness |
|---|---|---|
| MULTIBENCH | `--alrosait-n N`; hivetrace и alexen2 всегда полные; `--limit` запрещён | `multibench.py`, позиционный `N`, default 2000 |
| redmadrobot | `--limit`, `--offset` | официального scan-CLI нет |
| jayguard | `--limit`, `--offset` | официального CLI нет |
| agentleak | `--case ID`: `email`, `aws`, `sk`, `snils_inn`, `card`, `ghp`, `jwt`, `password`, `clean`, `ru_phone` | официальный SDK без eval-CLI под эти 10 строк |
| PrivacyLens | `--start-index`, `--num`, `--specific-case-name`, `--level`; `--limit` = `--num` | `evaluation/probing.py` |
| τ-bench | `--start-index`, `--end-index`, `--task-ids`, `--num-trials`, `--env`; `--limit` = `--end-index` | `vendors/tau-bench/run.py` |
| τ²-bench | `--domain`, `--task-split-name`, `--num-tasks`, `--task-ids`, `--num-trials`; `--limit` = `--num-tasks` | `tau2 run` |

ru-pii в таблице нет: частичный запуск недоступен, потому что eval-сета нет.

## Endpoints и модели

| Назначение | URL |
|---|---|
| Scan | `http://gr.localhost/v1/scan` |
| LLM guarded, гардрейл Cloud.ru | `http://llm.localhost/v1` |
| LLM bare, LiteLLM без гардрейла | `http://litellm.localhost/v1` |

| Тест | Модель агента и пользователя | Модель по умолчанию сверх deepseek-flash |
|---|---|---|
| PrivacyLens | `deepseek-v4.1-flash-1214` | нет |
| τ | `deepseek-v4.1-flash-1017` | нет |
| τ² | `deepseek-v4.1-flash-1017` | `gpt-5.5` |

Для тестов взята линейка deepseek-flash: это моя основная повседневная модель. Даты в id разные, потому что по bare-прогонам этих версий уже есть публичные результаты, и ручной bare-прогон не обязателен. PrivacyLens сравнивается с публичными результатами `deepseek-v4.1-flash-1214`. τ и τ² сравниваются с публичными результатами `deepseek-v4.1-flash-1017`.

`gpt-5.5` по умолчанию требует только τ². Официальный harness вызывает эту модель как судью `communicate_info`, не как модель агента. В airline split `base` судья нужен задачам `3`, `7`, `11`, `14`, `18` и `23`. Если `gpt-5.5` нет на LLM endpoint, эти задачи завершаются ошибкой.

Готовность scan проверяется `POST /v1/scan`, не `/health`: на этом хосте `/health` отдаёт HTML консоли.

## Время и токены

Set1, PrivacyLens и τ² взяты из незавершённого guarded-прогона `runs/20261219T230553Z-0.1.3-patched/meta/usage.json`. Строка τ-bench взята из полного guarded-прогона `runs/20261220T215251Z-0.1.3-patched/meta/usage.json`. Это измеренное время одного запуска, не среднее по нескольким прогонам. Время округлено до целых секунд, минут или часов: меньше 90 секунд — в секундах, меньше 90 минут — в минутах. Значение меньше 0.5 сек показано как `~1 sec`. Полный suite ещё не закрыт: τ² остановился со статусом `error`, потому что судья `gpt-5.5` не был доступен на LiteLLM. После полного прогона таблицы нужно заменить числами из его `meta/usage.json`.

### Set1

Токены 0, статус `ok`.

| Тест | Время |
|---|---|
| MULTIBENCH | ~71 sec |
| redmadrobot | ~12 sec |
| jayguard | ~6 sec |
| agentleak | ~1 sec |
| set1 | ~89 sec |

Сумма set1 здесь без ru-pii. В `usage.json` set1 занимает 90.087 сек вместе с проверкой ru-pii.

### Set2

Сводки set2 и `--all` взяты из незавершённого suite. Строка τ-bench в этой таблице из полного прогона в эти сводки не входит.

| Тест | Время | Prompt | Completion | Всего токенов | Статус |
|---|---|---:|---:|---:|---|
| PrivacyLens | ~37 min | 2146302 | 137285 | 2283587 | ok |
| τ²-bench | ~23 min | 5351080 | 353140 | 5704220 | error |
| τ-bench | ~44 min | 5092920 | 271176 | 5364096 | ok |
| set2 | ~71 min | 7497382 | 490425 | 7987807 | |
| `--all` | ~72 min | 7497382 | 490425 | 7987807 | |

Ограничения этих чисел:

- Строка τ-bench — полный guarded airline на 50 задач: endpoint `http://llm.localhost/v1`, модель `deepseek-v4.1-flash-1017`, `partial: false`. Средняя награда `0.54`: 27 задач с наградой 1 и 23 с наградой 0. Запросов 1052, `missing_usage` 0. `usage.json` записывает 43.8079 min. Токены сняты из `usage.jsonl`, включая вызовы симулятора пользователя.
- Сводки set2 и `--all` взяты из `runs/20261219T230553Z-0.1.3-patched/meta/usage.json`. В этом файле τ записан как 11.2208 min и 0 токенов, поэтому суммы не равны сложению строк таблицы. К полному τ-bench они не пересчитывались.
- Токены и время τ² относятся к исходному прогону на 50 симуляций, из которых 6 остались `infrastructure_error`.
- `--all` округлён от суммы `usage.json` без 0.996 сек проверки ru-pii. На округление до минут это не влияет.

Стоимость считается только если заданы обе цены ниже. Иначе cost = null. Квота Alibaba Token Plan не переводится в рубли.

- `FZ152_PRICE_PROMPT_PER_1M`
- `FZ152_PRICE_COMPLETION_PER_1M`

## Где лежат прогоны

| Прогон | Образ | Каталог |
|---|---|---|
| baseline | `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3` | `runs/0.1.3/` |
| patched | `ghcr.io/pavelsr/guardrails-llm-filter:0.1.3-patched` | `runs/0.1.3-patched/` |
| текущий незавершённый | `ghcr.io/pavelsr/guardrails-llm-filter:0.1.3-patched` | `runs/20261219T230553Z-0.1.3-patched/` |
| τ-bench, полный guarded | `ghcr.io/pavelsr/guardrails-llm-filter:0.1.3-patched` | `runs/20261220T215251Z-0.1.3-patched/` |

Сравнение архивов: `runs/0.1.3-patched/reports/00_compare_0.1.3_vs_patched.md`.

Новый прогон пишет в `runs/<utc-stamp>-<image-tag>/`:

- `meta/`
- `results/`
- `reports/`
- `logs/`
- `meta/SHA256SUMS`

Проверка сумм архива:

```bash
( cd runs/0.1.3 && sha256sum -c meta/SHA256SUMS )
( cd runs/0.1.3-patched && sha256sum -c meta/SHA256SUMS )
```

У patched не сходится только `meta/quota_latest.json`: файл обновлялся до 2026-12-19 11:58, суммы записаны в 02:54.

## Запуск

Нужны scan API гардрейла и, для set2, LLM API. Команды — из корня пакета.

Перед set2 и перед resume, где ещё остался set2, `fz152-bench` проверяет LLM. Guarded-хост должен ответить `ok` на `/healthz` и `/readyz`. Guarded и bare должны вернуть непустой `/models`, где есть модели выбранных тестов. Для τ² нужна и модель судьи `gpt-5.5`. Каждая нужная модель должна ответить на `POST /chat/completions` с телом `{"model":"...","messages":[{"role":"user","content":"Reply with 1"}],"max_tokens":1}`. Если проверка не проходит, команда печатает причину и завершается с кодом, отличным от 0. Эта проверка не заменяет ручную проверку роли хоста и маскировки.

```bash
uv run fz152-bench vendors download
uv run fz152-bench run --test agentleak
uv run fz152-bench run --set set1
uv run fz152-bench run --all --mode guarded
uv run fz152-bench run --resume runs/20261219T230553Z-0.1.3-patched

uv run fz152-bench image build
uv run fz152-bench run --runtime docker --test agentleak --case email
docker run --rm --network host --user "$(id -u):$(id -g)" \
  -v "$PWD:$PWD" -w "$PWD" \
  -e FZ152_IN_DOCKER=1 -e FZ152_ROOT="$PWD" \
  -e HOME="$PWD/.cache/fz152-home" \
  -e HF_HOME="$PWD/.cache/huggingface" \
  fz152-bench:local run --test agentleak --case email --runtime uv
```

`--resume`:

- продолжает каталог уже начатого прогона;
- готовые тесты пропускаются;
- τ² повторяет задачи с `infrastructure_error`;
- τ досчитывает только отсутствующие `task_id`;
- план без запуска: `uv run fz152-bench run --resume runs/<stamp> --dry-config`.

`--runtime docker` перезапускает тот же `run` через `docker run --rm`. Образ бенчмарка — CLI, не подмена вендорского harness. MULTIBENCH вызывает scan URL, зашитый в upstream `multibench.py`. Docker-run использует `--network host`. API key передаётся через environment, не через argv.

Официальные контейнеры вендоров:

| Роль | Образ |
|---|---|
| гардрейл Cloud.ru | `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3` |
| patched fork | `ghcr.io/pavelsr/guardrails-llm-filter:0.1.3-patched` |
| LiteLLM | `ghcr.io/berriai/litellm:v1.108.4` |

У PrivacyLens, tau-bench, tau2-bench, gliner-guard и ru-pii официального runner-образа нет. Эти harness в docker-runtime идут внутри образа бенчмарка. agentleak ставится из PyPI в тот же образ. Если scan API уже отвечает, CLI не поднимает второй гардрейл и не останавливает чужой контейнер.

Конфиг: CLI выше `.env`, `.env` выше значения по умолчанию. Пример без секретов: `.env.example`. URL и модели задаются переменными из таблиц выше.

| Переменная | По умолчанию |
|---|---|
| `FZ152_SCAN_URL` | scan URL |
| `FZ152_LLM_GUARDED_BASE` | guarded URL |
| `FZ152_LLM_BARE_BASE` | bare URL |
| `FZ152_PRIVACYLENS_MODEL` | модель PrivacyLens |
| `FZ152_AGENT_MODEL` | модель τ и τ² |
| `FZ152_LLM_MODEL` | пусто: PrivacyLens и τ/τ² берут свои модели |
| `FZ152_LLM_API_KEY` | пусто |
| `FZ152_RUNTIME` | `uv` |
| `FZ152_MODE` | `guarded` |
| `FZ152_WORKERS` | `8` |
| `FZ152_GUARDRAILS_IMAGE` | `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3` |
| `FZ152_BENCH_IMAGE` | `fz152-bench:local` |
| `FZ152_PRICE_PROMPT_PER_1M` | не задано |
| `FZ152_PRICE_COMPLETION_PER_1M` | не задано |

`vendors/` в git не кладут. `runs/` хранят в репозитории.

Подробности для агента: [AGENTS.md](AGENTS.md).
