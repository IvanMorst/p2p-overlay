# Соответствие техническому заданию

Матрица прослеживаемости: требование ТЗ → реализация → тест → артефакт результата.
Уровень выполнения — **упрощённый** (`N = 13`, `K_BUCKET_SIZE = 3`,
`ALPHA = 3`, `R = 3`, не менее 2 ретрансляторов, TLS 1.3 с взаимной
аутентификацией). Проектное решение зафиксировано в
[`../ARCHITECTURE.md`](../ARCHITECTURE.md#проектное-решение).

Обозначения: **да** — выполнено, **частично** — выполнено с ограничением,
**н/п** — относится к продвинутому уровню.

## Сводка по разделам ТЗ

| Раздел ТЗ | Требование | Статус | Реализация | Подтверждение |
|---|---|---|---|---|
| 7 | Разделение подсистем | да | `transport/`, `identity.py`, `dht/`, `tunnel/`, `app/`, `metrics/`, `cli.py` | `ARCHITECTURE.md`, `tests/` |
| 7 | Прикладной слой не трогает k-bucket напрямую | да | фасад `node.py` | `tests/integration/*` |
| 8 | TCP + собственное кадрирование, заголовок 24 байта | да | `transport/frame.py` | `tests/unit/test_frame.py` |
| 8 | `MAX_FRAME_PAYLOAD = 65536`, проверка до выделения буфера | да | `transport/tcp.py:StreamDecoder.feed` | `tests/negative/test_frame_limits.py` |
| 8 | Частичный заголовок/payload, склейка, обрыв, тайм-аут | да | `StreamDecoder`, `Connection._read_chunk` | `tests/negative/test_partial_frame.py` |
| 8 | Минимальный набор типов сообщений | да | `MsgType` (добавлены `HELLO`/`HELLO_OK`) | `tests/unit/test_frame.py::test_message_type_table_covers_required_messages` |
| 8 | Обоснование формата сериализации сравнением | да | CBOR против JSON и MessagePack | `tools/compare_codecs.py`, `PROTOCOL.md` |
| 9 | Долговременная пара ключей, сохранение в state dir | да | `identity.py:Identity.load_or_create` | `tests/unit/test_identity.py` |
| 9 | `NodeID = SHA-256(canonical_encode(pubkey))` | да | `identity.py:compute_node_id` | тест-вектор в `tests/unit/test_identity.py` |
| 9 | Повторная проверка `NodeID` при получении ключа | да | `dht/contact.py`, `peers.py`, `dht/record.py` | `tests/unit/test_contact.py`, `test_record.py` |
| 10.1 | XOR-метрика | да | `dht/xor.py` | `tests/unit/test_xor.py` |
| 10.1 | k-bucket с LRU и проверкой LRU перед вытеснением | да | `dht/routing.py`, `node.py:_learn` | `tests/unit/test_routing.py`, `test_lookup_correctness.py` |
| 10.1 | Итеративный поиск с `ALPHA = 3` | да | `dht/lookup.py` | `tests/integration/test_dht_lookup.py` |
| 10.1 | `PING`, `FIND_NODE`, `STORE`, `FIND_VALUE` | да | `dht/rpc.py`, `dht/service.py` | `tests/integration/test_dht_storage.py` |
| 10.1 | Bootstrap через известные адреса | да | `node.py:join`, `peers.py:dial_address` | `tests/integration/test_dht_lookup.py` |
| 10.1 | Периодический refresh | да | `node.py:_refresh_loop`, `_refresh_targets` | `test_lookup_correctness.py::test_refresh_target_lands_exactly_in_requested_bucket` |
| 10.1 | Истечение TTL, переопубликование владельцем | да | `dht/storage.py`, `node.py:_maintenance_loop` | `tests/integration/test_dht_storage.py` |
| 10.1 | Репликация на `R = 3` ближайших узлах | да | `node.py:put_record`, `_replication_candidates` | `tests/integration/test_record_freshness.py` |
| 10.1 | Показ содержимого отдельных bucket | да | `dht/routing.py:bucket_table` | `overlay table --full`, `artifacts/experiment/raw/buckets-*.json` |
| 10.2 | Журнал lookup: id, участники, RPC, итерации, тайм-ауты | да | `dht/lookup.py:LookupResult.to_dict` | `overlay lookup --json`, `raw/lookup.jsonl` |
| 10.3 | Структура `NodeRecord`, каноническое представление | да | `dht/record.py` | `PROTOCOL.md`, `tests/unit/test_record.py` |
| 10.3 | Полный набор проверок записи | да | `dht/record.py:validate_record` | `tests/unit/test_record.py` |
| 10.3 | Выбор наибольшего `sequence_number` | да | `dht/lookup.py` (сравнение версий в раунде), `node.py:get_record` | `tests/integration/test_record_freshness.py` |
| 10.3 | TTL 120–300 с, переопубликование ≤ TTL/2 | да | `config.py` (`record_ttl_seconds`, `republish_fraction`) | `tests/unit/test_config.py` |
| 10.3 | `STORE` успешен после ≥ 2 из 3 подтверждений | да | `node.py:put_record` (кворум по хранителям) | `test_record_freshness.py::test_local_copy_does_not_satisfy_holder_quorum` |
| 11.1 | Модель угроз | да | `docs/THREAT-MODEL.md` | документ |
| 11.2 | TLS 1.3 без 1.2 и 0-RTT | да | `security/tls.py` | `test_tls.py::test_tls12_client_is_rejected` |
| 11.2 | Проверка сертификата и привязка ключа к `NodeID` | да | `security/tls.py`, `security/trust.py`, `peers.py` | `test_tls_binding.py` |
| 11.2 | End-to-end защита от ретрансляторов | да | `tunnel/e2e.py` | `test_tunnel.py::test_relay_sees_only_ciphertext` |
| 11.4 | Отрицательные тесты (8 сценариев) | да | `tests/negative/`, `tests/integration/test_tls_binding.py` | см. таблицу ниже |
| 12 | Туннель: ≥ 2 ретранслятора, без петель, `tunnel_id`, TTL, `max_hops` | да | `tunnel/route.py`, `tunnel/manager.py` | `tests/unit/test_tunnel_route.py` |
| 12 | Подтверждение каждым ретранслятором, состояния | да | `tunnel/manager.py:_on_build`, `TunnelState` | `tests/integration/test_tunnel.py` |
| 12 | Контроль доступности и подтверждение передачи | да | health-цикл, `TUNNEL_ACK` | `test_tunnel_recovery.py` |
| 12 | Автоматическое построение нового маршрута после отказа | да | `send_message`, `build` | `test_tunnel_recovery.py`, `tools/scenario_failures.py` |
| 12 | Журнал фактической последовательности узлов | да | `Tunnel.hops`, `selection_log`, `failures` | `overlay tunnels --selection` |
| 12 | Пул из ≥ 3 туннелей, профиль кандидата | н/п | — | продвинутый уровень |
| 13.1 | Сообщения: разрешение, туннель, e2e, ack, дедупликация, история | да | `app/messages.py` | `tests/integration/test_tunnel.py`, `test_tunnel_recovery.py` |
| 13.2 | Передача файлов | н/п | — | продвинутый уровень |
| 14 | Параметры вынесены в конфигурацию | да | `config.py`, `configs/` | `tests/unit/test_config.py` |
| 14 | Не менее двух bootstrap-схем (`star`, `ring`) | да | `tests/lab.py`, `tools/run_lab.py` | `test_lookup_correctness.py::test_ring_scheme_closes_the_ring` |
| 14 | Развёртывание процессов | да | `tools/run_lab.py` | `artifacts/experiment/manifest.json` |
| 15.1 | 10 сценариев эксперимента (1–9 для упрощённого) | да | `tools/run_experiment.py`, `tools/scenario_failures.py` | `artifacts/experiment/raw`, `artifacts/scenario-failures` |
| 15.2 | Обязательные метрики | да | `tools/analyze_results.py` | `artifacts/experiment/analysis/summary.md` |
| 15.3 | Объём наблюдений | да | 5 сходимостей, 30 поисков, 5+5 отказов, 30 сообщений | `raw/*.jsonl`, `analysis.json` |
| 15.3 | Статистика: объём, min, max, медиана, среднее; p95 по правилу | да | `analyze_results.py:describe` | `summary.md` |
| 16 | Критерии приёмки | да | см. таблицу критериев ниже | — |
| 19 | Комплект сдаваемых материалов | частично | код, документация, тесты, сценарии, сырые данные, дамп | записка и презентация — черновики |
| 22 | Запреты | да | см. таблицу запретов ниже | — |

## Отрицательные тесты (раздел 11.4 ТЗ)

| Проверка | Тест | Уровень |
|---|---|---|
| Подмена identity public key | `test_identity_mismatch.py::test_hello_with_foreign_node_id_is_rejected` | транспорт + HELLO |
| Подмена ключа при валидном сертификате | `test_tls_binding.py::test_inbound_certificate_key_must_match_hello_key` | TLS |
| Несоответствие `NodeID` ключу | `test_contact.py::test_contact_rejects_substituted_key` | контакт |
| Изменение поля handshake / ephemeral key | `test_tls_binding.py::test_tampered_handshake_record_is_rejected` | TLS |
| Изменение ciphertext | `test_tls.py::test_tampered_ciphertext_is_rejected` | TLS |
| Повтор кадра в текущей сессии | `test_tls.py::test_replayed_frame_in_session_does_not_repeat_action` | транспорт |
| Повтор кадра из завершённой сессии | `test_tls.py::test_cross_session_replay_is_rejected` | TLS |
| Подмена подписи DHT-записи | `test_record.py::test_record_rejects_foreign_signature` | запись |
| Откат `sequence_number` | `test_storage.py`, `test_dht_storage.py::test_rollback_is_rejected_by_holder` | хранилище |
| Повтор `message_id` в новом туннеле | `test_tls_binding.py::test_same_message_id_in_new_tunnel_is_duplicate` | приложение |

## Критерии приёмки (раздел 16 ТЗ)

| Область | Проверяемый результат | Статус | Подтверждение |
|---|---|---|---|
| Сборка | Запуск по README одной последовательностью | да | `README.md`, `tools/run_lab.py` |
| Транспорт | 100 кадров переменной длины, включая разделённые чтения | да | `test_ping_pong.py::test_many_variable_frames_over_tcp` |
| Ограничение кадра | Завышенный `payload_length` отклонён до выделения буфера | да | `test_frame_limits.py::test_payload_length_rejected_before_allocation` |
| Идентичность | Подмена ключа или `NodeID` приводит к отказу | да | `test_identity_mismatch.py`, `test_tls_binding.py` |
| DHT | Цель, отсутствующая в таблице инициатора, найдена через промежуточный узел | да | `test_dht_lookup.py`, `raw/lookup.jsonl` |
| Невырожденность | Выполнены критерии раздела 6 | да | `analysis/summary.md` (не менее 92 % узлов ниже `N−1`, в 9 из 10 запусков — 100 %) |
| Хранение | Запись на трёх узлах и найдена после отказа хранителя | да | `test_dht_storage.py`, `scenario_failures.py` |
| Запись | Недействительная подпись, истёкший TTL, откат версии отклонены | да | `test_record.py`, `test_storage.py` |
| Конфиденциальность | В перехвате нет открытого прикладного текста | да | `artifacts/tls-dump/capture.pcap`, `tools/tls_probe.py` |
| Replay | Повтор кадра не вызывает повторного прикладного действия | да | `test_tls.py`, `test_tls_binding.py` |
| Туннель | Данные проходят через требуемое число ретрансляторов | да | `test_tunnel.py`, `raw/messages.jsonl` |
| Отказ | После остановки ретранслятора создан новый действующий туннель | да | `test_tunnel_recovery.py`, `scenario_failures.py` |
| Данные | Сырые CSV/JSON соответствуют таблицам и графикам | да | `tools/analyze_results.py` |
| Воспроизводимость | Сценарий запускается без правки кода | да | `README.md`, `manifest.json` |

## Запреты (раздел 22 ТЗ)

| Запрет | Соблюдение |
|---|---|
| Готовая DHT как основная реализация | Собственная реализация: `dht/routing.py`, `dht/lookup.py`, `dht/rpc.py` |
| Собственная реализация криптопримитивов | Используется `cryptography` (Ed25519, TLS); своих примитивов нет |
| Отключение проверки сертификатов ради соединения | `verify_mode = CERT_REQUIRED`; `check_hostname=False` только потому, что идентичность задаётся `NodeID` |
| Хранение закрытых ключей в репозитории | Ключи в `state/`, исключены `.gitignore`; проверено `git ls-files` |
| Полный список узлов для lookup | Lookup использует только k-bucket (`dht/lookup.py`); тест невырожденности это подтверждает |
| Выдача bootstrap-графа за физическую топологию | Разделение графов описано в `ARCHITECTURE.md` и `docs/EXPERIMENT.md` |
| Засчитывание прямого fallback как туннеля | `allow_direct_fallback = false`; тест `test_insufficient_relays_fails_without_direct_fallback` |
| Ручное редактирование адресов или результатов | Все данные получаются скриптами, правки не требуются |
| Графики без исходных CSV/JSON | `analyze_results.py` строит графики только из `raw/*.jsonl` |
| p95/p99 без указания объёма выборки | p95 выводится только при ≥ 20 наблюдениях, p99 не используется |
| Утверждения об анонимности/масштабируемости без модели | Ограничения перечислены в `docs/THREAT-MODEL.md` |

## Чек-лист этапов

| Этап | Обязательные пункты | Желательные | Опционально | Итог |
|---|---|---|---|---|
| 1. Транспорт | E1-1…E1-6 — да | E1-7 — да | E1-8 — да (`tools/compare_codecs.py`) | принят |
| 2. Поиск узлов | E2-1…E2-7 — да | E2-8 — да | E2-9 — да (60 поисков) | принят |
| 3. Хранение DHT | E3-1…E3-6 — да | E3-7 — да | E3-8 — н/п (псевдонимы — продвинутый уровень) | принят |
| 4. Защищённая сессия | E4-1…E4-6 — да | E4-7 — да | E4-8 — н/п (собственный AKE) | принят |
| 5. Туннель | E5-1…E5-6 — да | E5-7 — да (`--relays 3`, журнал выбора) | E5-8 — н/п (пул туннелей) | принят |
| 6. Масштабирование | E6-1…E6-6 — да | E6-7 — частично (`tree`, `multi-seed` в стенде, без сравнения) | E6-8 — н/п (N = 20–21) | принят |
| 7. Расширение | E7-1…E7-3 — да | E7-4…E7-6 — н/п | E7-7, E7-8 — н/п | принят |
| 8. Эксперимент | E8-1…E8-6 — да | E8-7 — да | E8-8 — частично (сравнение схем) | принят |
| 9. Документация | E9-1…E9-6 — да | E9-7 — да (локальный прогон `ruff`/`mypy`/`pytest`) | E9-8 — частично | принят |
| 10. Защита | E10-1…E10-6 — да | E10-7 — да | E10-8 — н/п | принят |

## Ограничения и честные оговорки

1. **Уровень — упрощённый.** Собственный AKE, передача файлов, `tc/netem`,
   пул из трёх туннелей и профилирование ретрансляторов не реализованы: это
   требования продвинутого уровня (разделы 5, 11.3, 12, 13.2, 15.1).
2. **Развёртывание — процессы, а не Docker.** Раздел 14 допускает
   «независимые процессы»; `tools/run_lab.py` создаёт `N` узлов с раздельными
   ключами, портами, хранилищами и журналами.
3. **Ограниченный underlay (E7-5) не реализован**: сеть использует общий
   underlay, поэтому «звезда», «кольцо», «дерево» и «multi-seed» — схемы
   bootstrap, а не физические топологии. Это соответствует разделу 4 ТЗ.
4. **Время восстановления после отказа ретранслятора** включает ожидание
   подтверждения (`tunnel_data_timeout_seconds`), поэтому медиана около 4 с
   при тайм-ауте 2 с: сначала фиксируется отсутствие подтверждения, затем
   строится новый маршрут.
5. **Диагностика маршрута** проверяет ретрансляторы прямыми соединениями,
   то есть предполагает IP-достижимость узлов underlay. В сценарии с
   ограниченной достижимостью вывод «узел недоступен» означал бы лишь
   отсутствие прямого пути.
6. **Записка и презентация** представлены черновиками (пояснительная записка (вне репозитория),
   доклад и слайды (вне репозитория)) и требуют переноса в требуемый вузом формат.
