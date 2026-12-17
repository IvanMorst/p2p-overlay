"""Проверки корректности поиска после замечаний по этапу 2.

Проверяется:

* тайм-аут не считается успешным завершением обхода ближайших: недоступный
  кандидат исключается из рабочего набора, и поиск продолжается через
  оставшихся;
* обучение контактам идёт одним путём и для входящего соединения, и для
  результата поиска;
* случайная цель refresh действительно попадает в запрошенный bucket;
* схема ``ring`` замыкается в кольцо.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from overlay.dht.routing import RoutingTable
from overlay.dht.xor import bucket_index, distance_key
from overlay.errors import RoutingError
from overlay.node import Node
from tests.lab import LabParams, make_lab


async def test_lookup_excludes_timed_out_candidate_and_continues(tmp_path: Path) -> None:
    """Недоступный ближайший кандидат исключается, поиск идёт через остальных."""
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="plain", alpha=1))
    await lab.start()
    try:
        initiator = lab.node(0)
        target = lab.node(5)
        # Недоступным делаем ближайшего к цели кандидата, но не саму цель.
        candidates = [
            contact
            for contact in initiator.table.all_contacts()
            if contact.node_id != target.node_id
        ]
        candidates.sort(key=lambda c: distance_key(target.node_id, c.node_id))
        assert candidates, "у инициатора нет контактов"
        closest = candidates[:1]
        dead_id = closest[0].node_id
        dead_index = next(i for i in lab.active if lab.node(i).node_id == dead_id)

        await lab.stop_node(dead_index)
        lab.hide_contact(0, 5)
        assert initiator.table.get(target.node_id) is None

        others = [
            contact
            for contact in initiator.table.all_contacts()
            if contact.node_id != dead_id
        ]
        result = await initiator.lookup.run(
            target.node_id, initial=[closest[0], *others]
        )

        # Недоступный узел исключён из рабочего набора и не попал в результат.
        assert result.unreachable >= 1
        assert dead_id not in result.contact_ids
        # Поиск не остановился на тайм-ауте, а дошёл до цели через остальных.
        assert target.node_id in result.contact_ids
        excluded = [short for step in result.steps for short in step.excluded]
        assert dead_id[:6].hex() in excluded
    finally:
        await lab.stop()


async def test_lookup_terminates_only_after_reachable_closest_queried(
    tmp_path: Path,
) -> None:
    """Завершение обхода требует, чтобы все k ближайших доступных были опрошены."""
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="plain", alpha=3, k=3))
    await lab.start()
    try:
        initiator = lab.node(1)
        target = lab.node(4)
        lab.hide_contact(1, 4)
        result = await initiator.lookup.run(target.node_id)
        assert result.converged
        queried: set[str] = set()
        for step in result.steps:
            queried.update(step.queried)
        for contact in result.contacts:
            assert contact.short_id in queried
    finally:
        await lab.stop()


async def test_lookup_uses_single_learning_path(tmp_path: Path) -> None:
    """Поиск и входящее соединение используют один и тот же метод узла."""
    lab = make_lab(tmp_path, LabParams(n=5, security_mode="plain"))
    await lab.start()
    try:
        initiator = lab.node(0)
        assert initiator.lookup._learner == initiator._learn

        learned: list[bytes] = []
        original = initiator._learn

        async def spy(contact):  # type: ignore[no-untyped-def]
            learned.append(contact.node_id)
            return await original(contact)

        initiator.lookup._learner = spy
        try:
            await initiator.lookup.run(lab.node(4).node_id)
        finally:
            initiator.lookup._learner = original
        assert learned, "поиск не прошёл через путь обучения узла"
    finally:
        await lab.stop()


def test_refresh_target_lands_exactly_in_requested_bucket(tmp_path: Path) -> None:
    """Случайная цель refresh попадает именно в запрошенный bucket."""
    lab = make_lab(tmp_path, LabParams(n=1, security_mode="plain"))
    node = Node(lab.config(0))
    for index in (0, 1, 2, 3, 7, 17, 100, 254, 255):
        target = node._random_target_in_bucket(index)
        assert bucket_index(node.node_id, target) == index, index
        assert len(target) == node.config.node_id_bytes


def test_refresh_target_rejects_invalid_bucket(tmp_path: Path) -> None:
    lab = make_lab(tmp_path, LabParams(n=1, security_mode="plain"))
    node = Node(lab.config(0))
    with pytest.raises(RoutingError):
        node._random_target_in_bucket(node.config.node_id_bits)
    with pytest.raises(RoutingError):
        node._random_target_in_bucket(-1)


def test_refresh_targets_cover_stale_and_empty_buckets(tmp_path: Path) -> None:
    lab = make_lab(tmp_path, LabParams(n=1, security_mode="plain"))
    node = Node(lab.config(0))
    targets = node._refresh_targets()
    assert targets, "refresh не выбрал ни одной цели"
    assert len(targets) <= 3
    assert len(set(targets)) == len(targets), "цели refresh повторяются"


def test_bucket_index_matches_routing_table_placement(tmp_path: Path) -> None:
    """Проверка попадания цели согласована с раскладкой таблицы."""
    lab = make_lab(tmp_path, LabParams(n=1, security_mode="plain"))
    node = Node(lab.config(0))
    table = RoutingTable(node.node_id, node.config.k_bucket_size)
    for index in (0, 4, 30, 90, 255):
        target = node._random_target_in_bucket(index)
        bucket = table.bucket_for(target)
        assert bucket is table.buckets[index]


async def test_ring_scheme_closes_the_ring(tmp_path: Path) -> None:
    """Схема ring замыкается: первый узел знает последний."""
    lab = make_lab(tmp_path, LabParams(n=5, security_mode="plain", scheme="ring"))
    await lab.start()
    try:
        assert lab.node(0).table.get(lab.node(4).node_id) is not None
        for index in range(1, lab.params.n):
            assert lab.node(index).table.get(lab.node(index - 1).node_id) is not None
        assert await lab.wait_tables(1, timeout=5.0)
    finally:
        await lab.stop()


async def test_ring_lookup_finds_target_through_ring(tmp_path: Path) -> None:
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="plain", scheme="ring"))
    await lab.start()
    try:
        initiator = lab.node(0)
        target = lab.node(4)
        lab.hide_contact(0, 4)
        result = await initiator.lookup.run(target.node_id)
        assert target.node_id in result.contact_ids
    finally:
        await lab.stop()
