"""Проверки привязки сертификата к идентичности и подтверждающего дампа.

Замечания этапа 4:

* на входящем соединении сертификат участника должен связываться с
  identity из ``HELLO`` (симметрично исходящей стороне);
* способ проверки через прозрачный прокси принимается, но нужен
  подтверждающий дамп;
* дополнительно проверяются несовпадение TLS-ключа и ``HELLO`` на входе и
  повтор ``message_id`` в новом туннеле.
"""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

import pytest

from overlay.errors import HandshakeError, RemoteError
from overlay.transport import codec, connect
from overlay.transport.frame import MsgType
from tests.lab import Lab, LabParams, make_lab


@pytest.fixture
async def tls_lab(tmp_path: Path) -> Lab:
    stand = make_lab(tmp_path, LabParams(n=5, security_mode="tls13"))
    await stand.start()
    try:
        yield stand
    finally:
        await stand.stop()


async def _send_hello(conn: object, node_id: bytes, key: bytes) -> None:
    await conn.request(  # type: ignore[attr-defined]
        MsgType.HELLO,
        payload=codec.encode_payload(
            {
                "version": 1,
                "node_id": node_id,
                "key": key,
                "host": "127.0.0.1",
                "port": 1234,
            }
        ),
        timeout=3.0,
        expected_type=MsgType.HELLO_OK,
    )


async def test_inbound_hello_must_match_certificate_identity(tls_lab: Lab) -> None:
    """HELLO с чужим NodeID при своём сертификате отклоняется на входе."""
    server = tls_lab.node(0)
    attacker = tls_lab.node(1)
    victim = tls_lab.node(2)

    context = attacker.security.client_context()  # type: ignore[attr-defined]
    conn = await connect(
        "127.0.0.1", server.bound_port, ssl_context=context, timeout=3.0
    )
    try:
        with pytest.raises((RemoteError, HandshakeError, ConnectionError)) as excinfo:
            # Сертификат принадлежит attacker, а HELLO заявляет victim.
            await _send_hello(conn, victim.node_id, victim.identity.public_key_der)
        if isinstance(excinfo.value, RemoteError):
            assert excinfo.value.code == 0x08, "ожидался IDENTITY_MISMATCH"
    finally:
        await conn.close()

    # Узел продолжает корректно обслуживать честные соединения.
    assert await attacker.rpc.ping(server.peers.local_contact) is True


async def test_inbound_certificate_key_must_match_hello_key(tls_lab: Lab) -> None:
    """Ключ сертификата обязан совпадать с ключом из HELLO."""
    server = tls_lab.node(3)
    attacker = tls_lab.node(2)
    victim = tls_lab.node(4)

    context = attacker.security.client_context()  # type: ignore[attr-defined]
    conn = await connect(
        "127.0.0.1", server.bound_port, ssl_context=context, timeout=3.0
    )
    try:
        with pytest.raises((RemoteError, HandshakeError, ConnectionError)):
            # NodeID свой, а открытый ключ — чужой: связь ключа и NodeID рвётся.
            await _send_hello(conn, attacker.node_id, victim.identity.public_key_der)
    finally:
        await conn.close()
    assert await attacker.rpc.ping(server.peers.local_contact) is True


async def test_honest_handshake_binds_identity_on_both_sides(tls_lab: Lab) -> None:
    """Честное рукопожатие проходит и фиксирует привязку сертификата."""
    client = tls_lab.node(1)
    server = tls_lab.node(0)
    conn = await client.peers.dial(server.peers.local_contact)
    peer = client.security.peer_identity(conn)  # type: ignore[attr-defined]
    assert peer is not None
    assert peer.node_id == server.node_id
    assert peer.public_key_der == server.identity.public_key_der


