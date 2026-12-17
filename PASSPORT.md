# Паспорт реализации

Слайд 1 презентации содержит ту же таблицу в сокращённом виде; здесь она
приведена полностью. Столбец «Где в коде» обязателен: комиссия выбирает строку
и просит её показать.

| Параметр | Значение | Где в коде или данных |
|---|---|---|
| tag, хэш коммита | `v1.0`; хэш — вывод `git rev-parse --short v1.0` (на экране печатается той же командой) | репозиторий: `git tag -l`, `git log -1 --oneline v1.0` |
| Уровень | упрощённый | `ARCHITECTURE.md`, раздел «Проектное решение» |
| Конфигурируемые параметры | `N = 13`, `k = 3`, `ALPHA = 3`, `R = 3`, кворум 2, TTL записи 180 с, republish 0.5, refresh 60 с, тайм-ауты запроса и соединения, `min/max` ретрансляторов, `max_hops`, TTL туннеля, idle-таймаут, `max_frame_payload = 65536`, `max_message_bytes = 8192` | `src/overlay/config.py` (класс `Config`, функция `load`); примеры — `results/demo/configs/node0.toml` |
| Язык, стек, библиотеки | Python 3.13, `asyncio`, `cbor2 6.3.0` (MIT), `cryptography 50.0.2` (Apache-2.0 OR BSD-3-Clause) | `pyproject.toml`; `docs/COMPLIANCE.md`, раздел о библиотеках |
| Формат сериализации | канонический CBOR | `src/overlay/transport/codec.py` |
| Формула `NodeID` | `NodeID = SHA-256(DER SubjectPublicKeyInfo)[:node_id_bits/8]`, ключ — Ed25519 | `src/overlay/identity.py:canonical_public_key`, `compute_node_id`, `verify_node_id` |
| Защита канала | TLS 1.3 с взаимной аутентификацией; TLS 1.2 и 0-RTT запрещены | `src/overlay/security/tls.py` (класс `TlsSecurity`), `src/overlay/config.py` (`security.mode`) |
| Где проверяется связь ключа и ожидаемого `NodeID` | на обеих сторонах при рукопожатии: ключ сертификата должен совпасть с ключом из `HELLO` и с `NodeID` | `src/overlay/peers.py:_bind_certificate_to_identity` (вызывается из `accept` и `_handshake`); `src/overlay/security/trust.py:verify_peer_certificate` |
| Защита от повтора | два уровня: `request_id` в пределах соединения и `message_id` на прикладном уровне (не зависит от туннеля) | `src/overlay/transport/tcp.py` (`Connection._seen_requests`), `src/overlay/security/replay.py:ReplayGuard`, `src/overlay/app/messages.py` |
| Условие остановки lookup | завершение, когда все `k` ближайших **доступных** кандидатов опрошены либо неопрошенных не осталось; недоступный кандидат исключается из рабочего набора и не считается обойдённым | `src/overlay/dht/lookup.py:Lookup.run` (метод и поле `LookupResult.unreachable`) |
| Выбор ретрансляторов | случайная выборка из живых кандидатов с журналом «выбран / отклонён и почему» | `src/overlay/tunnel/manager.py:_select_relays` (метрика `tunnel.selection`) |
| Пороги перехода туннеля в `DEGRADED` | `health_interval_seconds = 2.0`, `data_timeout_seconds = 5.0`, `max_retries = 3`, TTL туннеля 300 с, idle-таймаут 60 с | `src/overlay/config.py`; `src/overlay/tunnel/manager.py` (`_health_loop`, `diagnose`) |
| TTL записи, интервал republish | `record_ttl_seconds = 180`, `republish_fraction = 0.5`, `refresh_interval_seconds = 60` | `src/overlay/config.py`; `src/overlay/node.py:_maintenance_loop` (строка метрики `dht.republish`) |
| Проверка размера | до выделения буфера: `payload_length` сверяется с `max_frame_payload`; у получателя — свой `max_message_bytes` и объявленная длина e2e-записи | `src/overlay/transport/tcp.py` (`StreamDecoder.feed`), `src/overlay/app/messages.py:_on_incoming`, `src/overlay/tunnel/e2e.py` (`max_frame_bytes`) |
| Расширение | нет: уровень упрощённый, продвинутые требования не заявляются | `docs/COMPLIANCE.md`, раздел «Ограничения» |

## Готовые команды к слайду 1

```powershell
git tag -l                              # v1.0
git rev-parse --short v1.0              # хэш для доклада
git log -1 --oneline v1.0
overlay info --config results/demo/configs/node0.toml --brief   # параметры и защита канала
```

## Что комиссия чаще всего просит открыть

| Просьба | Что открыть |
|---|---|
| «Покажите формулу `NodeID`» | `src/overlay/identity.py`, функция `compute_node_id` |
| «Покажите, где проверяется привязка ключа» | `src/overlay/peers.py`, функция `_bind_certificate_to_identity` |
| «Покажите условие остановки поиска» | `src/overlay/dht/lookup.py`, метод `Lookup.run` |
| «Покажите выбор ретрансляторов» | `src/overlay/tunnel/manager.py`, функция `_select_relays` |
| «Покажите проверку размера кадра» | `src/overlay/transport/tcp.py`, метод `StreamDecoder.feed` |
| «Покажите защиту от повтора» | `src/overlay/transport/tcp.py` (счётчик `replays_rejected`), `src/overlay/app/messages.py` |
