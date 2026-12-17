"""Проверки восстановления и ограничений туннеля (замечания этапа 5).

Проверяется:

* время жизни (TTL) и бюджет переходов — разные ограничения и отклоняются
  разными сообщениями;
* неуспешная отправка попадает в локальную историю;
* размер сообщения проверяется и у получателя, включая длину в e2e-кадрировании;
* тайм-аут ожидания прикладного подтверждения имеет однозначный тип и попадает
  в обработчик повторной попытки;
* отказ первого и второго ретранслятора различается в журнале;
* исправный узел цепочки не исключается из-за ошибки в другом месте маршрута;
* веха E5-7: туннель из трёх ретрансляторов с журналом выбора.
"""

from __future__ import annotations

import asyncio
import ssl
import time
from pathlib import Path

import pytest

from overlay.errors import RemoteError, TimeoutExpired, TunnelError
from overlay.transport import codec
from overlay.transport.frame import MsgType
from overlay.tunnel.e2e import LENGTH_PREFIX, E2EChannel, E2ESession
from overlay.tunnel.manager import TunnelState
from overlay.tunnel.route import Route, RouteHop
from tests.lab import LabParams, make_lab


def _app_payload(source_id: bytes, text: str, message_id: bytes) -> dict[str, object]:
    return {
        "kind": "app_message",
        "message_id": message_id,
        "from": source_id,
        "text": text,
        "sent_at": 0.0,
    }


async def test_hop_budget_is_rejected_separately_from_ttl(tmp_path: Path) -> None:
    """Исчерпанный бюджет переходов отклоняется отдельным сообщением."""
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="tls13", request_timeout=1.0))
    await lab.start()
    try:
        source = lab.node(0)
        contacts = source.table.all_contacts()[:3]
        assert len(contacts) == 3, "нужно три кандидата для маршрута"
        route = Route(tuple(RouteHop.from_contact(contact) for contact in contacts))
        conn = await source.peers.dial(contacts[0])
        payload = codec.encode_payload(
            {
                "tunnel_id": b"\x11" * 16,
                "route": route.to_cbor(),
                "index": 0,
                "hops_left": 0,  # бюджет исчерпан, хотя время жизни велико
                "expires_at": time.time() + 300,
                "max_hops": 5,
            }
        )
        with pytest.raises(RemoteError) as excinfo:
            await conn.request(
                MsgType.TUNNEL_BUILD,
                payload=payload,
                timeout=3.0,
                expected_type=MsgType.TUNNEL_BUILD_OK,
            )
        assert "hop budget" in excinfo.value.detail
        assert excinfo.value.payload.get("failed_index") == 0
    finally:
        await lab.stop()


async def test_expired_tunnel_ttl_is_rejected(tmp_path: Path) -> None:
    """Истёкшее время жизни отклоняется отдельно от бюджета переходов."""
    lab = make_lab(tmp_path, LabParams(n=6, security_mode="tls13", request_timeout=1.0))
    await lab.start()
    try:
        source = lab.node(0)
        contacts = source.table.all_contacts()[:3]
        assert len(contacts) == 3
        route = Route(tuple(RouteHop.from_contact(contact) for contact in contacts))
        conn = await source.peers.dial(contacts[0])
        payload = codec.encode_payload(
            {
                "tunnel_id": b"\x22" * 16,
                "route": route.to_cbor(),
                "index": 0,
                "hops_left": 4,
                "expires_at": time.time() - 1,  # время жизни истекло
                "max_hops": 5,
            }
        )
        with pytest.raises(RemoteError) as excinfo:
            await conn.request(
                MsgType.TUNNEL_BUILD,
                payload=payload,
                timeout=3.0,
                expected_type=MsgType.TUNNEL_BUILD_OK,
            )
        assert "ttl expired" in excinfo.value.detail
    finally:
        await lab.stop()


async def test_tunnel_ttl_is_wall_clock_based(tmp_path: Path) -> None:
    """TTL туннеля истекает по времени и приводит к перестроению."""
    lab = make_lab(
        tmp_path,
        LabParams(
            n=5,
            security_mode="tls13",
            tunnel_ttl=2.0,
            tunnel_health_interval=0.3,
            request_timeout=1.0,
        ),
    )
    await lab.start()
    try:
        source, target = lab.node(0), lab.node(4)
        tunnel = await source.build_tunnel(target.node_id)
        assert tunnel.expires_at > time.time()
        assert tunnel.hops_budget >= source.config.tunnel_min_relays
        assert tunnel.expired is False

        await asyncio.sleep(2.3)
        assert tunnel.expired is True

        record = await source.send_message(target.node_id, "после истечения ttl")
        assert record.status == "delivered"
        assert source.tunnels.rebuilds >= 1
    finally:
        await lab.stop()


