"""Проверки политики актуальности и смысла подтверждений (замечания этапа 3).

Проверяется:

* кворум считается только по хранителям: локальная копия не даёт успеха;
* успех достигается при подтверждении от ``store_success_acks`` хранителей;
* более новая версия записи у другого хранителя не остаётся незамеченной,
  даже если у читателя есть локальная копия старой версии.
"""

from __future__ import annotations

from pathlib import Path

from overlay.dht.record import Address, NodeRecord, record_key_for_node
from tests.lab import LabParams, make_lab


async def test_local_copy_does_not_satisfy_holder_quorum(tmp_path: Path) -> None:
    """Одна удалённая реплика не даёт успеха, даже если локальная копия есть."""
    lab = make_lab(tmp_path, LabParams(n=2, security_mode="plain"))
    await lab.start()
    try:
        owner = lab.node(0)
        report = await owner.publish_self()

        assert report.local is True, "запись должна сохраниться локально"
        assert report.acks <= 1, "подтверждений хранителей больше, чем реплик"
        assert report.success is False, "кворум по хранителям не достигнут"
        assert "holder quorum" in report.reason
        assert report.replicas <= 1
    finally:
        await lab.stop()


async def test_holder_quorum_is_reached_with_enough_replicas(tmp_path: Path) -> None:
    """Успех приходит только от подтверждений хранителей."""
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="plain"))
    await lab.start()
    try:
        owner = lab.node(1)
        report = await owner.publish_self()

        assert report.success is True
        assert report.acks >= owner.config.store_success_acks
        assert report.replicas >= owner.config.store_success_acks
        assert report.reason == "ok"
        assert len(report.holders) == report.acks
        payload = report.to_dict()
        assert payload["acks"] == report.acks
        assert payload["local_stored"] is True
    finally:
        await lab.stop()


async def test_publish_reports_failed_holders_separately(tmp_path: Path) -> None:
    """Отказавшие хранители перечислены отдельно и не смешиваются с успешными."""
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="plain"))
    await lab.start()
    try:
        owner = lab.node(0)
        key = record_key_for_node(owner.node_id)
        record = owner.build_self_record()
        assert len(owner.table) >= 3, "таблица узла не сошлась"

        dead = lab.node(2)
        wait = 0.0
        stopped_index = 2
        await lab.stop_node(stopped_index)
        wait += 0.1
        assert wait < 1.0

        # Прямая проверка: недоступный хранитель не подтверждает запись.
        assert await owner._store_at(dead.peers.local_contact, key, record) is False

        report = await owner.put_record(record)

        # Подтверждения и отказы не пересекаются и покрывают все реплики.
        assert set(report.holders).isdisjoint(report.failed)
        assert report.acks == len(report.holders)
        assert report.replicas == report.acks + len(report.failed)
        assert dead.node_id.hex() not in report.holders
    finally:
        await lab.stop()


async def test_newer_version_wins_over_local_stale_copy(tmp_path: Path) -> None:
    """Читатель со старой локальной копией получает более новую версию."""
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="plain"))
    await lab.start()
    try:
        owner = lab.node(0)
        key = record_key_for_node(owner.node_id)
        older = owner.storage.get(key)
        assert older is not None

        newer = NodeRecord.create(
            owner.identity,
            [Address("127.0.0.1", owner.bound_port)],
            sequence_number=older.sequence_number + 7,
            ttl_seconds=owner.config.record_ttl_seconds,
        )
        # Новая версия размещается у хранителей сети.
        stored_any = False
        for index in sorted(lab.active):
            if index == 5:
                continue
            outcome = lab.node(index).storage.put(newer)
            stored_any = stored_any or outcome.accepted
        assert stored_any, "новая версия не принята ни одним хранителем"

        reader = lab.node(5)
        reader.storage.put(older)  # у читателя устаревшая копия
        assert reader.storage.get(key).sequence_number == older.sequence_number

        found = await reader.get_record(key)

        assert found is not None
        assert found.sequence_number == newer.sequence_number
        assert found.sequence_number > older.sequence_number
    finally:
        await lab.stop()


async def test_versions_seen_are_reported_in_lookup_trace(tmp_path: Path) -> None:
    """В трассе поиска видны версии, полученные от разных хранителей."""
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="plain"))
    await lab.start()
    try:
        owner = lab.node(0)
        key = record_key_for_node(owner.node_id)
        owner_record = owner.storage.get(key)
        assert owner_record is not None
        # Запись размещается у всех участников, чтобы проверялся именно учёт
        # версий в раунде, а не маршрутизация поиска.
        for index in sorted(lab.active):
            if index == 5:
                continue
            lab.node(index).storage.put(owner_record)

        reader = lab.node(5)
        reader.storage.delete(key)

        result = await reader.lookup.run(key, want_value=True)

        assert result.value is not None
        assert result.value_sequence >= 1
        assert result.versions_seen, "версии хранителей не записаны в трассу"
        sequences = [item["sequence_number"] for item in result.versions_seen]
        assert result.value_sequence == max(sequences)
        assert all(item["node_id"] for item in result.versions_seen)
    finally:
        await lab.stop()


async def test_get_record_falls_back_to_local_without_network(tmp_path: Path) -> None:
    """Без соседей запись всё равно читается из локальной копии."""
    lab = make_lab(tmp_path, LabParams(n=1, security_mode="plain"))
    await lab.start()
    try:
        owner = lab.node(0)
        await owner.publish_self()
        key = record_key_for_node(owner.node_id)
        found = await owner.get_record(key)
        assert found is not None
        assert found.node_id == owner.node_id
    finally:
        await lab.stop()
