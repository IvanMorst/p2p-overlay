"""Экспериментальный прогон по разделу 15 ТЗ.

Один запуск выполняет полный набор сценариев и сохраняет **сырые** данные:

* холодная сходимость — не менее 5 независимых запусков на конфигурацию;
* контрольные поиски ``FIND_NODE`` — не менее 30 на конфигурацию, цель
  отсутствует в таблице инициатора до начала поиска;
* ``STORE``/``FIND_VALUE`` с репликацией и отказом хранителя — не менее 5
  инъекций;
* построение туннеля и передача сообщений — не менее 30 наблюдений;
* отказ активного ретранслятора и восстановление — не менее 5 инъекций;
* сравнение bootstrap-схем при неизменных остальных факторах.

Результаты: ``raw/*.jsonl`` (по одному событию на строку), ``raw/*.csv``,
``manifest.json`` с версией кода, конфигурацией, seed и временной базой.
Обработка и графики — отдельным скриптом ``tools/analyze_results.py``.

Запуск::

    python tools/run_experiment.py --nodes 13 --schemes star ring
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


@dataclass(slots=True)
class ExperimentConfig:
    """Факторы и фиксированные условия эксперимента."""

    nodes: int = 13
    schemes: list[str] = field(default_factory=lambda: ["star", "ring"])
    k: int = 3
    alpha: int = 3
    replication_factor: int = 3
    store_success_acks: int = 2
    relays: int = 2
    record_ttl_seconds: int = 180
    refresh_interval_seconds: int = 60
    request_timeout: float = 2.0
    connect_timeout: float = 2.0
    seed: int = 1
    convergence_runs: int = 5
    lookups: int = 30
    holder_failures: int = 5
    relay_failures: int = 5
    messages: int = 30
    convergence_threshold: float = 0.95
    convergence_tolerance: float = 0.10

    def to_manifest(self) -> dict[str, Any]:
        data = asdict(self)
        data["schemes"] = list(self.schemes)
        return data


class RawSink:
    """Пишет сырые наблюдения в JSONL и накапливает строки для CSV."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self._handles: dict[str, Any] = {}
        self._rows: dict[str, list[dict[str, Any]]] = {}

    def write(self, stream: str, **fields: Any) -> None:
        record = {"ts": round(time.time(), 6), **fields}
        handle = self._handles.get(stream)
        if handle is None:
            handle = (self.directory / f"{stream}.jsonl").open("a", encoding="utf-8")
            self._handles[stream] = handle
        handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        handle.flush()
        self._rows.setdefault(stream, []).append(record)

    def close(self) -> None:
        for handle in self._handles.values():
            handle.close()
        self._handles.clear()
        for stream, rows in self._rows.items():
            self._write_csv(stream, rows)

    def _write_csv(self, stream: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        columns: list[str] = []
        for row in rows:
            for key in row:
                if key not in columns:
                    columns.append(key)
        import csv

        target = self.directory / f"{stream}.csv"
        with target.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({key: _flat(row.get(key)) for key in columns})


def _flat(value: Any) -> Any:
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return value


def _git_revision() -> dict[str, str]:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
    except OSError:
        return {"commit": "unknown", "dirty": "unknown"}
    return {"commit": commit or "unknown", "dirty": "yes" if dirty else "no"}


def _params(config: ExperimentConfig, scheme: str) -> Any:
    from tests.lab import LabParams

    return LabParams(
        n=config.nodes,
        k=config.k,
        alpha=config.alpha,
        replication_factor=config.replication_factor,
        scheme=scheme,
        security_mode="tls13",
        request_timeout=config.request_timeout,
        connect_timeout=config.connect_timeout,
        record_ttl_seconds=config.record_ttl_seconds,
        refresh_interval_seconds=config.refresh_interval_seconds,
        tunnel_min_relays=config.relays,
        tunnel_max_relays=config.relays,
        tunnel_build_timeout=6.0,
        tunnel_data_timeout=2.0,
        tunnel_health_interval=1.0,
    )


async def _fresh_lab(config: ExperimentConfig, scheme: str, work_root: Path) -> Any:
    """Поднять стенд во временном каталоге внутри результатов прогона.

    Каталог создаётся рядом с артефактами, а не в системном TEMP: иначе при
    перенаправленном TEMP он попадал бы в рабочую директорию репозитория.
    """
    from tests.lab import make_lab

    work_root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f"exp-{scheme}-", dir=work_root))
    lab = make_lab(tmp, _params(config, scheme))
    await lab.start()
    return lab


