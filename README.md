# P2P Overlay — защищённая оверлейная сеть

Курсовой проект: узел децентрализованной оверлейной P2P-сети поверх TCP/IP с
Kademlia DHT, многопереходным туннелем, аутентифицированной и конфиденциальной
передачей прикладных данных и сбором экспериментальных метрик.

**Уровень:** упрощённый (`N = 13`, `K_BUCKET_SIZE = 3`, `ALPHA = 3`, `R = 3`,
не менее 2 ретрансляторов, TLS 1.3 с взаимной аутентификацией).
Обоснование проектного решения — в [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Оглавление

- [Требования](#требования)
- [Установка](#установка)
- [Быстрый старт](#быстрый-старт)
- [Стенд из N узлов одной командой](#стенд-из-n-узлов-одной-командой)
- [Команды CLI](#команды-cli)
- [Конфигурация](#конфигурация)
- [Тесты](#тесты)
- [Структура репозитория](#структура-репозитория)
- [Статус этапов](#статус-этапов)
- [Документация](#документация)

## Требования

- Python 3.11 или новее (проверено на 3.13)
- Windows, Linux или macOS
- Docker не требуется: стенд запускается как независимые процессы
- Для Windows нужен PowerShell, для Linux — обычный терминал

## Установка

Команды одинаковы для Windows и Linux; различаются только активация окружения и
имя интерпретатора. Активацию нужно повторять в каждом новом терминале.

### Windows (PowerShell)

```powershell
cd C:\путь\к\проекту

python -m venv .venv                 # один раз
.\.venv\Scripts\activate

pip install -e ".[dev]"              # один раз
overlay --help                       # проверка, что команда доступна
```

Если `python` не найден, используйте `py -3 -m venv .venv` или полный путь
(`C:\Python313\python.exe -m venv .venv`). Команда `source .venv/bin/activate`
работает только в Linux и macOS; в PowerShell активация — `.\\.venv\\Scripts\\activate`.

### Ubuntu / Linux

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git    # один раз

cd ~/p2p-overlay
python3 -m venv .venv
source .venv/bin/activate

pip install -e ".[dev]"              # один раз
overlay --help
```

Нужен Python 3.11 или новее — проверьте `python3 --version`. В Ubuntu 24.04 это
3.12; в Ubuntu 22.04 по умолчанию 3.10, тогда поставьте более новый:

```bash
sudo apt install -y software-properties-common
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt install -y python3.12 python3.12-venv
python3.12 -m venv .venv
```

### Если на машине нет доступа к PyPI

Зависимости можно привезти с собой. На машине с интернетом и **той же версией
Python и той же ОС**:

```bash
pip download -d wheels -e ".[dev]"
```

Скопировать папку `wheels` рядом с проектом и на целевой машине выполнить:

```bash
pip install --no-index --find-links=wheels -e ".[dev]"
```

### Что запустить после установки

```bash
# тесты: 227 штук, около 100 секунд
pytest -q

# стиль и типы
ruff check src tests tools
mypy src

# демонстрация всего функционала по шагам (12 шагов)
python tools/demo.py                 # прогон подряд, около 1,5 минуты
python tools/demo.py --pause         # с паузой после каждого шага

# стенд из 13 узлов, живёт 900 секунд
python tools/run_lab.py --nodes 13 --scheme star --duration 900 --dir results/demo13

# сценарий трёх отказов: хранитель, кандидат поиска, ретранслятор
python tools/scenario_failures.py --nodes 9 --out artifacts/scenario-failures

# контрольный перехват TLS-сессии с сохранением pcap
python tools/tls_probe.py --out artifacts/tls-dump

# эксперимент из раздела 15 ТЗ и отчёт по нему
python tools/run_experiment.py --nodes 13 --schemes star ring \
    --convergence-runs 5 --lookups 30 --holder-failures 5 \
    --relay-failures 5 --messages 30 --out artifacts/experiment
python tools/analyze_results.py --input artifacts/experiment
```

Управление работающим стендом — в отдельном терминале (NodeID берётся из
`overlay info`):

```bash
overlay info    --config results/demo13/configs/node0.toml --brief
overlay table   --config results/demo13/configs/node0.toml
overlay lookup  --config results/demo13/configs/node0.toml --node <NodeID>
overlay put     --config results/demo13/configs/node0.toml
overlay send    --config results/demo13/configs/node0.toml --to <NodeID> --message "привет"
overlay tunnels --config results/demo13/configs/node0.toml --selection
```

## Быстрый старт

Стенд создаёт собственный корневой сертификат (CA), поэтому первый шаг — один
раз инициализировать PKI:

```bash
overlay pki init --out configs/demo/pki
```

Терминал 1 — узел A (bootstrap-узел):

```bash
overlay run --config configs/demo/node-a.toml
```

Терминал 2 — узел B, который присоединяется к A:

```bash
overlay run --config configs/demo/node-b.toml
```

Каждый узел печатает свой `NodeID`, адрес, порт локального интерфейса
управления, параметры защиты и число контактов после bootstrap.

Терминал 3 — состояние, адресная запись и поиск:

```bash
overlay info --config configs/demo/node-a.toml --brief
overlay table --config configs/demo/node-b.toml
overlay get  --config configs/demo/node-b.toml --node <NodeID узла A>
overlay lookup --config configs/demo/node-b.toml --node <NodeID узла A>
```

Ожидаемый результат `lookup`: цель найдена, указаны число итераций, число RPC
и длительность поиска.

## Стенд из N узлов одной командой

Скрипт создаёт CA, генерирует конфигурации, запускает N независимых процессов,
ждёт готовности, проверяет доставку сообщения через туннель и сохраняет
результаты в отдельный каталог:

```bash
python tools/run_lab.py --nodes 4 --scheme star --send --duration 30 --dir results/lab4
```

Пример вывода:

```text
stand directory: .../results/lab4
configs: 4, scheme: star, k=3, relays=2
nodes ready: 4
contacts per node: [3, 3, 3, 3]
message: delivered latency=0.0567s hops=a1b2c3d4e5f6 -> ... -> <получатель>
```

Схемы bootstrap: `star`, `ring`, `tree`, `multi-seed`. Каталог прогона содержит
`pki/`, `configs/`, `state/`, `logs/`, `results/` и `manifest.json`.

Стенд занимает порты `7100+` и `9100+`, чтобы не пересекаться с демонстрационными
конфигурациями из `configs/demo` (`7000`/`9000`). Если порты уже заняты прежним
прогоном или запущенным узлом, скрипт сообщает об этом и не стартует.

Во время работы стенда доступны команды через локальный интерфейс управления:

```bash
overlay tunnels --config results/lab4/configs/node0.toml
overlay history --config results/lab4/configs/node0.toml
overlay send    --config results/lab4/configs/node0.toml --to <NodeID> --message "текст"
```

Отказ ретранслятора имитируется остановкой его процесса: следующая отправка
автоматически построит новый маршрут в обход отказавшего узла.

## Полная демонстрация одной командой

Скрипт `tools/demo.py` последовательно проходит по всем подсистемам и печатает,
что делается, что получено и что это значит:

```powershell
python tools/demo.py --pause     # с паузой после каждого шага: удобно для доклада
python tools/demo.py             # прогон подряд
```

Шаги: стенд и защищённый канал, идентичность и подмена ключа, k-bucket и
невырожденность, поиск в DHT, хранение с кворумом, отказ хранителя, туннель и
журнал выбора, доставка сообщения и повтор `message_id`, перехват межузлового
канала, отказ ретранслятора, отказ получателя, негативные проверки. Итог и
артефакты (дамп и отчёт) складываются в `artifacts/demo`.

## Эксперимент и сценарий отказов

Полный набор измерений из раздела 15 ТЗ запускается одной командой и
сохраняет сырые данные, а таблицы и графики строятся из них отдельным
скриптом:

```bash
# измерения: сходимость, поиски, отказы хранителя и ретранслятора, сообщения
python tools/run_experiment.py --nodes 13 --schemes star ring \
    --convergence-runs 5 --lookups 30 --holder-failures 5 \
    --relay-failures 5 --messages 30 --out artifacts/experiment

# таблицы, статистика и графики — только из сырых файлов
python tools/analyze_results.py --input artifacts/experiment

# воспроизводимый сценарий трёх отказов с проверкой результата
python tools/scenario_failures.py --nodes 7 --out artifacts/scenario-failures

# контрольный перехват TLS-сессии с сохранением pcap
python tools/tls_probe.py --out artifacts/tls-dump
```

Что получается в `artifacts/experiment`:

```text
manifest.json            версия кода, конфигурация, seed, временная база
raw/*.jsonl, raw/*.csv   сырые наблюдения (по одному событию на строку)
raw/buckets-*.json       экспорт содержимого всех bucket по узлам
analysis/summary.md      таблицы и описательные статистики
analysis/charts/*.svg    графики, построенные из raw/*.jsonl
```

На `N = 13` получено: сходимость — медиана 0.46 с; поиск — медиана 9.3 мс при
5 RPC и 2 итерациях, успех 100 % и всегда через промежуточный узел; прикладная
задержка по установленной сессии — медиана 1.4 мс; восстановление после отказа
ретранслятора — около 4 с (определяется тайм-аутом обнаружения); DHT
невырождена: не менее 92 % узлов имеют менее `N − 1` контактов (в 9 из 10 запусков —
100 %, максимум 12 контактов при `N − 1 = 12`). Подробности и угрозы
валидности — в [`docs/EXPERIMENT.md`](docs/EXPERIMENT.md).

## Команды CLI

| Команда | Назначение |
|---|---|
| `overlay run --config PATH` | запустить узел: транспорт, DHT, refresh, туннели, интерфейс управления |
| `overlay info --config PATH [--brief] [--json FILE]` | состояние узла и подсистем |
| `overlay table --config PATH [--full]` | содержимое каждого k-bucket |
| `overlay contacts --config PATH` | контакты таблицы маршрутизации |
| `overlay lookup --config PATH --node HEX [--json FILE]` | итеративный поиск с трассой |
| `overlay ping --config PATH --node HEX` | проверка доступности контакта |
| `overlay put --config PATH` | опубликовать собственную адресную запись |
| `overlay get --config PATH --node HEX` | найти адресную запись по `NodeID` |
| `overlay records --config PATH` | локальное хранилище записей DHT |
| `overlay send --config PATH --to HEX --message TEXT` | отправить сообщение через туннель |
| `overlay tunnels --config PATH [--selection]` | состояние туннелей, журнал выбора ретрансляторов, отказы |
| `overlay history --config PATH` | история отправки и приёма |
| `overlay pki init --out DIR` | создать CA стенда |
| `overlay pki issue --config PATH` | выпустить сертификат узла |

Команды, кроме `run` и `pki`, обращаются к уже запущенному узлу через локальный
интерфейс управления (`[control] port` в конфигурации или `--control host:port`)
и печатают результат в JSON. Второй процесс с тем же `NodeID` не поднимается,
поэтому таблица маршрутизации и метрики остаются согласованными.

## Конфигурация

Полный пример с комментариями — [`configs/node.example.toml`](configs/node.example.toml).
Основные группы:

| Секция | Параметры |
|---|---|
| `[node]` | `node_id_bits`, `state_dir`, `random_seed` |
| `[network]` | `listen_host`, `listen_port`, `advertise_host`, тайм-ауты, `max_frame_payload`, `bootstrap_peers` |
| `[dht]` | `k_bucket_size`, `alpha`, `replication_factor`, `store_success_acks`, `record_ttl_seconds`, `refresh_interval_seconds`, `republish_fraction`, лимиты записей и поиска |
| `[security]` | `mode`, `ca_cert`, `ca_key`, `tls_min_version`, `verify_peer_identity`, `replay_cache_size` |
| `[tunnel]` | `min_relays`, `max_relays`, `max_hops`, `ttl_seconds`, `pool_size`, тайм-ауты, `allow_direct_fallback` |
| `[app]` | `max_message_bytes`, `history_size` |
| `[metrics]` | `enabled`, `dir`, `run_id` |
| `[control]` | `host`, `port` (0 — выключено) |

Любой параметр раздела 14 ТЗ меняется в конфигурации без правки исходного
кода. Относительные пути `state_dir`, `metrics.dir`, `ca_cert` разрешаются
относительно каталога файла конфигурации.

## Тесты

```bash
pytest -q                 # весь набор
pytest tests/unit -q      # модульные
pytest tests/negative -q  # негативные
pytest tests/integration -q
```

Статический анализ:

```bash
ruff check src tests tools
mypy src
```

## Структура репозитория

```text
p2p-overlay/
  pyproject.toml
  README.md  ARCHITECTURE.md  PROTOCOL.md  USERGUIDE.md
  configs/
    node.example.toml
    demo/node-a.toml, node-b.toml
  src/overlay/
    __init__.py  __main__.py  cli.py  config.py
    errors.py  identity.py  addressing.py  peers.py  node.py  control.py
    transport/   frame.py  codec.py  tcp.py
    dht/         xor.py  contact.py  routing.py  rpc.py  lookup.py
                 service.py  record.py  storage.py
    security/    base.py  plain.py  pki.py  tls.py  trust.py  replay.py
    tunnel/      route.py  manager.py  e2e.py
    app/         messages.py
    metrics/     events.py
  tests/
    unit/  negative/  integration/  lab.py  proxy.py  conftest.py
  tools/
    compare_codecs.py      сравнение форматов сериализации
    run_lab.py             стенд из N узлов одной командой
    run_experiment.py      измерения по разделу 15 ТЗ
    analyze_results.py     статистика и графики из сырых данных
    demo.py                полное демонстрационное прохождение по шагам
    scenario_failures.py   воспроизводимый сценарий трёх отказов
    tls_probe.py           контрольный перехват с сохранением pcap
  docs/
    COMPLIANCE.md  EXPERIMENT.md  THREAT-MODEL.md
    DEFENSE.md     NOTE.md       SLIDES.md
  artifacts/
    experiment/        сырые данные и анализ
    scenario-failures/ проверенный сценарий отказов
    tls-dump/          контрольный pcap
```

## Статус этапов

| Этап | Содержание | Статус |
|---|---|---|
| 1 | Транспорт, кадрирование, TCP | выполнен |
| 2 | Идентичность, k-bucket, `PING`/`FIND_NODE`, итеративный lookup | выполнен |
| 3 | `STORE`/`FIND_VALUE`, подписи, TTL, репликация | выполнен |
| 4 | TLS 1.3 с взаимной аутентификацией, привязка ключа к `NodeID`, replay-защита | выполнен |
| 5 | Туннель, end-to-end защита, сообщения, восстановление | выполнен |
| 6 | Масштабирование, bootstrap-схемы, отказы | выполнен: `N = 13`, `star`/`ring`, невырожденность, проверенный сценарий отказов |
| 7 | Расширение | не реализовано: продвинутые требования не заявляются |
| 8 | Эксперимент, статистика, графики | выполнен: 10 запусков сходимости, 60 поисков, 10 инъекций отказов, 60 сообщений |
| 9 | Документация и трассируемость | выполнено: `docs/COMPLIANCE.md`, записка и доклад черновиками |
| 10 | Защита | сценарий готов: сценарий защиты (вне репозитория) |

## Документация

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — подсистемы, границы, проектные решения.
- [`PROTOCOL.md`](PROTOCOL.md) — кадр, типы сообщений, записи DHT, туннель.
- [`USERGUIDE.md`](USERGUIDE.md) — команды пользователя и типовые сценарии.
- [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) — матрица соответствия ТЗ и чек-листу.
- [`docs/EXPERIMENT.md`](docs/EXPERIMENT.md) — план, результаты и угрозы валидности.
- [`docs/THREAT-MODEL.md`](docs/THREAT-MODEL.md) — угрозы, контрмеры и ограничения.
- сценарий защиты (вне репозитория) — сценарий защиты по шагам.
- пояснительная записка (вне репозитория) — черновик пояснительной записки.
- доклад и слайды (вне репозитория) — план доклада и слайдов.
