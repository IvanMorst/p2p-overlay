"""Воспроизводимый сценарий трёх отказов с проверкой результата.

Один прогон выполняет три инъекции отказа и **проверяет** результат каждой, а не
только факт остановки процесса:

1. **Отказ хранителя записи.** Запись публикуется на R хранителей, один из них
   останавливается; повторный ``FIND_VALUE`` с узла без локальной копии обязан
   вернуть ту же валидную запись (подпись, срок действия, номер версии).
2. **Отказ кандидата поиска.** Останавливается ближайший к цели кандидат в
   таблице инициатора; поиск обязан найти цель через оставшихся кандидатов,
   а остановленный узел — не попасть в результат.
3. **Отказ активного ретранслятора.** Останавливается ретранслятор действующего
   туннеля; система обязана построить новый маршрут, доставить сообщение и не
   включить отказавший узел в новую цепочку, сохранив исправные узлы.

Сырые события пишутся в ``events.jsonl``, итог проверок — в ``report.json``.
Код возврата 0 только при успехе всех проверок.

Запуск::

    python tools/scenario_failures.py --nodes 7 --out artifacts/scenario-failures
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from overlay.dht.record import record_key_for_node, validate_record  # noqa: E402
from overlay.dht.xor import distance_key  # noqa: E402


class EventLog:
    """Пишет каждое наблюдение в JSONL и держит отчёт в памяти."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("w", encoding="utf-8")
        self.count = 0

    def emit(self, kind: str, **fields: Any) -> None:
        record = {"ts": round(time.time(), 6), "kind": kind, **fields}
        self._handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        self._handle.flush()
        self.count += 1

    def close(self) -> None:
        self._handle.close()


def _check(name: str, passed: bool, **details: Any) -> dict[str, Any]:
    return {"check": name, "passed": bool(passed), "details": details}


async def scenario_holder_failure(lab: Any, log: EventLog, *, n: int) -> dict[str, Any]:
    """Отказ хранителя: запись обязана читаться после остановки реплики."""
    owner = lab.node(0)
    key = record_key_for_node(owner.node_id)
    report = await owner.publish_self()
    log.emit(
        "holder.published",
        key=key.hex(),
        acks=report.acks,
        replicas=report.replicas,
        holders=report.holders,
        success=report.success,
    )
    holders = [
        index
        for index in sorted(lab.active)
        if lab.node(index).storage.get(key) is not None
    ]
    readers = [index for index in sorted(lab.active) if index not in holders]
    if not readers:
        return _check("holder_failure", False, reason="нет узла без локальной копии")

    reader_index = readers[0]
    reader = lab.node(reader_index)
    reader.storage.delete(key)
    # Останавливаем реплику, а не владельца записи: так проверяется именно
    # чтение с оставшихся хранителей.
    victim = next(
        (index for index in holders if index not in (0, reader_index)), holders[0]
    )
    victim_id = lab.node(victim).node_id
    await lab.stop_node(victim)
    log.emit(
        "holder.stopped",
        victim=victim_id.hex(),
        victim_index=victim,
        holders=[lab.node(i).node_id.hex() for i in holders if i in lab.active],
    )

    started = time.perf_counter()
    record = await reader.get_record(key)
    latency = time.perf_counter() - started
    log.emit(
        "holder.recovered",
        found=record is not None,
        latency_s=round(latency, 6),
        reader=reader.node_id.hex(),
    )

    valid = False
    sequence = 0
    if record is not None:
        sequence = record.sequence_number
        try:
            validate_record(record, reader.config)
            valid = True
        except Exception as e:  # запись обязана быть валидной
            log.emit("holder.invalid_record", error=f"{type(e).__name__}: {e}")

    remaining_holders = [
        index
        for index in holders
        if index != victim and index in lab.active
        and lab.node(index).storage.get(key) is not None
    ]
    return _check(
        "holder_failure",
        record is not None and valid,
        record_found=record is not None,
        signature_valid=valid,
        sequence_number=sequence,
        replication_holders=len(holders),
        remaining_holders=len(remaining_holders),
        stopped_holder=victim_id.hex(),
        latency_s=round(latency, 6),
        read_from_stopped=victim in holders and victim not in lab.active,
    )


