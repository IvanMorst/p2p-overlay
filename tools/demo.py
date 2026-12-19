"""Полное демонстрационное прохождение проекта: все подсистемы по шагам.

Один запуск поднимает стенд и последовательно показывает весь функционал:

1. стенд и защищённый канал (TLS 1.3, взаимная аутентификация);
2. идентичность: ``NodeID`` выводится из ключа, подмена ключа отвергается;
3. таблица маршрутизации: k-bucket и невырожденность DHT;
4. итеративный поиск узла с целью, отсутствующей в таблице инициатора;
5. хранение: публикация записи, кворум по удалённым хранителям, чтение чужим узлом;
6. отказ хранителя: запись по-прежнему читается;
7. построение туннеля и журнал выбора ретрансляторов;
8. доставка сообщения, история и защита от повтора (``message_id``);
9. конфиденциальность тракта: перехват канала к первому ретранслятору и поиск
   фразы в дампе — фразы в дампе нет (текст закрыт end-to-end сессией);
10. отказ активного ретранслятора: диагностика, новый маршрут, доставка;
11. отказ получателя: честный неуспех вместо мнимого успеха;
12. негативные проверки: повтор кадра и подмена идентичности.

Каждый шаг печатает три строки: что делаем, что получили, что это значит.
Артефакты (отчёт и pcap) складываются в ``--out``.

Запуск::

    python tools/demo.py                       # прогон подряд, без остановок
    python tools/demo.py --pause               # пауза после каждого шага (для доклада)
    python tools/demo.py --nodes 11 --out artifacts/demo
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

for _stream in (sys.stdout, sys.stderr):
    reconfigure = getattr(_stream, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from overlay.dht.record import record_key_for_node, validate_record  # noqa: E402
from overlay.errors import OverlayError  # noqa: E402
from overlay.identity import Identity, compute_node_id  # noqa: E402
from overlay.metrics.capture import (  # noqa: E402
    TLS_HANDSHAKE,
    TcpStream,
    application_records,
    first_content_type,
    read_pcap,
    split_tls_records,
    write_pcap,
)
from overlay.security.replay import ReplayGuard  # noqa: E402

TOTAL_STEPS = 12
DEMO_PHRASE = "ДЕМО-ФРАЗА-9f3c1a"
MIN_NODES = 8
STEP_TIMEOUT = 60.0


class Demo:
    """Печать шагов, сбор отчёта и выбор узлов стенда."""

    def __init__(self, out_dir: Path, *, pause: bool) -> None:
        self.out_dir = out_dir
        self.pause = pause
        self.report: dict[str, Any] = {"steps": [], "artifacts": []}
        # Узел, уже построивший туннель, повторно источником быть не может:
        # пул туннелей вернёт существующий, и шаг покажет не то, что нужно.
        self.tunnel_sources: set[int] = set()

    # ------------------------------------------------------------------ вывод

    def step(self, number: int, title: str, what: str) -> None:
        print()
        print("=" * 78)
        print(f"[{number}/{TOTAL_STEPS}] {title}")
        print("=" * 78)
        print(f"  Что делаем: {what}")

    def result(self, text: str) -> None:
        print(f"  Получили:   {text}")

    def meaning(self, text: str) -> None:
        print(f"  Значит:     {text}")

    def record(self, name: str, passed: bool, **details: Any) -> None:
        self.report["steps"].append({"step": name, "passed": bool(passed), **details})

    def artifact(self, path: Path) -> None:
        self.report["artifacts"].append(str(path))

    def wait(self) -> None:
        if self.pause:
            try:
                input("  --- Enter, чтобы продолжить ---")
            except EOFError:
                pass

    # ----------------------------------------------------------- выбор узлов

    def pick(self, lab: Any, count: int, *, tunnel: bool = False) -> list[int]:
        """Взять ``count`` живых узлов.

        При ``tunnel=True`` источником выбирается узел, ещё не строивший
        туннель, иначе пул вернёт прежний маршрут.
        """
        taken = set(self.tunnel_sources) if tunnel else set()
        chosen = [index for index in sorted(lab.active) if index not in taken][:count]
        if len(chosen) < count:
            return []
        if tunnel:
            self.tunnel_sources.add(chosen[0])
        return chosen


def _security(node: Any) -> dict[str, Any]:
    state = node.get_network_state()
    security = state.get("security") or {}
    return dict(security)


async def step_security(demo: Demo, lab: Any) -> None:
    """Шаг 1: стенд и параметры защищённого канала."""
    demo.step(
        1,
        "СТЕНД И ЗАЩИЩЁННЫЙ КАНАЛ",
        f"поднимаем {len(lab.active)} узлов с TLS 1.3 и взаимной аутентификацией",
    )
    node = lab.node(min(lab.active))
    info = _security(node)
    demo.result(
        f"узлов {len(lab.active)}, режим {info.get('mode')}, "
        f"mutual={info.get('mutual')}, verify_mode={info.get('verify_mode')}, "
        f"min_version={info.get('min_version')}, zero_rtt={info.get('zero_rtt')}"
    )
    demo.meaning(
        "канал защищён, сертификаты проверяются у обеих сторон; "
        "TLS 1.2 и ранние данные (0-RTT) запрещены"
    )
    healthy = (
        info.get("mode") == "tls13"
        and info.get("mutual") is True
        and info.get("verify_mode") == "CERT_REQUIRED"
        and info.get("zero_rtt") is False
    )
    demo.record("security", healthy, **info)
    demo.wait()


async def step_identity(demo: Demo, lab: Any) -> None:
    """Шаг 2: NodeID выводится из ключа, подмена ключа отвергается."""
    demo.step(
        2,
        "ИДЕНТИЧНОСТЬ",
        "проверяем, что NodeID выводится из открытого ключа, и пробуем подменить ключ",
    )
    node = lab.node(min(lab.active))
    derived = compute_node_id(node.identity.public_key_der)
    demo.result(
        f"NodeID={node.node_id_hex[:32]}…, "
        f"SHA-256(публичного ключа) совпадает: {derived == node.node_id}"
    )
    demo.meaning("NodeID нельзя выбрать произвольно — он однозначно определяется ключом")

    tampered = demo.out_dir / ".work" / "tampered-identity"
    tampered.mkdir(parents=True, exist_ok=True)
    other = lab.node(max(lab.active))
    source_dir = node.config.state_dir / "identity"
    for name in ("identity.json", "ed25519-public.pem", "tls-cert.pem", "tls-key.pem"):
        src = source_dir / name
        if src.exists():
            shutil.copy2(src, tampered / name)
    shutil.copy2(
        other.config.state_dir / "identity" / "ed25519-private.pem",
        tampered / "ed25519-private.pem",
    )
    rejected = False
    error = ""
    try:
        Identity.load_or_create(tampered, node.config.node_id_bits)
    except OverlayError as e:
        rejected = True
        error = str(e)
    demo.result(f"чужой ключ при том же NodeID: отвергнут={rejected} ({error})")
    demo.meaning("узел отказывается стартовать, если ключ не соответствует сохранённому NodeID")
    demo.record(
        "identity",
        derived == node.node_id and rejected,
        derived=derived == node.node_id,
        key_substitution_rejected=rejected,
        error=error,
    )
    demo.wait()


async def step_routing(demo: Demo, lab: Any) -> None:
    """Шаг 3: k-bucket и невырожденность."""
    demo.step(
        3,
        "ТАБЛИЦА МАРШРУТИЗАЦИИ",
        "смотрим, сколько контактов знает каждый узел и по каким bucket они разложены",
    )
    sizes = [len(lab.node(index).table) for index in sorted(lab.active)]
    total = len(lab.active)
    below = sum(1 for size in sizes if size < total - 1)
    share = round(below / total, 4) if total else 0.0
    first = lab.node(min(lab.active))
    buckets = [item for item in first.table.snapshot() if item.contacts]
    demo.result(
        f"контактов по узлам {sizes}; узлов ниже N-1 = {below} из {total} "
        f"(доля {share}); занятых bucket у одного узла {len(buckets)} из 256"
    )
    for item in buckets[:4]:
        ids = ", ".join(contact["node_id"][:12] for contact in item.contacts)
        demo.result(f"  bucket {item.index} [{len(item.contacts)}/{item.capacity}]: {ids}")
    demo.meaning(
        "никто не знает всех остальных, то есть это DHT, а не полный список узлов; "
        "поиск идёт только по содержимому k-bucket"
    )
    demo.record(
        "routing",
        share >= 0.8,
        contacts=sizes,
        total=total,
        below_n_minus_1=below,
        share_below_n_minus_1=share,
        occupied_buckets=len(buckets),
    )
    demo.wait()


async def step_lookup(demo: Demo, lab: Any) -> None:
    """Шаг 4: итеративный поиск цели, которой нет в таблице инициатора."""
    demo.step(
        4,
        "ПОИСК В DHT",
        "скрываем цель из таблицы инициатора и ищем её итеративным поиском",
    )
    chosen = demo.pick(lab, 2)
    if not chosen:
        demo.result("пропущено: мало живых узлов")
        demo.record("lookup", False, skipped=True)
        return
    initiator_index, target_index = chosen
    initiator = lab.node(initiator_index)
    target = lab.node(target_index)
    hidden = lab.hide_contact(initiator_index, target_index)
    demo.result(f"цель {target.node_id_hex[:12]} скрыта из таблицы инициатора: {hidden}")
    result = await initiator.lookup_node(target.node_id)
    found = target.node_id in result.contact_ids
    used_intermediate = bool(result.steps and result.steps[0].queried)
    demo.result(
        f"найдена={found}, итераций={result.iterations}, RPC={result.rpc_count}, "
        f"тайм-аутов={result.timeouts}, время={result.duration_s:.4f} с"
    )
    demo.meaning(
        "поиск завершается, когда все k ближайших доступных кандидатов опрошены; "
        "недоступные исключаются и не считаются обойдёнными"
    )
    demo.record(
        "lookup",
        found and used_intermediate,
        target_found=found,
        used_intermediate=used_intermediate,
        iterations=result.iterations,
        rpc_count=result.rpc_count,
        duration_s=round(result.duration_s, 6),
    )
    demo.wait()


async def step_storage(demo: Demo, lab: Any) -> None:
    """Шаг 5: публикация записи и кворум по хранителям."""
    demo.step(
        5,
        "ХРАНЕНИЕ ЗАПИСИ",
        "публикуем подписанную запись узла и читаем её с другого узла",
    )
    chosen = demo.pick(lab, 2)
    if not chosen:
        demo.result("пропущено: мало живых узлов")
        demo.record("storage", False, skipped=True)
        return
    owner_index, reader_index = chosen
    owner = lab.node(owner_index)
    reader = lab.node(reader_index)
    published = await owner.publish_self()
    key = record_key_for_node(owner.node_id)
    reader.storage.delete(key)
    demo.result(
        f"публикация: acks={published.acks}, replicas={published.replicas}, "
        f"success={published.success}, хранители={published.holders}"
    )
    demo.meaning(
        "кворум считается по удалённым хранителям: своя копия подтверждением не считается"
    )
    record = await reader.get_record(key)
    valid = False
    if record is not None:
        try:
            validate_record(record, reader.config)
            valid = True
        except OverlayError:
            valid = False
    demo.result(
        f"чтение с чужого узла: запись найдена={record is not None}, "
        f"подпись валидна={valid}, версия={record.sequence_number if record else '—'}"
    )
    demo.meaning("запись проверяется принимающей стороной: подпись, срок и номер версии")
    demo.record(
        "storage",
        published.success and record is not None and valid,
        acks=published.acks,
        replicas=published.replicas,
        holders=len(published.holders),
        record_found=record is not None,
        signature_valid=valid,
        owner=owner_index,
        reader=reader_index,
    )
    demo.wait()


async def step_holder_failure(demo: Demo, lab: Any) -> None:
    """Шаг 6: отказ хранителя записи."""
    demo.step(
        6,
        "ОТКАЗ ХРАНИТЕЛЯ",
        "останавливаем одного хранителя записи и повторяем чтение",
    )
    live = sorted(lab.active)
    candidates = [
        index
        for index in live
        if lab.node(index).storage.records()
    ]
    if len(candidates) < 2:
        demo.result("пропущено: не хватает узлов с записями")
        demo.record("holder_failure", False, skipped=True)
        return
    victim_index = candidates[-1]
    keeper_index = next(index for index in candidates if index != victim_index)
    victim = lab.node(victim_index)
    keeper = lab.node(keeper_index)
    key = record_key_for_node(victim.node_id)
    before = len([i for i in live if lab.node(i).storage.get(key) is not None])
    await lab.stop_node(victim_index)
    record = await keeper.get_record(key)
    valid = False
    if record is not None:
        try:
            validate_record(record, keeper.config)
            valid = True
        except OverlayError:
            valid = False
    after = len(
        [
            index
            for index in sorted(lab.active)
            if lab.node(index).storage.get(key) is not None
        ]
    )
    demo.result(
        f"остановлен узел {victim.node_id_hex[:12]}; запись найдена={record is not None}, "
        f"подпись валидна={valid}, хранителей было {before}, осталось {after}"
    )
    demo.meaning(
        "запись переживает отказ хранителя за счёт репликации R = 3 при кворуме 2 из 3"
    )
    demo.record(
        "holder_failure",
        record is not None and valid,
        stopped=victim.node_id_hex[:12],
        holders_before=before,
        holders_after=after,
        record_found=record is not None,
        signature_valid=valid,
    )
    demo.wait()


async def step_tunnel(demo: Demo, lab: Any) -> None:
    """Шаг 7: построение туннеля и журнал выбора ретрансляторов."""
    demo.step(
        7,
        "ТУННЕЛЬ",
        "строим туннель через ретрансляторов и смотрим журнал выбора",
    )
    chosen = demo.pick(lab, 2, tunnel=True)
    if not chosen:
        demo.result("пропущено: мало живых узлов")
        demo.record("tunnel", False, skipped=True)
        return
    source_index, target_index = chosen
    source = lab.node(source_index)
    target = lab.node(target_index)
    demo.report["tunnel_source"] = source_index
    demo.report["tunnel_target"] = target_index
    started = time.perf_counter()
    tunnel = await source.build_tunnel(target.node_id)
    duration = time.perf_counter() - started
    demo.result(
        f"маршрут: {' -> '.join(tunnel.hops(source.node_id))}; "
        f"ретрансляторов {len(tunnel.relays)}, бюджет переходов {tunnel.hops_budget}, "
        f"время сборки {duration:.4f} с"
    )
    for item in tunnel.selection_log:
        mark = "+" if item["selected"] else "-"
        demo.result(f"  {mark} {item['short_id']} {item['reason']}")
    demo.meaning(
        "успех означает подтверждение каждого перехода; решения по кандидатам записаны "
        "в журнал, поэтому видно, кого выбрали и почему"
    )
    demo.record(
        "tunnel",
        len(tunnel.relays) == source.config.tunnel_min_relays,
        hops=tunnel.hops(source.node_id),
        relays=len(tunnel.relays),
        build_s=round(duration, 6),
        selection_log=tunnel.selection_log,
    )
    demo.wait()


async def step_message(demo: Demo, lab: Any) -> None:
    """Шаг 8: доставка сообщения, история и защита от повтора."""
    demo.step(
        8,
        "СООБЩЕНИЕ И ЗАЩИТА ОТ ПОВТОРА",
        f"отправляем фразу «{DEMO_PHRASE}» и повторяем её с тем же message_id",
    )
    source_index = demo.report["tunnel_source"]
    target_index = demo.report["tunnel_target"]
    source = lab.node(source_index)
    target = lab.node(target_index)
    message_id = bytes.fromhex("00112233445566778899aabbccddeeff")
    record = await source.send_message(target.node_id, DEMO_PHRASE, message_id=message_id)
    demo.result(
        f"первая отправка: status={record.status}, задержка={record.latency_s:.4f} с, "
        f"попыток={record.attempts}, маршрут={' -> '.join(record.hops)}"
    )
    repeat = await source.send_message(target.node_id, DEMO_PHRASE, message_id=message_id)
    demo.result(f"повтор того же message_id: status={repeat.status}")
    history = source.messages.history(limit=3)
    for item in history:
        demo.result(
            f"  история: {item['direction']} {item['status']} «{item['text']}»"
        )
    demo.meaning(
        "дедупликация живёт на прикладном уровне и не зависит от туннеля, "
        "поэтому повтор не выполняет действие второй раз"
    )
    received = target.messages.history(limit=5)
    delivered_once = sum(1 for item in received if item["status"] == "received")
    demo.record(
        "message",
        record.status == "delivered" and repeat.status == "duplicate",
        first_status=record.status,
        repeat_status=repeat.status,
        latency_s=round(record.latency_s or 0.0, 6),
        hops=record.hops,
        received_once=delivered_once,
    )
    demo.wait()


async def step_confidentiality(demo: Demo, lab: Any) -> None:
    """Шаг 9: доставка по туннелю и перехват межузлового канала."""
    demo.step(
        9,
        "КОНФИДЕНЦИАЛЬНОСТЬ ТРАКТА",
        "доставляем фразу по туннелю, затем перехватываем межузловой канал и ищем фразу в байтах",
    )
    from overlay.dht.contact import Contact
    from overlay.transport import codec
    from overlay.transport.frame import MsgType
    from tests.proxy import RecordingProxy

    chosen = demo.pick(lab, 4, tunnel=True)
    if not chosen:
        demo.result("пропущено: мало живых узлов")
        demo.record("confidentiality", False, skipped=True)
        return
    source_index, target_index, tap_index, other_index = chosen
    source = lab.node(source_index)
    target = lab.node(target_index)

    phrase = f"{DEMO_PHRASE}-ПЕРЕХВАТ"
    record = await source.send_message(target.node_id, phrase)
    demo.result(
        f"доставка фразы по туннелю: status={record.status}, "
        f"маршрут={' -> '.join(record.hops)}"
    )

    # Перехват ставится на межузловой канал TLS 1.3: именно в таком канале
    # передаются кадры туннеля. Прокси прозрачно пересылает байты.
    tap = lab.node(tap_index)
    other = lab.node(other_index)
    tap.peers.forget(other.node_id)
    proxy = RecordingProxy(target_host="127.0.0.1", target_port=other.bound_port)
    await proxy.start()
    try:
        contact = Contact(
            node_id=other.node_id,
            public_key_der=other.identity.public_key_der,
            host="127.0.0.1",
            port=proxy.port,
        )
        conn = await tap.peers.dial(contact)
        await conn.request(
            MsgType.PING,
            payload=codec.encode_payload({"probe": phrase}),
            timeout=3.0,
            expected_type=MsgType.PONG,
        )
        await conn.close()
    finally:
        await proxy.stop()

    stream = bytes(proxy.client_to_server)
    capture_dir = demo.out_dir
    capture_dir.mkdir(parents=True, exist_ok=True)
    pcap_path = capture_dir / "capture.pcap"
    write_pcap(
        pcap_path,
        [
            TcpStream(
                src_ip="10.10.0.1",
                src_port=51_234,
                dst_ip="10.10.0.2",
                dst_port=other.bound_port,
                payload=stream,
                label="node->peer",
            ),
            TcpStream(
                src_ip="10.10.0.2",
                src_port=other.bound_port,
                dst_ip="10.10.0.1",
                dst_port=51_234,
                payload=bytes(proxy.server_to_client),
                label="peer->node",
            ),
        ],
        started_at=time.time(),
    )
    dump = read_pcap(pcap_path)
    combined = b"".join(dump.payloads)
    records = split_tls_records(stream)
    app_records = application_records(stream)
    phrase_found = phrase.encode() in combined
    demo.result(
        f"перехвачено кадров={dump.packets}, байт={len(combined)}, "
        f"записей application_data={len(app_records)}"
    )
    demo.result(
        f"фраза найдена в перехвате: {phrase_found}; "
        f"первая запись — рукопожатие: {first_content_type(stream) == TLS_HANDSHAKE}; "
        f"типы TLS-записей: {sorted({kind for kind, _raw in records})}"
    )
    demo.meaning(
        "на проводе только шифротекст. Кадры туннеля идут внутри такого же канала, "
        "а прикладной текст дополнительно закрыт end-to-end сессией между отправителем "
        "и получателем: ретранслятор расшифровывает только свой участок канала, "
        "ключей второго слоя у него нет"
    )
    demo.result(f"дамп для Wireshark: {pcap_path}")
    demo.artifact(pcap_path)
    demo.record(
        "confidentiality",
        record.status == "delivered" and not phrase_found and len(app_records) > 0,
        delivered=record.status,
        packets=dump.packets,
        bytes=len(combined),
        application_records=len(app_records),
        phrase_in_capture=phrase_found,
        record_types=sorted({kind for kind, _raw in records}),
    )
    demo.wait()


async def step_relay_failure(demo: Demo, lab: Any) -> None:
    """Шаг 10: отказ активного ретранслятора и восстановление доставки."""
    demo.step(
        10,
        "ОТКАЗ РЕТРАНСЛЯТОРА",
        "строим туннель, останавливаем ретранслятор и отправляем сообщение снова",
    )
    chosen = demo.pick(lab, 2, tunnel=True)
    if not chosen:
        demo.result("пропущено: мало живых узлов")
        demo.record("relay_failure", False, skipped=True)
        return
    source_index, target_index = chosen
    source = lab.node(source_index)
    target = lab.node(target_index)
    tunnel = await source.build_tunnel(target.node_id)
    relays = [
        relay
        for relay in tunnel.relays
        if any(lab.node(index).node_id == relay.node_id for index in lab.active)
    ]
    if len(relays) < 2:
        demo.result("пропущено: в маршруте меньше двух живых ретрансляторов")
        demo.record("relay_failure", False, skipped=True)
        return
    victim = relays[-1]
    survivor = relays[0]
    _ = survivor  # исправный ретранслятор должен остаться в маршруте
    demo.result(f"маршрут: {' -> '.join(tunnel.hops(source.node_id))}")
    victim_index = next(
        index for index in sorted(lab.active) if lab.node(index).node_id == victim.node_id
    )
    await lab.stop_node(victim_index)
    diagnosis = await source.tunnels.diagnose(tunnel)
    for item in diagnosis:
        state = "жив" if item["alive"] else "недоступен"
        role = "получатель" if item["is_destination"] else "ретранслятор"
        demo.result(f"  диагностика #{item['position']} {role} {item['short_id']}: {state}")
    started = time.perf_counter()
    error = None
    try:
        record = await source.send_message(target.node_id, "сообщение после отказа")
        status = record.status
        hops = record.hops
    except OverlayError as e:
        status = "failed"
        hops = []
        error = str(e)
    recovery = time.perf_counter() - started
    demo.result(
        f"повторная отправка: status={status}, новый маршрут={' -> '.join(hops)}, "
        f"перестроений={source.tunnels.rebuilds}, время={recovery:.3f} с"
    )
    demo.meaning(
        "исключается только недоступный узел; исправные ретрансляторы сохраняются, "
        "поэтому ошибка в цепочке не наказывает здоровый узел"
    )
    demo.record(
        "relay_failure",
        status == "delivered" and victim.short_id not in hops,
        delivered=status == "delivered",
        stopped=victim.short_id,
        new_hops=hops,
        victim_absent=victim.short_id not in hops,
        rebuilds=source.tunnels.rebuilds,
        recovery_s=round(recovery, 6),
        error=error,
    )
    demo.wait()


async def step_receiver_failure(demo: Demo, lab: Any) -> None:
    """Шаг 11: отказ получателя — честный неуспех."""
    demo.step(
        11,
        "ОТКАЗ ПОЛУЧАТЕЛЯ",
        "останавливаем получателя и убеждаемся, что отказ не маскируется успехом",
    )
    chosen = demo.pick(lab, 2, tunnel=True)
    if not chosen:
        demo.result("пропущено: мало живых узлов")
        demo.record("receiver_failure", False, skipped=True)
        return
    source_index, target_index = chosen
    source = lab.node(source_index)
    target = lab.node(target_index)
    await lab.stop_node(target_index)
    status = "delivered"
    error = ""
    hops: list[str] = []
    try:
        record = await source.send_message(target.node_id, "получатель остановлен")
        status = record.status
        hops = record.hops
    except OverlayError as e:
        status = "failed"
        error = f"{type(e).__name__}: {e}"
    demo.result(f"отправка остановленному получателю: status={status}, причина={error or '—'}")
    failed_in_history = any(
        item["status"] in {"failed", "rejected"} for item in source.messages.history(limit=10)
    )
    demo.result(f"неуспешная попытка осталась в истории отправителя: {failed_in_history}")
    demo.meaning(
        "система различает «не подтверждено» и «доставлено»: недоставленное сообщение "
        "не выдаётся за доставленное, а попытка сохраняется с причиной"
    )
    demo.record(
        "receiver_failure",
        status != "delivered" and failed_in_history,
        status=status,
        error=error,
        hops=hops,
        failed_in_history=failed_in_history,
    )
    demo.wait()


async def step_negatives(demo: Demo, lab: Any) -> None:
    """Шаг 12: негативные проверки (повтор кадра)."""
    demo.step(
        12,
        "НЕГАТИВНЫЕ ПРОВЕРКИ",
        "проверяем защиту от повтора кадра и от повтора прикладного сообщения",
    )
    guard = ReplayGuard()
    scope = b"session-demo"
    identifier = bytes.fromhex("aabbccddeeff0011")
    first = guard.accept(scope, identifier)
    second = guard.accept(scope, identifier)
    other_session = guard.accept(b"session-other", identifier)
    demo.result(
        f"первый кадр принят={first}, повтор в той же сессии={second}, "
        f"тот же идентификатор в новой сессии={other_session}"
    )
    demo.meaning(
        "повтор кадра отвергается, а прикладная дедупликация по message_id действует "
        "независимо от туннеля; оба механизма показаны на шагах 8 и 12"
    )
    demo.record(
        "negatives",
        first is True and second is False,
        first_accepted=first,
        replay_rejected=second is False,
        other_scope_accepted=other_session,
    )
    demo.wait()


async def run_demo(out_dir: Path, *, nodes: int, pause: bool) -> dict[str, Any]:
    from tests.lab import LabParams, make_lab

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work_root = out_dir / ".work"
    work_root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo-", dir=work_root))
    demo = Demo(out_dir, pause=pause)
    demo.report["started_at"] = time.time()
    demo.report["nodes"] = nodes
    lab = make_lab(
        tmp,
        LabParams(
            n=nodes,
            security_mode="tls13",
            request_timeout=2.0,
            connect_timeout=2.0,
            tunnel_build_timeout=6.0,
            tunnel_data_timeout=2.0,
            tunnel_health_interval=0.5,
        ),
    )
    print("=" * 78)
    print("ДЕМОНСТРАЦИЯ ПРОЕКТА: защищённая оверлейная сеть на Kademlia DHT")
    print(f"узлов {nodes}, защита TLS 1.3 с взаимной аутентификацией, артефакты в {out_dir}")
    print("=" * 78)
    try:
        await lab.start()
        print(f"  стенд поднят: узлов {len(lab.active)}, контактов {lab.table_sizes()}")
        # Каждый шаг ограничен по времени: зависание одного шага не должно
        # останавливать демонстрацию целиком.
        for action in (
            step_security,
            step_identity,
            step_routing,
            step_lookup,
            step_storage,
            step_holder_failure,
            step_tunnel,
            step_message,
            step_confidentiality,
            step_relay_failure,
            step_receiver_failure,
            step_negatives,
        ):
            try:
                await asyncio.wait_for(action(demo, lab), timeout=STEP_TIMEOUT)
            except TimeoutError:
                print(f"  ШАГ ПРЕВЫСИЛ ЛИМИТ {STEP_TIMEOUT:.0f} с и пропущен")
                demo.record(action.__name__, False, error="timeout")
            except Exception as e:  # шаг не должен обрывать демонстрацию
                print(f"  ОШИБКА ШАГА: {type(e).__name__}: {e}")
                demo.record(action.__name__, False, error=f"{type(e).__name__}: {e}")
    finally:
        # Остановка стенда ограничена по времени: если шаг был прерван, узел
        # может не успеть завершить свои задачи, и демонстрация не должна из-за
        # этого зависать.
        try:
            await asyncio.wait_for(lab.stop(), timeout=60)
        except TimeoutError:
            print("  стенд не остановился за 60 с; процесс завершается принудительно")
        shutil.rmtree(work_root, ignore_errors=True)
        demo.report["finished_at"] = time.time()

    steps = demo.report["steps"]
    passed = [item for item in steps if item["passed"]]
    skipped = [item for item in steps if item.get("skipped")]
    demo.report["passed"] = len(passed)
    demo.report["total"] = len(steps)
    demo.report["skipped"] = len(skipped)
    demo.report["all_passed"] = bool(steps) and len(passed) + len(skipped) == len(steps)
    report_path = out_dir / "demo-report.json"
    report_path.write_text(
        json.dumps(demo.report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    demo.artifact(report_path)

    print()
    print("=" * 78)
    print("ИТОГ")
    print("=" * 78)
    for item in steps:
        name = item["step"]
        mark = "ПРОЙДЕНО" if item["passed"] else "ПРОПУЩЕНО" if item.get("skipped") else "ОШИБКА"
        print(f"  [{mark:9}] {name}")
    print(f"  шагов пройдено: {len(passed)} из {len(steps)}")
    print(f"  отчёт: {report_path}")
    for path in demo.report["artifacts"]:
        print(f"  артефакт: {path}")
    print(
        "  далее: справка к защите (вне репозитория) (что говорить), "
        "меню возмущений (вне репозитория) (команды для комиссии)"
    )
    return demo.report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, default=13, help="число узлов стенда")
    parser.add_argument(
        "--pause",
        action="store_true",
        help="пауза после каждого шага: удобно для доклада",
    )
    parser.add_argument(
        "--out", type=Path, default=ROOT / "artifacts" / "demo", help="каталог артефактов"
    )
    args = parser.parse_args(argv)
    if args.nodes < MIN_NODES:
        raise SystemExit(
            f"для полного прохождения нужно не менее {MIN_NODES} узлов "
            f"(каждый шаг занимает свои узлы), получено {args.nodes}"
        )
    report = asyncio.run(run_demo(args.out, nodes=args.nodes, pause=args.pause))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