async def _close_lab(lab: Any) -> None:
    """Остановить стенд и убрать его рабочий каталог."""
    from shutil import rmtree

    tmp = getattr(lab, "tmp", None)
    await lab.stop()
    if tmp is not None:
        rmtree(tmp, ignore_errors=True)


def _within(current: list[int], previous: list[int], tolerance: float) -> bool:
    if len(current) != len(previous) or not previous:
        return False
    total_current = sum(current)
    total_previous = sum(previous)
    if total_previous == 0:
        return total_current == 0
    return abs(total_current - total_previous) / total_previous <= tolerance


async def measure_convergence(
    lab: Any, config: ExperimentConfig, *, per_round: int = 6, timeout: float = 90.0
) -> dict[str, Any]:
    """Измерить время холодной сходимости по критерию раздела 15.1 ТЗ."""
    started = time.perf_counter()
    previous_sizes: list[int] | None = None
    consecutive = 0
    rounds: list[dict[str, Any]] = []
    while time.perf_counter() - started < timeout:
        pairs = lab._pairs(per_round)
        successes = 0
        for initiator, target in pairs:
            lab.hide_contact(initiator, target)
            result = await lab.nodes[initiator].lookup_node(lab.nodes[target].node_id)
            if lab.nodes[target].node_id in result.contact_ids:
                successes += 1
        rate = successes / len(pairs) if pairs else 0.0
        sizes = lab.table_sizes()
        stable = previous_sizes is not None and _within(
            sizes, previous_sizes, config.convergence_tolerance
        )
        previous_sizes = sizes
        rounds.append({"rate": round(rate, 4), "sizes": sizes, "stable": stable})
        if rate >= config.convergence_threshold and stable:
            consecutive += 1
            if consecutive >= 2:
                break
        else:
            consecutive = 0
        await asyncio.sleep(0.05)
    return {
        "duration_s": round(time.perf_counter() - started, 6),
        "rounds": len(rounds),
        "final_rate": rounds[-1]["rate"] if rounds else 0.0,
        "converged": consecutive >= 2,
        "history": rounds,
    }


def nondegeneracy_report(lab: Any) -> dict[str, Any]:
    """Признаки невырожденности DHT (раздел 6 ТЗ)."""
    nodes = lab.live_nodes()
    count = len(nodes)
    sizes = [len(node.table) for node in nodes]
    below = sum(1 for size in sizes if size < count - 1)
    return {
        "n": count,
        "contacts": sizes,
        "max_contacts": max(sizes) if sizes else 0,
        "nodes_below_n_minus_1": below,
        "share_below_n_minus_1": round(below / count, 4) if count else 0.0,
        "full_catalog_present": False,
        "buckets": {
            node.node_id.hex()[:12]: node.table.bucket_table() for node in nodes
        },
    }


async def run_lookup_series(
    lab: Any,
    sink: RawSink,
    config: ExperimentConfig,
    *,
    run_id: str,
    scheme: str,
    count: int,
) -> dict[str, Any]:
    """Серия контрольных поисков с целью, отсутствующей у инициатора."""
    live = sorted(lab.active)
    if len(live) < 3:
        return {"performed": 0, "success": 0, "with_intermediate": 0}
    performed = success = with_intermediate = 0
    for step in range(count):
        initiator_index = live[step % len(live)]
        target_index = live[(step * 3 + 1) % len(live)]
        if initiator_index == target_index:
            target_index = live[(live.index(initiator_index) + 1) % len(live)]
        initiator = lab.nodes[initiator_index]
        target = lab.nodes[target_index]
        present_before_hide = initiator.table.get(target.node_id) is not None
        lab.hide_contact(initiator_index, target_index)
        # Критерий раздела 6 ТЗ: цель отсутствует в таблице инициатора до
        # начала поиска. Проверяется именно это состояние.
        absent_at_start = initiator.table.get(target.node_id) is None
        result = await initiator.lookup_node(target.node_id)
        found = target.node_id in result.contact_ids
        used_intermediate = bool(result.steps and result.steps[0].queried)
        performed += 1
        success += int(found)
        with_intermediate += int(used_intermediate)
        sink.write(
            "lookup",
            run_id=run_id,
            scheme=scheme,
            index=step,
            initiator=initiator.node_id.hex()[:12],
            target=target.node_id.hex()[:12],
            target_present_before_hide=present_before_hide,
            target_absent_at_start=absent_at_start,
            found=found,
            used_intermediate=used_intermediate,
            iterations=result.iterations,
            rpc_count=result.rpc_count,
            timeouts=result.timeouts,
            errors=result.errors,
            unreachable=result.unreachable,
            duration_s=round(result.duration_s, 6),
        )
    return {
        "performed": performed,
        "success": success,
        "with_intermediate": with_intermediate,
        "success_rate": round(success / performed, 4) if performed else 0.0,
    }