async def test_failed_send_is_recorded_in_history(tmp_path: Path) -> None:
    """Неуспешная отправка остаётся в истории с причиной."""
    lab = make_lab(tmp_path, LabParams(n=3, security_mode="tls13", request_timeout=1.0))
    await lab.start()
    try:
        source, target = lab.node(0), lab.node(2)
        with pytest.raises(TunnelError):
            await source.send_message(target.node_id, "нет ретрансляторов")

        failed = [
            item for item in source.messages.history() if item["status"] == "failed"
        ]
        assert failed, "неуспешная отправка не попала в историю"
        assert failed[0]["direction"] == "out"
        assert failed[0]["error"]
        assert failed[0]["latency_s"] is not None
        assert source.messages.stats()["failed"] >= 1
    finally:
        await lab.stop()


async def test_receiver_rejects_oversized_message(tmp_path: Path) -> None:
    """Получатель проверяет размер сообщения сам."""
    lab = make_lab(tmp_path, LabParams(n=5, security_mode="tls13", request_timeout=1.0))
    await lab.start()
    try:
        source, target = lab.node(0), lab.node(4)
        tunnel = await source.build_tunnel(target.node_id)
        oversized = "Ы" * 5000  # около 10 000 байт против лимита 8192
        assert len(oversized.encode()) > target.config.max_message_bytes

        reply = await source.tunnels.request(
            tunnel, _app_payload(source.node_id, oversized, b"\x44" * 16), timeout=3.0
        )

        assert reply["status"] == "rejected"
        assert target.messages.rejected >= 1
        assert not [
            item for item in target.messages.history() if item["direction"] == "in"
        ]
    finally:
        await lab.stop()


