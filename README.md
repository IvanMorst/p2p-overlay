# P2P Overlay — защищённая оверлейная сеть

Курсовой проект: узел децентрализованной оверлейной P2P-сети поверх TCP/IP с
Kademlia DHT, многопереходным туннелем, аутентифицированной и конфиденциальной
передачей прикладных данных и сбором экспериментальных метрик.

**Уровень:** упрощённый (`N = 13`, `K_BUCKET_SIZE = 3`, `ALPHA = 3`, `R = 3`,
не менее 2 ретрансляторов, TLS 1.3 с взаимной аутентификацией).
Обоснование проектного решения — в [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Оглавление

- [Порядок запуска на новой машине](#порядок-запуска-на-новой-машине)
- [Требования](#требования)
- [1. Клонирование и версия](#1-клонирование-и-версия)
- [2. Установка](#2-установка)
- [3. Проверка установки](#3-проверка-установки)
- [4. Полная демонстрация всего функционала](#4-полная-демонстрация-всего-функционала)
- [5. Стенд из N узлов и работа с ним](#5-стенд-из-n-узлов-и-работа-с-ним)
- [6. Демонстрация на двух узлах](#6-демонстрация-на-двух-узлах)
- [7. Сценарий отказов и контрольный перехват](#7-сценарий-отказов-и-контрольный-перехват)
- [8. Эксперимент и графики](#8-эксперимент-и-графики)
- [Команды CLI](#команды-cli)
- [Конфигурация](#конфигурация)
- [Тесты](#тесты)
- [Структура репозитория](#структура-репозитория)
- [Статус этапов](#статус-этапов)
- [Документация](#документация)

## Порядок запуска на новой машине

Кратко, по шагам; подробности — в разделах ниже.

| Шаг | Команда | Время |
|---|---|---|
| 1 | `git clone https://github.com/IvanMorst/p2p-overlay.git && cd p2p-overlay && git checkout v1.0` | 10 с |
| 2 | создать окружение и поставить зависимости (раздел 2) | 1–2 мин |
| 3 | `pytest -q` — 227 тестов | ~100 с |
| 4 | `python tools/demo.py --pause` — весь функционал по шагам | ~2 мин |
| 5 | `python tools/run_lab.py --nodes 13 --scheme star --duration 900 --dir results/demo13` | 30 с |
| 6 | `python tools/scenario_failures.py --nodes 9 --out artifacts/scenario-failures` | ~40 с |

## Требования

- Python 3.11 или новее (проверено на 3.13)
- Windows, Linux или macOS; на Windows команды выполняются в PowerShell
- Git — для клонирования репозитория
- Docker не требуется: стенд запускается как независимые процессы
- Свободные порты `7100+` (данные) и `9100+` (управление) при работе стенда

## 1. Клонирование и версия

```bash
git clone https://github.com/IvanMorst/p2p-overlay.git
cd p2p-overlay
git checkout v1.0                 # версия, которая демонстрируется
git log -1 --oneline              # хэш коммита этой версии
```

Тег `v1.0` — фиксированная версия проекта. Хэш, напечатанный последней командой,
совпадает с тем, что указан в паспорте реализации.

## 2. Установка

Активацию окружения нужно повторять в каждом новом терминале. Если активация
мешает, вызывайте интерпретатор по пути: `.venv\Scripts\python.exe` (Windows) или
`.venv/bin/python` (Linux) — результат тот же.

### Windows (PowerShell)

```powershell
cd C:\work\p2p-overlay

python -m venv .venv                 # один раз
.\.venv\Scripts\activate

pip install -e ".[dev]"              # один раз
```

Если `python` не найден — используйте `py -3 -m venv .venv` или полный путь
(`C:\Python313\python.exe -m venv .venv`).
Если PowerShell запрещает активацию:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

### Ubuntu / Linux

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git    # один раз

cd ~/p2p-overlay
python3 -m venv .venv
source .venv/bin/activate

pip install -e ".[dev]"              # один раз
```

Нужен Python 3.11 или новее — проверьте `python3 --version`. В Ubuntu 24.04 это
3.12; в Ubuntu 22.04 по умолчанию 3.10, тогда поставьте более новый:

```bash
sudo apt install -y software-properties-common
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt install -y python3.12 python3.12-venv
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Если на машине нет доступа к PyPI

На машине с интернетом и **той же версией Python и той же ОС**:

```bash
pip download -d wheels -e ".[dev]"
```

Затем скопировать папку `wheels` рядом с проектом и на целевой машине выполнить:

```bash
pip install --no-index --find-links=wheels -e ".[dev]"
```

## 3. Проверка установки

```bash
overlay --help                # команда доступна
pytest -q                     # 227 passed
ruff check src tests tools    # стиль: All checks passed
mypy src                      # типы: Success, no issues found
```

Проверка отдельных групп тестов:

```bash
pytest tests/unit -q          # модульные
pytest tests/negative -q      # негативные: подмена ключа, replay, подделка записи
pytest tests/integration -q   # интеграционные: DHT, TLS, туннель, отказы
```

## 4. Полная демонстрация всего функционала

Скрипт поднимает стенд и последовательно проходит по всем подсистемам, печатая
для каждого шага три строки: что делаем, что получили, что это значит.

```bash
python tools/demo.py            # прогон подряд, около 1,5 минуты
python tools/demo.py --pause    # с паузой после каждого шага
```

Двенадцать шагов: стенд и защищённый канал → идентичность и подмена ключа →
k-bucket и невырожденность → поиск в DHT → хранение с кворумом → отказ
хранителя → построение туннеля и журнал выбора ретрансляторов → доставка
сообщения и повтор `message_id` → перехват межузлового канала → отказ
ретранслятора → отказ получателя → негативные проверки.

Результат: `artifacts/demo/demo-report.json` (итог по шагам) и
`artifacts/demo/capture.pcap` (дамп перехвата). Код возврата 0 означает, что все
шаги пройдены.

## 5. Стенд из N узлов и работа с ним

Скрипт создаёт CA, генерирует конфигурации, запускает N независимых процессов,
ждёт сходимости, проверяет доставку сообщения и складывает всё в отдельный
каталог:

```bash
python tools/run_lab.py --nodes 13 --scheme star --duration 900 --dir results/demo13
```

Пример вывода:

```text
stand directory: .../results/demo13
configs: 13, scheme: star, k=3, relays=2
nodes ready: 13
contacts per node: [5, 7, 11, 11, 10, 5, 8, 5, 7, 6, 5, 7, 9]
records republished after convergence
keeping the stand alive for 900.0 s (Ctrl+C to stop)
```

Число контактов у узлов разное и меньше двенадцати (`N − 1`) — это и есть
невырожденность: ни один узел не знает всех остальных.

Полезные ключи: `--scheme star|ring|tree|multi-seed`, `--relays N`, `--k N`,
`--alpha N`, `--replication R`, `--ttl SEC`, `--refresh SEC`, `--base-port`,
`--control-base`, `--send` (отправить контрольное сообщение), `--duration SEC`.

Стенд занимает порты `7100+` и `9100+`, чтобы не пересекаться с конфигурациями
`configs/demo` (`7000`/`9000`). Если порты заняты прежним прогоном, скрипт
сообщит об этом и не стартует — помогает `--base-port 7400 --control-base 9400`.

Управление работающим стендом (в отдельном терминале). **Ключ `--config`
указывается после команды:**

```bash
overlay info    --config results/demo13/configs/node0.toml --brief
overlay table   --config results/demo13/configs/node0.toml
overlay contacts --config results/demo13/configs/node0.toml
overlay lookup  --config results/demo13/configs/node0.toml --node <NodeID>
overlay put     --config results/demo13/configs/node0.toml
overlay get     --config results/demo13/configs/node0.toml --node <NodeID>
overlay records --config results/demo13/configs/node0.toml
overlay send    --config results/demo13/configs/node0.toml --to <NodeID> --message "привет"
overlay tunnels --config results/demo13/configs/node0.toml --selection
overlay history --config results/demo13/configs/node0.toml --limit 5
```

`NodeID` печатает команда `overlay info --config PATH --brief` (строка `node_id`).

Повтор сообщения с тем же `message_id` — проверка дедупликации:

```bash
overlay send --config results/demo13/configs/node0.toml --to <NodeID> --message "кадр" --message-id 000000000000000000000000000000ab
overlay send --config results/demo13/configs/node0.toml --to <NodeID> --message "кадр" --message-id 000000000000000000000000000000ab
# вторая отправка вернёт status=duplicate
```

Остановка отдельного узла (остальной стенд продолжает работать):

```powershell
# Windows
Stop-Process -Id (Get-Content results/demo13/pids/pids.json | ConvertFrom-Json).node3
```

```bash
# Linux
kill $(python -c "import json;print(json.load(open('results/demo13/pids/pids.json'))['node3'])")
```

Следующая отправка обнаружит отказ, перестроит маршрут и доставит сообщение;
новый маршрут и причина отказа видны в `overlay tunnels --selection`.

## 6. Демонстрация на двух узлах

Минимальный запуск без скриптов, если нужно показать работу «руками».

Разово создать CA стенда:

```bash
overlay pki init --out configs/demo/pki
```

Терминал 1 — узел A (bootstrap-узел):

```bash
overlay run --config configs/demo/node-a.toml
```

Терминал 2 — узел B, который к нему присоединяется:

```bash
overlay run --config configs/demo/node-b.toml
```

Терминал 3 — состояние, записи, поиск и сообщение:

```bash
overlay info   --config configs/demo/node-a.toml --brief
overlay table  --config configs/demo/node-b.toml
overlay get    --config configs/demo/node-b.toml --node <NodeID узла A>
overlay lookup --config configs/demo/node-b.toml --node <NodeID узла A>
overlay send   --config configs/demo/node-b.toml --to <NodeID узла A> --message "привет"
```

Каждый узел печатает свой `NodeID`, адрес, порт локального интерфейса
управления, параметры защиты и число контактов после bootstrap.

## 7. Сценарий отказов и контрольный перехват

Воспроизводимый сценарий трёх отказов: останавливает хранителя записи, кандидата
поиска и активный ретранслятор, **проверяя результат каждой инъекции**:

```bash
python tools/scenario_failures.py --nodes 9 --out artifacts/scenario-failures
```

```bash
echo $?              # Linux: 0 = все проверки пройдены
```
```powershell
echo $LASTEXITCODE   # Windows: 0 = все проверки пройдены
```

Результаты: `report.json` (итог проверок) и `events.jsonl` (сырые наблюдения).
Минимальный стенд — 8 узлов: каждая инъекция уменьшает число живых.

Контрольный перехват TLS-сессии с сохранением дампа:

```bash
python tools/tls_probe.py --out artifacts/tls-dump
```

`artifacts/tls-dump/capture.pcap` открывается в Wireshark: видны только записи
`handshake` и `application_data`, открытого текста нет.

## 8. Эксперимент и графики

Полный набор измерений из раздела 15 ТЗ, затем обработка **только по сырым
файлам**:

```bash
python tools/run_experiment.py --nodes 13 --schemes star ring \
    --convergence-runs 5 --lookups 30 --holder-failures 5 \
    --relay-failures 5 --messages 30 --out artifacts/experiment

python tools/analyze_results.py --input artifacts/experiment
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
| `overlay send --config PATH --to HEX --message TEXT [--message-id HEX32]` | отправить сообщение через туннель |
| `overlay tunnels --config PATH [--selection]` | состояние туннелей, журнал выбора ретрансляторов, отказы |
| `overlay history --config PATH [--limit N]` | история отправки и приёма |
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
| `[tunnel]` | `min_relays`, `max_relays`, `max_hops`, `ttl_seconds`, `idle_timeout_seconds`, `pool_size`, тайм-ауты, `allow_direct_fallback` |
| `[app]` | `max_message_bytes`, `history_size` |
| `[metrics]` | `enabled`, `dir`, `run_id` |
| `[control]` | `host`, `port` (0 — выключено) |

Любой параметр раздела 14 ТЗ меняется в конфигурации без правки исходного
кода. Относительные пути `state_dir`, `metrics.dir`, `ca_cert` разрешаются
относительно каталога файла конфигурации.

## Тесты

```bash
pytest -q                     # весь набор: 227 тестов
pytest tests/unit -q          # модульные
pytest tests/negative -q      # негативные
pytest tests/integration -q   # интеграционные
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
    metrics/     events.py  capture.py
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
| 9 | Документация и трассируемость | выполнено: [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) |
| 10 | Демонстрация и разбор результатов | выполнено: `tools/demo.py`, [`docs/EXPERIMENT.md`](docs/EXPERIMENT.md) |

## Документация

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — подсистемы, границы, проектные решения.
- [`PROTOCOL.md`](PROTOCOL.md) — кадр, типы сообщений, записи DHT, туннель.
- [`USERGUIDE.md`](USERGUIDE.md) — команды пользователя и типовые сценарии.
- [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) — матрица соответствия ТЗ и чек-листу.
- [`docs/EXPERIMENT.md`](docs/EXPERIMENT.md) — план, результаты и угрозы валидности.
- [`docs/THREAT-MODEL.md`](docs/THREAT-MODEL.md) — угрозы, контрмеры и ограничения.