async def run_holder_failure(
    config: ExperimentConfig,
    sink: RawSink,
    *,
    run_id: str,
    scheme: str,
    index: int,
    work_root: Path,
) -> None:
    """Инъекция отказа хранителя с проверкой чтения записи."""
    lab = await _fresh_lab(config, scheme, work_root)
    try:
        owner = lab.node(0)
        report = await owner.publish_self()
        key = owner.storage.records()[0].record_key if owner.storage.records() else None
        if key is None:
            sink.write("storage", run_id=run_id, scheme=scheme, index=index, success=False,
                       reason="нет опубликованной записи")
            return
        holders = [
            node_index
            for node_index in sorted(lab.active)
            if lab.node(node_index).storage.get(key) is not None
        ]
        readers = [node_index for node_index in sorted(lab.active) if node_index not in holders]
        if not readers:
            sink.write("storage", run_id=run_id, scheme=scheme, index=index, success=False,
                       reason="нет узла без локальной копии")
            return
        reader_index = readers[0]
        reader = lab.node(reader_index)
        reader.storage.delete(key)
        victim = next((i for i in holders if i != 0 and i != reader_index), None)
        if victim is None:
            sink.write("storage", run_id=run_id, scheme=scheme, index=index, success=False,
                       reason="нет отдельного хранителя для остановки")
            return
        await lab.stop_node(victim)
        started = time.perf_counter()
        record = await reader.get_record(key)
        latency = time.perf_counter() - started
        valid = False
        if record is not None:
            from overlay.dht.record import validate_record

            try:
                validate_record(record, reader.config)
                valid = True
            except Exception:
                valid = False
        sink.write(
            "storage",
            run_id=run_id,
            scheme=scheme,
            index=index,
            key=key.hex()[:12],
            publish_acks=report.acks,
            replicas=report.replicas,
            publish_success=report.success,
            holders_before=len(holders),
            stopped_holder=lab.nodes[victim].node_id.hex()[:12],
            read_after_failure=record is not None,
            record_valid=valid,
            latency_s=round(latency, 6),
            success=record is not None and valid,
        )
    finally:
        await _close_lab(lab)