def test_e2e_receiver_rejects_oversized_frame_length() -> None:
    """Получатель не доверяет длине, объявленной отправителем."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    channel = E2EChannel(context, server_side=True)

    async def sender(data: bytes) -> None:
        return None

    session = E2ESession(channel, sender, node_id_bits=256)
    session._buffer.extend((session.max_frame_bytes + 1).to_bytes(LENGTH_PREFIX, "big"))
    with pytest.raises(TunnelError):
        session._drain_buffer()
    assert session.rejected_frames == 1


async def test_application_ack_timeout_reaches_retry_handler(tmp_path: Path) -> None:
    """Тайм-аут прикладного ACK имеет тип TimeoutExpired и запускает повтор."""
    lab = make_lab(
        tmp_path,
        LabParams(
            n=5,
            security_mode="tls13",
            request_timeout=1.0,
            tunnel_data_timeout=0.4,
            tunnel_build_timeout=3.0,
        ),
    )
    await lab.start()
    try:
        source, target = lab.node(0), lab.node(4)
        tunnel = await source.build_tunnel(target.node_id)
        # Получатель перестаёт подтверждать прикладные сообщения.
        target.tunnels.on_app_message = None

        with pytest.raises(TimeoutExpired) as excinfo:
            await source.tunnels.request(
                tunnel, _app_payload(source.node_id, "нет acк", b"\x33" * 16), timeout=0.4
            )
        assert type(excinfo.value) is TimeoutExpired
        assert "application ack" in str(excinfo.value)

        with pytest.raises(TunnelError) as final:
            await source.send_message(target.node_id, "нет подтверждения")
        assert "delivery failed after retries" in str(final.value)

        assert source.tunnels.rebuilds >= 1, "повторная попытка не выполнялась"
        stats = source.messages.stats()
        assert stats["failed"] >= 1
        failed = [item for item in source.messages.history() if item["status"] == "failed"]
        assert "delivery failed after retries" in (failed[-1]["error"] or "")
    finally:
        await lab.stop()


async def test_first_relay_failure_is_reported_separately(tmp_path: Path) -> None:
    """Отказ первого ретранслятора виден отдельно, исправные узлы не отброшены."""
    lab = make_lab(tmp_path, LabParams(n=5, security_mode="tls13", request_timeout=1.0))
    await lab.start()
    try:
        source, target = lab.node(0), lab.node(4)
        tunnel = await source.build_tunnel(target.node_id)
        first, _second = tunnel.relays[0], tunnel.relays[1]
        index = next(i for i in lab.active if lab.node(i).node_id == first.node_id)
        await lab.stop_node(index)

        diagnosis = await source.tunnels.diagnose(tunnel)
        assert [item["position"] for item in diagnosis] == [1, 2, 3]
        assert diagnosis[0]["alive"] is False, "первый ретранслятор недоступен"
        assert diagnosis[1]["alive"] is True, "второй ретранслятор исправен"
        assert diagnosis[2]["is_destination"] is True
        assert diagnosis[2]["alive"] is True, "получатель исправен"

        record = await source.send_message(target.node_id, "обход первого ретранслятора")

        assert record.status == "delivered"
        assert first.short_id not in record.hops
        assert tunnel.failures, "отказ не записан в журнал туннеля"
        assert "недоступен" in str(tunnel.failures[0]["relays"][0]["alive"]) or (
            tunnel.failures[0]["relays"][0]["alive"] is False
        )
    finally:
        await lab.stop()


async def test_second_relay_failure_is_reported_separately(tmp_path: Path) -> None:
    """Отказ второго ретранслятора отличается от отказа первого."""
    lab = make_lab(tmp_path, LabParams(n=5, security_mode="tls13", request_timeout=1.0))
    await lab.start()
    try:
        source, target = lab.node(0), lab.node(4)
        tunnel = await source.build_tunnel(target.node_id)
        first, second = tunnel.relays[0], tunnel.relays[1]
        index = next(i for i in lab.active if lab.node(i).node_id == second.node_id)
        await lab.stop_node(index)

        diagnosis = await source.tunnels.diagnose(tunnel)
        assert diagnosis[0]["alive"] is True, "первый ретранслятор исправен"
        assert diagnosis[1]["alive"] is False, "второй ретранслятор недоступен"
        assert diagnosis[2]["alive"] is True

        record = await source.send_message(target.node_id, "обход второго ретранслятора")

        assert record.status == "delivered"
        assert second.short_id not in record.hops
        assert first.short_id in [
            item["short_id"] for item in diagnosis if item["alive"]
        ]
    finally:
        await lab.stop()


async def test_three_relay_tunnel_with_selection_log(tmp_path: Path) -> None:
    """Веха E5-7: туннель из трёх ретрансляторов и короткий журнал выбора."""
    lab = make_lab(
        tmp_path,
        LabParams(
            n=6,
            security_mode="tls13",
            tunnel_min_relays=3,
            tunnel_max_relays=3,
            request_timeout=1.0,
        ),
    )
    await lab.start()
    try:
        source, target = lab.node(0), lab.node(5)
        tunnel = await source.build_tunnel(target.node_id)

        assert len(tunnel.relays) == 3
        assert len(tunnel.hops(source.node_id)) == 5
        assert len({relay.node_id for relay in tunnel.relays}) == 3

        assert tunnel.selection_log, "журнал выбора ретрансляторов пуст"
        reasons = {item["reason"] for item in tunnel.selection_log}
        assert any("получатель" in reason for reason in reasons)
        assert any("выбран" == reason for reason in reasons)
        assert all("node_id" in item and "selected" in item for item in tunnel.selection_log)

        record = await source.send_message(target.node_id, "через три ретранслятора")
        assert record.status == "delivered"
        assert len(record.hops) == 5
        payload = tunnel.to_dict(source.node_id)
        assert payload["hops_budget"] == 4
        assert payload["selection_log"]
    finally:
        await lab.stop()


async def test_health_probe_keeps_tunnel_active(tmp_path: Path) -> None:
    """Штатный туннель остаётся активным при периодических пробах."""
    lab = make_lab(
        tmp_path,
        LabParams(
            n=5,
            security_mode="tls13",
            tunnel_health_interval=0.3,
            request_timeout=1.0,
        ),
    )
    await lab.start()
    try:
        source, target = lab.node(0), lab.node(4)
        tunnel = await source.build_tunnel(target.node_id)
        await asyncio.sleep(1.0)
        assert tunnel.state in {TunnelState.ACTIVE, TunnelState.DEGRADED}
        record = await source.send_message(target.node_id, "после health")
        assert record.status == "delivered"
    finally:
        await lab.stop()
