# Сценарий защиты

Пошаговый план живой демонстрации на 7–10 минут с командами и ожидаемым
результатом. Соответствует вехам E10-1…E10-7 чек-листа и разделу 23 ТЗ.

## Подготовка (за 10 минут до защиты)

```powershell
cd "C:\Users\Ivan Morst\Desktop\DeekKR\python"
.\.venv\Scripts\activate           # окружение уже создано; см. README
pip install -e ".[dev]"            # только если зависимости ещё не стоят
overlay pki init --out configs/demo/pki
pytest -q                          # 227 тестов, все зелёные
ruff check src tests tools
mypy src
```

Зафиксировать коммит, который демонстрируется:

```bash
git rev-parse HEAD              # этот же хэш должен быть в записке и manifest
```

## Шаг 1. Транспорт и идентичность (1 мин)

```bash
overlay run --config configs/demo/node-a.toml    # терминал 1
overlay run --config configs/demo/node-b.toml    # терминал 2
overlay info --config configs/demo/node-b.toml --brief
```

Показать: `security: tls13, mutual: true, verify_mode: CERT_REQUIRED`,
`verified_peers: 1`. Обратить внимание, что `NodeID` не меняется между
запусками (сохраняется в каталоге состояния).

## Шаг 2. DHT: невырожденный поиск (2 мин)

```bash
overlay table --config configs/demo/node-b.toml --full
overlay lookup --config configs/demo/node-b.toml --node <NodeID узла A> --json /tmp/lookup.json
```

Показать: содержимое **отдельных** bucket, а не только суммарное число
контактов; в трассе — `iterations`, `rpc_count`, `timeouts`, список
опровергнутых узлов.

Масштабный прогон (если нужно показать невырожденность на `N = 13`):

```bash
python tools/run_lab.py --nodes 13 --scheme star --send --duration 20
cat artifacts/experiment/analysis/summary.md      # заранее подготовленные данные
```

## Шаг 3. Хранение записи и отказ хранителя (2 мин)

```bash
overlay put   --config results/lab13/configs/node0.toml
overlay records --config results/lab13/configs/node2.toml
overlay get   --config results/lab13/configs/node5.toml --node <NodeID>
```

Показать число подтверждений **хранителей** (кворум 2 из 3) и то, что
локальная копия в кворум не входит. Остановить один процесс-хранитель и
повторить `get`: запись по-прежнему находится, версия и подпись валидны.

## Шаг 4. Защищённый канал и pcap (1.5 мин)

```bash
python tools/tls_probe.py --out artifacts/tls-dump
```

Показать `artifacts/tls-dump/capture.pcap` в Wireshark: только TLS-записи
(`handshake`, `application_data`), открытого текста нет. В
`artifacts/tls-dump/report.json` — результат автопроверки.

Затем — негативные проверки одной командой:

```bash
pytest tests/negative tests/integration/test_tls_binding.py -q
```

Назвать сценарии: подмена ключа и `NodeID`, изменение ciphertext и поля
handshake, повтор кадра в сессии и из прошлой сессии, повтор `message_id`
в новом туннеле.

## Шаг 5. Туннель через три ретранслятора (1.5 мин, E5-7)

```bash
python tools/run_lab.py --nodes 6 --scheme star --relays 3 --send --duration 20 --dir results/e5-7
overlay tunnels --config results/e5-7/configs/node0.toml --selection
```

Показать: маршрут из 5 переходов (инициатор → 3 ретранслятора → получатель),
бюджет переходов, остаток TTL и короткий **журнал выбора** ретрансляторов
(почему кандидат выбран или отклонён).

## Шаг 6. Отказ и восстановление (1.5 мин, E10-4)

Не останавливая стенд, найти активный туннель, затем остановить один из
ретрансляторов (`Ctrl+C` в его терминале или закрыть процесс) и повторить
отправку:

```bash
overlay send --config results/e5-7/configs/node0.toml --to <NodeID> --message "после отказа"
overlay tunnels --config results/e5-7/configs/node0.toml
```

Показать: новая цепочка не содержит отказавший узел, исправные узлы
сохранены, в журнале — состояние каждого перехода отдельно (`#1 жив`,
`#2 недоступен`, получатель жив), счётчик `rebuilds` увеличился.

## Шаг 7. Воспроизводимый сценарий отказов (1 мин)

```bash
python tools/scenario_failures.py --nodes 7 --out artifacts/scenario-failures
```

Скрипт сам проверяет результат каждой инъекции и печатает вердикт; код
возврата 0 означает, что все три проверки пройдены. Показать
`artifacts/scenario-failures/report.json` и `events.jsonl`.

## Шаг 8. Данные и графики (1 мин, E10-5)

```bash
python tools/analyze_results.py --input artifacts/experiment
```

Открыть `analysis/summary.md` и один график из `analysis/charts/`. Выбрать
произвольное число из доклада и проследить его до строки в `raw/*.jsonl` —
это требование E10-5.

## Готовые ответы на вопросы (E10-6)

| Вопрос | Ответ |
|---|---|
| Чем underlay отличается от DHT-overlay? | Underlay — IP-достижимость процессов; DHT-overlay — контакты в k-bucket после discovery. В стенде underlay полносвязный, поэтому «звезда» и «кольцо» — схемы bootstrap, а не топологии |
| Когда останавливается lookup? | Когда все `k` ближайших **доступных** кандидатов опрошены либо неопрошенных не осталось. Недоступные исключаются из рабочего набора и не считаются обойдёнными |
| Почему кворум считается без локальной копии? | Локальная копия не подтверждает удалённую реплику; иначе успех достигался бы одной репликой, что противоречит разделу 10.3 ТЗ |
| Что видит ретранслятор? | `tunnel_id`, номер кадра, объём и время, соседние узлы маршрута. Прикладной текст закрыт отдельной e2e-сессией |
| Почему TTL и `max_hops` — разное? | TTL ограничивает туннель по времени, `max_hops` — бюджет переходов при сборке; это независимые ограничения с разными отказами |
| Как обнаружен отказ хранителя? | Читатель не различает отказ и задержку: он продолжает поиск по оставшимся кандидатам, недоступные исключаются после двух неудачных обращений |
| Почему восстановление занимает около 4 с? | Сначала фиксируется отсутствие подтверждения (тайм-аут 2 с), затем диагностируется маршрут и строится новый. Это настройка, а не свойство алгоритма |
| Границы применимости? | Нет анонимности против глобального наблюдателя, нет защиты от неограниченной Sybil-атаки, не скрываются размеры и тайминги — см. `docs/THREAT-MODEL.md` |

## Что может пойти не так

| Симптом | Действие |
|---|---|
| `ports are busy` | закрыть прежние процессы стенда или задать `--base-port`/`--control-base` |
| `CA certificate is missing` | `overlay pki init --out configs/demo/pki` |
| `not enough relays` | в сети меньше `min_relays + 2` живых узлов: перезапустить стенд |
| `control interface is disabled` | в конфигурации `[control] port = 0`: задать порт или передать `--control host:port` |
| Стенд не сошёлся за минуту | увеличить `--ready-timeout`, проверить журналы в `results/*/logs/node*.err` |

## Резервный вариант без запуска стенда

Если живой запуск невозможен, демонстрируются сохранённые артефакты:
`artifacts/experiment/` (сырые данные и графики), `artifacts/tls-dump/`
(контрольный перехват), `artifacts/scenario-failures/` (проверенный сценарий
отказов). Каждый артефакт воспроизводится командой из
`docs/EXPERIMENT.md#воспроизведение`.