async def scenario_lookup_candidate_failure(
    lab: Any, log: EventLog, *, n: int
) -> dict[str, Any]:
    """Отказ кандидата поиска: цель обязана находиться через оставшихся."""
    initiator_index = 1 if n > 2 else 0
    initiator = lab.node(initiator_index)
    target_index = n - 1
    target = lab.node(target_index)

    candidates = [
        contact
        for contact in initiator.table.all_contacts()
        if contact.node_id != target.node_id
    ]
    candidates.sort(key=lambda contact: distance_key(target.node_id, contact.node_id))
    if not candidates:
        return _check("lookup_candidate_failure", False, reason="нет кандидатов")
    victim = candidates[0]
    victim_index = next(
        (
            index
            for index in sorted(lab.active)
            if lab.node(index).node_id == victim.node_id
        ),
        None,
    )
    already_stopped = victim_index is None
    if victim_index is not None:
        await lab.stop_node(victim_index)
    lab.hide_contact(initiator_index, target_index)
    log.emit(
        "lookup.candidate_stopped",
        victim=victim.node_id.hex(),
        victim_index=victim_index,
        already_stopped=already_stopped,
        initiator=initiator.node_id.hex(),
        target=target.node_id.hex(),
        target_hidden=initiator.table.get(target.node_id) is None,
    )

    started = time.perf_counter()
    result = await initiator.lookup.run(target.node_id)
    latency = time.perf_counter() - started
    found = target.node_id in result.contact_ids
    excluded = victim.node_id not in result.contact_ids
    used_intermediate = bool(result.steps and result.steps[0].queried)
    log.emit(
        "lookup.recovered",
        found=found,
        victim_excluded=excluded,
        iterations=result.iterations,
        rpc=result.rpc_count,
        unreachable=result.unreachable,
        latency_s=round(latency, 6),
        steps=[step.to_dict() for step in result.steps],
    )
    return _check(
        "lookup_candidate_failure",
        found and excluded and used_intermediate,
        target_found=found,
        stopped_candidate_excluded=excluded,
        unreachable_excluded=result.unreachable,
        iterations=result.iterations,
        rpc_count=result.rpc_count,
        latency_s=round(latency, 6),
    )


async def scenario_relay_failure(lab: Any, log: EventLog, *, n: int) -> dict[str, Any]:
    """Отказ ретранслятора: новый маршрут, доставка, исправные узлы сохранены."""
    source = lab.node(0)
    target = lab.node(n - 1)
    tunnel = await source.build_tunnel(target.node_id)
    log.emit(
        "relay.tunnel_built",
        tunnel_id=tunnel.tunnel_id.hex(),
        hops=tunnel.hops(source.node_id),
        relays=[relay.node_id.hex() for relay in tunnel.relays],
        hops_budget=tunnel.hops_budget,
        ttl_left_s=round(tunnel.expires_at - time.time(), 3),
    )
    if len(tunnel.relays) < 2:
        return _check("relay_failure", False, reason="нужно не менее двух ретрансляторов")

    # Останавливается второй ретранслятор: первый исправен и не должен быть
    # исключён только потому, что ошибка возникла где-то в цепочке.
    active_relays = [
        relay
        for relay in tunnel.relays
        if any(lab.node(index).node_id == relay.node_id for index in lab.active)
    ]
    if len(active_relays) < 2:
        return _check(
            "relay_failure",
            False,
            reason="меньше двух живых ретрансляторов в маршруте",
            relays=[relay.short_id for relay in tunnel.relays],
        )
    victim = active_relays[1]
    survivor = active_relays[0]
    victim_index = next(
        index
        for index in sorted(lab.active)
        if lab.node(index).node_id == victim.node_id
    )
    await lab.stop_node(victim_index)
    log.emit(
        "relay.stopped",
        victim=victim.node_id.hex(),
        position=2,
        survivor=survivor.node_id.hex(),
    )

    diagnosis = await source.tunnels.diagnose(tunnel)
    log.emit("relay.diagnosis", diagnosis=diagnosis)
    dead = [
        item
        for item in diagnosis
        if not item["alive"] and not item["is_destination"]
    ]
    survivor_alive = next(
        (item["alive"] for item in diagnosis if item["short_id"] == survivor.short_id),
        False,
    )

    started = time.perf_counter()
    try:
        record = await source.send_message(target.node_id, "сообщение после отказа")
        status = record.status
        hops = record.hops
        tunnel_id = record.tunnel_id
        error = None
    except Exception as e:
        status = "failed"
        hops = []
        tunnel_id = None
        error = f"{type(e).__name__}: {e}"
    latency = time.perf_counter() - started
    log.emit(
        "relay.recovered",
        status=status,
        hops=hops,
        tunnel_id=tunnel_id,
        rebuilds=source.tunnels.rebuilds,
        latency_s=round(latency, 6),
        error=error,
    )
    delivered = status == "delivered"
    new_route = bool(hops) and victim.short_id not in hops
    reason = ""
    if not delivered:
        reason = error or "сообщение не доставлено"
    return _check(
        "relay_failure",
        delivered and new_route and bool(dead) and survivor_alive,
        reason=reason,
        delivered=delivered,
        failed_relay_detected=[item["short_id"] for item in dead],
        survivor_relay_alive=survivor_alive,
        new_route=hops,
        victim_absent_from_route=victim.short_id not in hops,
        rebuilds=source.tunnels.rebuilds,
        latency_s=round(latency, 6),
        error=error,
    )