async def run_relay_failure(
    config: ExperimentConfig,
    sink: RawSink,
    *,
    run_id: str,
    scheme: str,
    index: int,
    work_root: Path,
) -> None:
    """Инъекция отказа ретранслятора с проверкой восстановления доставки."""
    lab = await _fresh_lab(config, scheme, work_root)
    try:
        source = lab.node(0)
        target = lab.node(config.nodes - 1)
        build_started = time.perf_counter()
        tunnel = await source.build_tunnel(target.node_id)
        build_duration = time.perf_counter() - build_started
        active_relays = [
            relay
            for relay in tunnel.relays
            if any(lab.node(i).node_id == relay.node_id for i in lab.active)
        ]
        if len(active_relays) < 2:
            sink.write("tunnel", run_id=run_id, scheme=scheme, index=index, success=False,
                       reason="меньше двух живых ретрансляторов")
            return
        victim = active_relays[-1]
        victim_index = next(
            i for i in sorted(lab.active) if lab.node(i).node_id == victim.node_id
        )
        await lab.stop_node(victim_index)

        started = time.perf_counter()
        try:
            record = await source.send_message(target.node_id, "восстановление доставки")
            status = record.status
            latency = record.latency_s or 0.0
            hops = record.hops
        except Exception as e:
            status = f"failed: {type(e).__name__}"
            latency = 0.0
            hops = []
            sink.write(
                "tunnel",
                run_id=run_id,
                scheme=scheme,
                index=index,
                tunnel_id=tunnel.tunnel_id.hex()[:12],
                relays=len(tunnel.relays),
                hops=tunnel.hops(source.node_id),
                stopped_relay=victim.short_id,
                delivered=False,
                error=str(e),
                success=False,
            )
            return
        recovery_s = time.perf_counter() - started
        sink.write(
            "tunnel",
            run_id=run_id,
            scheme=scheme,
            index=index,
            tunnel_id=tunnel.tunnel_id.hex()[:12],
            relays=len(tunnel.relays),
            hops=tunnel.hops(source.node_id),
            stopped_relay=victim.short_id,
            new_hops=hops,
            victim_absent=victim.short_id not in hops,
            delivered=status == "delivered",
            message_latency_s=round(latency, 6),
            recovery_s=round(recovery_s, 6),
            rebuilds=source.tunnels.rebuilds,
            build_duration_s=round(build_duration, 6),
            success=status == "delivered" and victim.short_id not in hops,
        )
    finally:
        await _close_lab(lab)


async def run_message_series(
    config: ExperimentConfig,
    sink: RawSink,
    *,
    run_id: str,
    scheme: str,
    count: int,
    work_root: Path,
) -> None:
    """Серия передач сообщений по установленной сессии."""
    lab = await _fresh_lab(config, scheme, work_root)
    try:
        source = lab.node(0)
        target = lab.node(config.nodes - 1)
        build_started = time.perf_counter()
        tunnel = await source.build_tunnel(target.node_id)
        build_duration = time.perf_counter() - build_started
        sink.write(
            "messages",
            run_id=run_id,
            scheme=scheme,
            index=-1,
            kind="tunnel_build",
            tunnel_id=tunnel.tunnel_id.hex()[:12],
            relays=len(tunnel.relays),
            hops=tunnel.hops(source.node_id),
            build_duration_s=round(build_duration, 6),
            hops_budget=tunnel.hops_budget,
        )
        for step in range(count):
            record = await source.send_message(target.node_id, f"сообщение {step}")
            sink.write(
                "messages",
                run_id=run_id,
                scheme=scheme,
                index=step,
                kind="message",
                message_id=record.message_id.hex()[:12],
                status=record.status,
                latency_s=record.latency_s,
                hops=record.hops,
                relays=len(tunnel.relays),
                attempts=record.attempts,
            )
    finally:
        await _close_lab(lab)


