# Меню возмущений: готовые команды

Все команды проверены на стенде. Комиссия называет изменение — вы называете
прогноз, выполняете команду и объясняете результат.

## Подготовка стенда

```powershell
# 1. Стенд: 7 узлов, звезда, 2 ретранслятора, R = 3, живёт 900 секунд
python tools/run_lab.py --nodes 7 --scheme star --relays 2 --duration 900 --dir results/demo

# 2. Узлы, их адреса и порты управления
overlay info --config results/demo/configs/node0.toml --brief
```

Каталог прогона:

```text
results/demo/configs/node0.toml … node6.toml   конфигурации узлов
results/demo/pids/pids.json                    PID каждого узла
results/demo/logs/nodeN.err                    журналы
results/demo/pki/                              CA и ключ CA
results/demo/state/nodeN/                      ключи, сертификат, хранилище
```

Два правила, которые надо помнить всегда:

* команда CLI имеет вид `overlay <команда> --config <путь>` — **`--config`
  идёт после команды**, не перед ней;
* NodeID — 64 hex-символа; получить его: `overlay info --config … --brief`,
  строка `node_id`.

Вспомогательные приёмы:

```powershell
# NodeID узла 3 в переменную
$id3 = (overlay info --config results/demo/configs/node3.toml --brief |
        Select-String node_id) -split '\s+' | Select-Object -Last 1

# Остановить узел 3 (остальной стенд продолжает работать)
$pids = Get-Content results/demo/pids/pids.json -Raw | ConvertFrom-Json
Stop-Process -Id $pids.node3 -Force

# Вернуть узел 3 (в отдельном окне терминала; Ctrl+C останавливает)
overlay run --config results/demo/configs/node3.toml
```

---

## 1. Сменить ключ записи и повторить STORE и FIND_VALUE

В проекте ключ записи не произвольный: по разделу 10.3 ТЗ он **выводится из
NodeID** владельца — `key = SHA-256("node:" || NodeID)`. Поэтому «сменить ключ»
означает «взять запись другого узла».

```powershell
overlay put   --config results/demo/configs/node1.toml        # публикация записи узла 1
overlay get   --config results/demo/configs/node5.toml --node $id1
overlay records --config results/demo/configs/node5.toml      # кто хранит и сколько версий
```

**Ожидание:** `put` → `acks=3 success=True`; `get` с узла 5 возвращает ту же
запись (последовательность, адреса, срок), хотя локальной копии у узла 5 не
было.

**Если спросят, почему ключ производный:** так записано в ТЗ (раздел 10.3).
Произвольный ключ потребовал бы отдельного пространства имён и подписи
владельца для каждого ключа; в упрощённом уровне запись описывает узел.

## 2. Сменить фразу сообщения; передать сообщение около предела кадра и больше

```powershell
# обычная фраза — параметр
overlay send --config results/demo/configs/node0.toml --to $id3 --message "любая ваша фраза"

# около предела приложения (max_message_bytes = 8192 по умолчанию)
$big = "A" * 8000
overlay send --config results/demo/configs/node0.toml --to $id3 --message $big

# больше предела приложения — сообщение отвергается отправителем
$tooBig = "A" * 9000
overlay send --config results/demo/configs/node0.toml --to $id3 --message $tooBig
```

**Пределы, которые надо назвать:** `max_frame_payload = 65536` (кадр
транспорта, ограничение протокола), `max_message_bytes = 8192` (приложение),
`60 КиБ` — наибольший фрагмент e2e-записи. Проверка размера выполняется **на
обеих сторонах**: отправитель не отправит больше `max_message_bytes`, а
получатель подтвердит `rejected`, если его собственный предел меньше.

Чтобы показать предел кадра, поднимите предел приложения правкой конфигурации:

```powershell
# во всех конфигурациях стенда: [app] max_message_bytes = 60000
Get-ChildItem results/demo/configs/*.toml | ForEach-Object {
  (Get-Content $_ -Raw) -replace 'max_message_bytes = \d+', 'max_message_bytes = 60000' |
    Set-Content $_ -Encoding utf8 }
# перезапустить стенд заново (значения читаются при старте узла)
```

**Ожидание:** сообщение 58 000 байт доставляется (дробится на e2e-записи),
сообщение 70 000 байт отвергается с понятной причиной.

## 3. Сменить цель поиска, в том числе на несуществующий NodeID

```powershell
# существующая цель
overlay lookup --config results/demo/configs/node0.toml --node $id3

# цель, которой нет в сети
overlay lookup --config results/demo/configs/node0.toml --node ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff
```