async def run_scenario(out_dir: Path, *, nodes: int, scheme: str = "star") -> dict[str, Any]:
    """Выполнить сценарий целиком и вернуть отчёт с результатами проверок."""
    from tests.lab import LabParams, make_lab

    # Предусловие стенда: два узла останавливаются в первых двух сценариях,
    # поэтому для третьего нужно не меньше семи узлов (источник, получатель,
    # два живых ретранслятора и запас на уже остановленные).
    if nodes < 7:
        raise ValueError(
            "сценарий требует не менее 7 узлов: два отказа происходят до проверки "
            f"ретранслятора, получено {nodes}"
        )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log = EventLog(out_dir / "events.jsonl")
    work_root = out_dir / ".work"
    work_root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="scenario-failures-", dir=work_root))
    manifest = {
        "scenario": "failures",
        "started_at": time.time(),
        "nodes": nodes,
        "scheme": scheme,
        "security_mode": "tls13",
        "python": sys.version,
    }
    lab = make_lab(
        tmp,
        LabParams(
            n=nodes,
            security_mode="tls13",
            scheme=scheme,
            request_timeout=1.0,
            connect_timeout=1.0,
            tunnel_build_timeout=5.0,
            tunnel_data_timeout=2.0,
            tunnel_health_interval=0.5,
        ),
    )
    checks: list[dict[str, Any]] = []
    try:
        await lab.start()
        manifest["contacts"] = lab.table_sizes()
        log.emit("lab.started", contacts=lab.table_sizes())
        checks.append(await scenario_holder_failure(lab, log, n=nodes))
        checks.append(await scenario_lookup_candidate_failure(lab, log, n=nodes))
        checks.append(await scenario_relay_failure(lab, log, n=nodes))
    finally:
        await lab.stop()
        shutil.rmtree(work_root, ignore_errors=True)
        log.emit("lab.stopped")
        log.close()

    report = {
        "manifest": manifest,
        "checks": checks,
        "all_passed": all(item["passed"] for item in checks),
        "events_file": str(log.path),
        "events_count": log.count,
        "finished_at": time.time(),
    }
    (out_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, default=7, help="число узлов стенда")
    parser.add_argument("--scheme", default="star", choices=["star", "ring"])
    parser.add_argument(
        "--out", type=Path, default=ROOT / "artifacts" / "scenario-failures"
    )
    args = parser.parse_args(argv)

    report = asyncio.run(run_scenario(args.out, nodes=args.nodes, scheme=args.scheme))
    print(f"узлов: {report['manifest']['nodes']}, схема: {report['manifest']['scheme']}")
    for item in report["checks"]:
        mark = "ПРОЙДЕНО" if item["passed"] else "НЕ ПРОЙДЕНО"
        print(f"  [{mark}] {item['check']}")
        details = item["details"]
        if item["check"] == "holder_failure":
            print(
                f"      запись найдена: {details['record_found']}, "
                f"подпись валидна: {details['signature_valid']}, "
                f"хранителей было: {details['replication_holders']}, "
                f"осталось: {details['remaining_holders']}"
            )
        elif item["check"] == "lookup_candidate_failure":
            print(
                f"      цель найдена: {details['target_found']}, "
                f"остановленный исключён: {details['stopped_candidate_excluded']}, "
                f"итераций: {details['iterations']}, RPC: {details['rpc_count']}"
            )
        elif item["check"] == "relay_failure":
            print(
                f"      доставлено: {details['delivered']}, "
                f"недоступен: {details['failed_relay_detected']}, "
                f"новый маршрут: {' -> '.join(details['new_route'])}"
            )
    print(f"сырые события: {report['events_file']} ({report['events_count']} записей)")
    print("ИТОГ:", "все проверки пройдены" if report["all_passed"] else "ЕСТЬ ОТКАЗЫ")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