async def test_same_message_id_in_new_tunnel_is_duplicate(tls_lab: Lab) -> None:
    """Повтор message_id в новом туннеле не создаёт второго прикладного действия."""
    source = tls_lab.node(0)
    target = tls_lab.node(4)
    message_id = b"\x5A" * 16

    first = await source.send_message(target.node_id, "первое", message_id=message_id)
    assert first.status == "delivered"
    first_tunnel = source.tunnels.get(bytes.fromhex(first.tunnel_id or ""))
    assert first_tunnel is not None
    await source.close_tunnel(first_tunnel.tunnel_id)
    assert source.tunnels.get(first_tunnel.tunnel_id) is None

    # Сообщение с тем же message_id уходит в заново построенном туннеле.
    second = await source.send_message(target.node_id, "повтор", message_id=message_id)

    assert second.status == "duplicate"
    assert second.tunnel_id != first.tunnel_id
    assert target.messages.duplicates == 1
    incoming = [
        item for item in target.messages.history() if item["direction"] == "in"
    ]
    assert len(incoming) == 1


async def test_probe_writes_verifiable_dump(tmp_path: Path) -> None:
    """Подтверждающий дамп сохраняется и проверяется автоматически."""
    from tools.tls_probe import run_probe

    results = await run_probe(tmp_path / "dump")
    checks = results["checks"]
    assert isinstance(checks, dict)

    assert checks["capture_written"] is True
    assert checks["has_marker_in_dump"] is False
    assert checks["has_probe_text_in_dump"] is False
    assert int(checks["application_records"]) > 0
    assert checks["first_record_is_handshake"] is True
    assert results["plaintext_found"] is False

    pcap = Path(str(results["pcap"]))
    assert pcap.exists()
    assert (tmp_path / "dump" / "report.json").exists()


async def test_tampered_handshake_record_is_rejected(tls_lab: Lab) -> None:
    """Изменение поля handshake (в том числе ephemeral key) ломает рукопожатие."""
    server = tls_lab.node(0)
    client = tls_lab.node(1)

    # Собираем настоящий ClientHello на перехвате.
    client.peers.forget(server.node_id)
    await asyncio.sleep(0)
    from tests.proxy import RecordingProxy

    proxy = RecordingProxy(target_host="127.0.0.1", target_port=server.bound_port)
    await proxy.start()
    try:
        conn = await client.peers.dial(
            type(client.peers.local_contact)(
                node_id=server.node_id,
                public_key_der=server.identity.public_key_der,
                host="127.0.0.1",
                port=proxy.port,
            )
        )
        await conn.close()
    finally:
        await proxy.stop()

    handshake = bytes(proxy.client_to_server)
    assert handshake, "не удалось перехватить рукопожатие"
    tampered = bytearray(handshake)
    # Портим последний байт ClientHello: содержимое рукопожатия изменено.
    tampered[len(handshake) - 1] ^= 0xFF

    reader, writer = await asyncio.open_connection("127.0.0.1", server.bound_port)
    try:
        writer.write(bytes(tampered))
        await writer.drain()
        try:
            response = await asyncio.wait_for(reader.read(4096), timeout=1.0)
        except (TimeoutError, asyncio.IncompleteReadError):
            response = b""
        # Сервер либо закрывает соединение, либо присылает alert (0x15),
        # но не продолжает рукопожатие.
        assert response == b"" or response[0] == 0x15, (
            f"сервер принял изменённое рукопожатие: {response[:1].hex()}"
        )
    finally:
        writer.close()
        with contextlib.suppress(Exception):
            await writer.wait_closed()

    # Узел продолжает обслуживать честные соединения.
    assert await client.rpc.ping(server.peers.local_contact) is True


async def test_tls_sessions_do_not_reuse_session_keys(tls_lab: Lab) -> None:
    """Новые соединения получают новые session_id (переподключение безопасно)."""
    client = tls_lab.node(1)
    server = tls_lab.node(0)

    client.peers.forget(server.node_id)
    await asyncio.sleep(0)
    first = await client.peers.dial(server.peers.local_contact)
    first_session = first.session_id
    await client.peers.close_peer(server.node_id)

    second = await client.peers.dial(server.peers.local_contact)
    assert second.session_id != first_session
    assert second.tls_version == "TLSv1.3"