async def run_configuration(
    config: ExperimentConfig, sink: RawSink, scheme: str, work_root: Path
) -> dict[str, Any]:
    """Полный набор измерений для одной bootstrap-схемы."""
    summary: dict[str, Any] = {"scheme": scheme, "convergence": [], "lookups": {}}
    lookups_per_run = max(1, config.lookups // max(1, config.convergence_runs))
    lookup_totals = {"performed": 0, "success": 0, "with_intermediate": 0}
    worst_share = 1.0
    best_max_contacts = 0

    for run_index in range(config.convergence_runs):
        run_id = f"{scheme}-conv{run_index}"
        lab = await _fresh_lab(config, scheme, work_root)
        try:
            convergence = await measure_convergence(lab, config)
            nondegeneracy = nondegeneracy_report(lab)
            sink.write(
                "convergence",
                run_id=run_id,
                scheme=scheme,
                run_index=run_index,
                seed=config.seed + run_index,
                duration_s=convergence["duration_s"],
                rounds=convergence["rounds"],
                final_rate=convergence["final_rate"],
                converged=convergence["converged"],
                contacts=nondegeneracy["contacts"],
                max_contacts=nondegeneracy["max_contacts"],
                share_below_n_minus_1=nondegeneracy["share_below_n_minus_1"],
            )
            lookups = await run_lookup_series(
                lab,
                sink,
                config,
                run_id=run_id,
                scheme=scheme,
                count=lookups_per_run,
            )
            summary["convergence"].append(convergence["duration_s"])
            for key in lookup_totals:
                lookup_totals[key] += int(lookups.get(key, 0))
            lookup_totals["success_rate"] = round(
                lookup_totals["success"] / max(1, lookup_totals["performed"]), 4
            )
            summary["lookups"] = dict(lookup_totals)
            worst_share = min(worst_share, float(nondegeneracy["share_below_n_minus_1"]))
            best_max_contacts = max(best_max_contacts, int(nondegeneracy["max_contacts"]))
            # Агрегат по всем прогонам сходимости, а не по последнему: иначе
            # manifest.json расходится с analysis/summary.md.
            summary["nondegeneracy"] = {
                "runs": run_index + 1,
                "max_contacts_worst": best_max_contacts,
                "worst_share_below_n_minus_1": round(worst_share, 4),
                "criterion_met": worst_share >= 0.8,
                "buckets_file": f"buckets-{scheme}-run{run_index}.json",
            }
            (Path(sink.directory) / f"buckets-{scheme}-run{run_index}.json").write_text(
                json.dumps(nondegeneracy["buckets"], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        finally:
            await _close_lab(lab)

    for index in range(config.holder_failures):
        await run_holder_failure(
            config,
            sink,
            run_id=f"{scheme}-holder{index}",
            scheme=scheme,
            index=index,
            work_root=work_root,
        )

    for index in range(config.relay_failures):
        await run_relay_failure(
            config,
            sink,
            run_id=f"{scheme}-relay{index}",
            scheme=scheme,
            index=index,
            work_root=work_root,
        )

    await run_message_series(
        config,
        sink,
        run_id=f"{scheme}-messages",
        scheme=scheme,
        count=config.messages,
        work_root=work_root,
    )
    return summary


async def run_experiment(
    out_dir: Path, config: ExperimentConfig
) -> dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = RawSink(out_dir / "raw")
    manifest = {
        "started_at": time.time(),
        "time_base": "unix epoch, секунды; длительности в секундах",
        "config": config.to_manifest(),
        "code": _git_revision(),
        "platform": platform.platform(),
        "python": sys.version,
    }
    work_root = out_dir / ".work"
    summaries = []
    try:
        for scheme in config.schemes:
            summaries.append(await run_configuration(config, raw, scheme, work_root))
    finally:
        raw.close()
        shutil.rmtree(work_root, ignore_errors=True)
    manifest["finished_at"] = time.time()
    manifest["duration_s"] = round(manifest["finished_at"] - manifest["started_at"], 3)
    manifest["summaries"] = summaries
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, default=13)
    parser.add_argument("--schemes", nargs="+", default=["star", "ring"])
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--alpha", type=int, default=3)
    parser.add_argument("--relays", type=int, default=2)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--convergence-runs", type=int, default=5)
    parser.add_argument("--lookups", type=int, default=30)
    parser.add_argument("--holder-failures", type=int, default=5)
    parser.add_argument("--relay-failures", type=int, default=5)
    parser.add_argument("--messages", type=int, default=30)
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "experiment")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = ExperimentConfig(
        nodes=args.nodes,
        schemes=list(args.schemes),
        k=args.k,
        alpha=args.alpha,
        relays=args.relays,
        seed=args.seed,
        convergence_runs=args.convergence_runs,
        lookups=args.lookups,
        holder_failures=args.holder_failures,
        relay_failures=args.relay_failures,
        messages=args.messages,
    )
    manifest = asyncio.run(run_experiment(args.out, config))
    print(f"каталог: {args.out}")
    print(
        f"узлов: {config.nodes}, схемы: {', '.join(config.schemes)}, "
        f"прогонов сходимости: {config.convergence_runs}, "
        f"поисков: {config.lookups}, сообщений: {config.messages}"
    )
    print(f"длительность: {manifest['duration_s']} с")
    for summary in manifest["summaries"]:
        lookups = summary.get("lookups", {})
        print(
            f"  схема {summary['scheme']}: поисков {lookups.get('performed', 0)}, "
            f"успешных {lookups.get('success_rate', 0)}, "
            f"через промежуточный узел {lookups.get('with_intermediate', 0)}"
        )
    print("сырые данные:", args.out / "raw")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