**Ожидание:** в первом случае цель найдена; во втором поиск завершается
успешно (это не ошибка), но возвращает `k` ближайших известных узлов, ни один
из которых не равен цели. В трассе — `iterations`, `rpc`, `timeouts`.

**Что сказать:** поиск заканчивается, когда все `k` ближайших **доступных**
кандидатов опрошены либо неопрошенных не осталось; недоступные исключаются из
рабочего набора и не считаются обойдёнными.

## 4. Изменить ALPHA

```powershell
python tools/run_lab.py --nodes 7 --scheme star --alpha 1 --base-port 7400 --control-base 9400 --duration 600 --dir results/alpha1
python tools/run_lab.py --nodes 7 --scheme star --alpha 5 --base-port 7500 --control-base 9500 --duration 600 --dir results/alpha5
overlay lookup --config results/alpha1/configs/node0.toml --node $id3   # RPC за итерацию
```

**Ожидание:** при `alpha = 1` поиск идёт последовательно — итераций и
«времени» больше, RPC на итерацию равен 1; при `alpha = 5` за одну итерацию
опрашивается больше узлов, итераций меньше. Число RPC в сумме меняется слабо:
`alpha` перераспределяет их между итерациями.

## 5. Изменить тайм-аут RPC при остановленном узле в сети

```powershell
# тайм-аут 3 с (по умолчанию в стенде)
overlay lookup --config results/demo/configs/node0.toml --node $id4

# остановить узел 4 и повторить: он попадёт в кандидаты и не ответит
Stop-Process -Id $pids.node4 -Force
overlay lookup --config results/demo/configs/node0.toml --node $id4
```

Затем поднимите стенд с коротким тайм-аутом и сравните:

```powershell
python tools/run_lab.py --nodes 7 --request-timeout 0.5 --base-port 7600 --control-base 9600 --duration 600 --dir results/timeout
```

**Ожидание:** с тайм-аутом 3 с поиск до остановленного узла занимает около
3 с и завершается успешно через оставшихся кандидатов; с тайм-аутом 0.5 с —
примерно в 6 раз быстрее. В трассе видно `timeouts` и список исключённых.

**Что сказать:** тайм-аут — компромисс: короткий быстрее обнаруживает отказ, но
на медленном канале даёт ложные срабатывания и лишние исключения.

## 6. Изменить K_BUCKET_SIZE

```powershell
python tools/run_lab.py --nodes 7 --scheme star --k 1 --base-port 7700 --control-base 9700 --duration 600 --dir results/k1
python tools/run_lab.py --nodes 7 --scheme star --k 6 --base-port 7800 --control-base 9800 --duration 600 --dir results/k6
overlay table --config results/k1/configs/node0.toml
overlay info  --config results/k6/configs/node0.toml --brief
```

**Ожидание:** при `k = 1` в таблице меньше контактов (по одному на bucket),
`contacts` меньше; при `k = 6` — больше контактов и выше устойчивость к уходу
узлов, но больше памяти и трафика.

**Связь с невырожденностью:** критерий раздела 6 ТЗ — не менее 80 % узлов имеют
менее `N − 1` контактов. При `k = 1` критерий выполняется с запасом, при
большом `k` таблица приближается к полному знанию о сети, и невырожденность
теряется. Именно поэтому в проекте `k = 3` при `N = 13`.

## 7. Изменить R (число хранителей)

```powershell
python tools/run_lab.py --nodes 7 --scheme star --replication 1 --base-port 7900 --control-base 9900 --duration 600 --dir results/r1
python tools/run_lab.py --nodes 7 --scheme star --replication 5 --base-port 8000 --control-base 10000 --duration 600 --dir results/r5
overlay put --config results/r1/configs/node1.toml    # acks=1
overlay put --config results/r5/configs/node1.toml    # acks=5
```

**Ожидание:** `acks` в выводе `put` равно `R`. Кворум по умолчанию —
большинство (`R = 1 → 1`, `R = 3 → 2`, `R = 5 → 3`).

**Что сказать:** кворум считается **по удалённым хранителям**; локальная копия
владельца в него не входит, иначе успех достигался бы одной репликой.

## 8. Остановить другого хранителя, двух, всех трёх

```powershell
overlay records --config results/demo/configs/node0.toml        # кто хранит запись узла 6
Stop-Process -Id $pids.node2 -Force                              # один хранитель
overlay get --config results/demo/configs/node5.toml --node $id6 # запись обязана читаться
Stop-Process -Id $pids.node4 -Force                              # второй
overlay get --config results/demo/configs/node5.toml --node $id6
Stop-Process -Id $pids.node1 -Force                              # третий
overlay get --config results/demo/configs/node5.toml --node $id6
```

**Ожидание:** при отказе одного-двух хранителей запись читается с оставшихся
реплик; после отказа всех хранителей (кроме владельца) запись доступна только
у владельца, а `get` с другого узла возвращает «не найдено».

**Что сказать:** запись переживает отказ `R − кворум` хранителей; при `R = 3`
и кворуме 2 сохраняется работоспособность при отказе одного хранителя.

## 9. Остановить другой ретранслятор: первый, последний, промежуточный

```powershell
overlay send    --config results/demo/configs/node0.toml --to $id3 --message "до отказа"
overlay tunnels --config results/demo/configs/node0.toml --selection   # запомнить маршрут
# остановить, например, второй узел маршрута из вывода выше
Stop-Process -Id $pids.node2 -Force
overlay send    --config results/demo/configs/node0.toml --to $id3 --message "после отказа"
overlay tunnels --config results/demo/configs/node0.toml --selection
```

**Ожидание:** первый `send` после отказа занимает около тайм-аута
подтверждения (`data_timeout_seconds`, в стенде 5 с), затем система
диагностирует маршрут, исключает **только недоступный** узел и строит новый;
второй `send` доставляется, в новом маршруте отказавшего нет, счётчик
`rebuilds` увеличен, а журнал показывает состояние каждого перехода отдельно
(`#1 жив`, `#2 недоступен`, получатель жив).

## 10. Остановить получателя

```powershell
Stop-Process -Id $pids.node3 -Force
overlay send    --config results/demo/configs/node0.toml --to $id3 --message "получатель остановлен"
overlay tunnels --config results/demo/configs/node0.toml
```

**Ожидание:** доставка невозможна, попытка повторяется `max_attempts` раз,
затем `send` завершается неуспешно с понятной причиной; туннель переходит в
`DEGRADED`/`DEAD`. В локальной истории отправителя появляется запись со
статусом `failed`.

**Что сказать:** отказ получателя не маскируется успехом; система различает
«не подтверждено» и «доставлено».

## 11. Изменить число ретрансляторов в маршруте

```powershell
python tools/run_lab.py --nodes 8 --scheme star --relays 1 --base-port 8100 --control-base 10100 --duration 600 --dir results/relay1
python tools/run_lab.py --nodes 8 --scheme star --relays 3 --base-port 8200 --control-base 10200 --duration 600 --dir results/relay3
overlay send    --config results/relay3/configs/node0.toml --to $id7 --message "три ретранслятора"
overlay tunnels --config results/relay3/configs/node0.toml --selection
```

**Ожидание:** маршрут содержит ровно `relays` ретрансляторов плюс инициатор и
получатель; журнал выбора показывает, почему выбран каждый и почему отклонены
остальные. При `relays = 1` маршрут короче и быстрее, но узел один — отказ
разрывает туннель, пока не будет построен новый.

**Замечание ТЗ:** не менее двух ретрансляторов; `relays = 1` показывается как
вырожденный случай и в отчётных прогонах не используется.

## 12. Повторить кадр после перезапуска получателя, в новой сессии

```powershell
$mid = "000000000000000000000000000000ab"
overlay send --config results/demo/configs/node0.toml --to $id3 --message "кадр" --message-id $mid
# перезапустить получателя и построить новый туннель
Stop-Process -Id $pids.node3 -Force
Start-Process -FilePath "overlay" -ArgumentList "run","--config","results/demo/configs/node3.toml"
# повторить тот же кадр в новой сессии и, возможно, в новом туннеле
overlay send --config results/demo/configs/node0.toml --to $id3 --message "кадр" --message-id $mid
overlay history --config results/demo/configs/node0.toml --limit 4
```

**Ожидание:** первый раз `status=delivered`, повтор — `status=duplicate`:
получатель распознал `message_id` и не выполнил прикладное действие второй раз.
Дедупликация не привязана к туннелю, поэтому переживает и перезапуск, и смену
маршрута.

**Что сказать:** защита от повтора двухуровневая — `request_id` в пределах
соединения (транспорт) и `message_id` на прикладном уровне.

## 13. Подключить узел с тем же NodeID, но другим ключом

```powershell
Copy-Item -Recurse results/demo/state/node5 results/demo/state/badident
Copy-Item -Force results/demo/state/node4/identity/ed25519-private.pem `
                  results/demo/state/badident/identity/ed25519-private.pem
# конфигурация с чужим каталогом состояния
(Get-Content results/demo/configs/node5.toml -Raw) `
  -replace '../state/node5', '../state/badident' `
  -replace 'listen_port = 7105', 'listen_port = 7120' `
  -replace 'port = 9105', 'port = 9120' |
  Set-Content results/demo/configs/badident.toml -Encoding utf8
overlay run --config results/demo/configs/badident.toml
```

**Ожидание:** узел не запускается:
`error: stored NodeID does not match the stored private key`, код возврата 1.

**Второй вариант (сертификат не совпадает с HELLO):** подложить в каталог
состояния сертификат другого узла (`tls-cert.pem`/`tls-key.pem`) при своём
ключе — соединение отклоняется на входе проверкой привязки, у принимающей
стороны растёт счётчик `rejected_peers` (видно в `overlay info --brief`).

**Что сказать:** `NodeID` выводится из открытого ключа, поэтому подмена ключа
при сохранённом `NodeID` обнаруживается локально, а подмена сертификата —
удалённой стороной: сертификат обязан соответствовать ключу из `HELLO`.

## 14. Остановить seed-узел и выполнить поиск

```powershell
Stop-Process -Id $pids.node0 -Force          # узел 0 — единственный bootstrap для «звезды»
overlay lookup --config results/demo/configs/node3.toml --node $id6
overlay lookup --config results/demo/configs/node3.toml --node $id1
overlay info   --config results/demo/configs/node3.toml --brief
```

**Ожидание:** поиск продолжает работать: узлы уже знают друг друга, таблицы
маршрутизации сохранились, bootstrap нужен только при входе в сеть. В таблице
узла 3 контакт остановленного узла остаётся до истечения TTL контакта, но при
обращении он исключается из рабочего набора.

**Что сказать:** это и есть невырожденность — сеть не зависит от постоянного
доступа к одной точке входа.

## 15. Уменьшить TTL записи и дождаться истечения

```powershell
# стенд с коротким TTL: 10 секунд
python tools/run_lab.py --nodes 4 --scheme star --ttl 10 --refresh 5 --base-port 7200 --control-base 9200 --duration 600 --dir results/ttl
overlay put     --config results/ttl/configs/node0.toml
overlay records --config results/ttl/configs/node3.toml     # ttl_left около 10 с
# остановить владельца, иначе он переопубликует запись через TTL/2
Stop-Process -Id (Get-Content results/ttl/pids/pids.json -Raw | ConvertFrom-Json).node0 -Force
Start-Sleep -Seconds 13
overlay get     --config results/ttl/configs/node3.toml --node $id0
overlay records --config results/ttl/configs/node3.toml     # expired > 0
```

**Ожидание:** пока владелец жив, `ttl_left` не убывает до нуля: он
переопубликовывает запись с интервалом `TTL × republish_fraction` (по
умолчанию половина TTL) и увеличивает `sequence_number`. После остановки
владельца запись исчезает — `get` возвращает «не найдено» — и хранители
считают её истёкшей.

**Что сказать:** TTL защищает от устаревших данных исчезнувшего владельца, а
переопубликование — от преждевременного удаления живой записи.

## 16. Запустить новый узел с новым ключом и посмотреть присоединение

```powershell
# 1. своя конфигурация на свободных портах
(Get-Content results/demo/configs/node6.toml -Raw) `
  -replace '../state/node6', '../state/node7' `
  -replace 'listen_port = 7106', 'listen_port = 7130' `
  -replace 'port = 9106', 'port = 9130' |
  Set-Content results/demo/configs/node7.toml -Encoding utf8

# 2. выпустить сертификат новому узлу от CA стенда
overlay pki issue --config results/demo/configs/node7.toml `
  --ca-cert results/demo/pki/ca.pem --ca-key results/demo/pki/ca-key.pem

# 3. запустить (в отдельном окне)
overlay run --config results/demo/configs/node7.toml

# 4. посмотреть, как узел вошёл в сеть
overlay info    --config results/demo/configs/node7.toml --brief
overlay contacts --config results/demo/configs/node7.toml
overlay info    --config results/demo/configs/node0.toml --brief   # contacts у вырос
```

**Ожидание:** новый узел получает новый `NodeID` (ключ создаётся при первом
запуске), соединяется с bootstrap-узлом, выполняет self-lookup, публикует свою
запись и появляется в таблицах соседей; его запись доступна другим узлам.

**Что сказать:** идентичность создаётся локально и не требует регистрации;
`NodeID` нельзя «выбрать» — он выводится из ключа.
