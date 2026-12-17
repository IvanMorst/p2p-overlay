"""Негативные тесты незавершённого кадра: диагностика и ограничение ожидания."""

from __future__ import annotations

import asyncio
import struct
import time

import pytest

from overlay.transport import codec, connect, serve
from overlay.transport.frame import (
    HEADER_SIZE,
    PROTOCOL_VERSION,
    Frame,
    FrameAssemblyTimeout,
    MsgType,
)
from overlay.transport.tcp import Connection, StreamDecoder


def _header_bytes(
    *,
    msg_type: int = int(MsgType.PING),
    payload_length: int = 0,
    request_id: bytes = b"\x11" * 16,
) -> bytes:
    return struct.pack(">BBH16sI", PROTOCOL_VERSION, msg_type, 0, request_id, payload_length)


def test_decoder_reports_partial_header() -> None:
    decoder = StreamDecoder()
    assert decoder.partial is None
    decoder.feed(_header_bytes()[:5])
    partial = decoder.partial
    assert partial is not None
    assert partial.expected is None
    assert partial.received == 5
    assert "stage=header" in partial.describe()
    assert "missing" not in partial.describe()


def test_decoder_reports_partial_payload() -> None:
    decoder = StreamDecoder()
    decoder.feed(_header_bytes(payload_length=100) + b"abc")
    partial = decoder.partial
    assert partial is not None
    assert partial.expected == HEADER_SIZE + 100
    assert partial.missing == 100 - 3
    assert partial.msg_type == MsgType.PING
    description = partial.describe()
    assert "stage=payload" in description
    assert "missing=97" in description
    assert "type=0x01" in description


def test_decoder_partial_clears_after_complete_frame() -> None:
    decoder = StreamDecoder()
    frame = Frame(type=MsgType.PING, request_id=b"\x22" * 16, payload=b"payload")
    decoder.feed(frame.encode())
    assert decoder.partial is None
    assert decoder.buffered == 0


def test_decoder_partial_tracks_start_time() -> None:
    decoder = StreamDecoder()
    decoder.feed(_header_bytes()[:3])
    first = decoder.partial
    assert first is not None
    time.sleep(0.01)
    decoder.feed(b"\x00")  # продолжение того же кадра
    second = decoder.partial
    assert second is not None
    assert second.started_at == first.started_at
    assert second.received == 4


async def test_partial_frame_is_dropped_on_peer_close() -> None:
    """Обрыв посередине кадра даёт понятную диагностику, а не тишину."""
    connections: list[Connection] = []

    async def handler(conn: Connection) -> None:
        connections.append(conn)
        await conn.wait_closed()

    server = await serve("127.0.0.1", 0, handler)
    port = int(server.sockets[0].getsockname()[1])
    try:
        _reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(_header_bytes(payload_length=500) + b"half")
        await writer.drain()
        await asyncio.sleep(0.1)
        writer.close()
        await writer.wait_closed()
        await asyncio.sleep(0.2)

        assert connections, "сервер не принял соединение"
        conn = connections[0]
        assert conn.closed is True
        assert conn.partial_frames_dropped == 1
    finally:
        server.close()
        await server.wait_closed()


async def test_incomplete_frame_does_not_hold_connection_forever() -> None:
    """Недописанный кадр не держит соединение дольше заданного предела."""
    connections: list[Connection] = []

    async def handler(conn: Connection) -> None:
        connections.append(conn)
        await conn.wait_closed()

    server = await serve("127.0.0.1", 0, handler, frame_assembly_timeout=0.4)
    port = int(server.sockets[0].getsockname()[1])
    try:
        _reader, writer = await asyncio.open_connection("127.0.0.1", port)
        # Заголовок обещает 4096 байт, приходит только часть.
        writer.write(_header_bytes(payload_length=4096) + b"x" * 10)
        await writer.drain()

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if connections and connections[0].closed:
                break
            await asyncio.sleep(0.05)

        assert connections, "сервер не принял соединение"
        conn = connections[0]
        assert conn.closed is True, "соединение осталось открытым"
        assert conn.frame_timeouts == 1
        writer.close()
        await writer.wait_closed()
    finally:
        server.close()
        await server.wait_closed()


async def test_complete_frames_are_not_affected_by_assembly_timeout() -> None:
    """Обычный обмен не страдает от ограничения дочитывания."""

    async def handler(conn: Connection) -> None:
        async def on_frame(frame: Frame) -> None:
            await conn.send(
                Frame(
                    type=MsgType.PONG,
                    request_id=frame.request_id,
                    payload=codec.encode_payload({"ok": True}),
                    flags=1,
                )
            )

        conn.set_handler(on_frame)
        await conn.wait_closed()

    server = await serve("127.0.0.1", 0, handler, frame_assembly_timeout=0.5)
    port = int(server.sockets[0].getsockname()[1])
    try:
        conn = await connect("127.0.0.1", port, frame_assembly_timeout=0.5)
        try:
            # Задержка между запросами больше предела дочитывания: кадры полные,
            # поэтому ограничение не срабатывает.
            for _ in range(3):
                reply = await conn.request(
                    MsgType.PING, timeout=2.0, expected_type=MsgType.PONG
                )
                assert reply.type == MsgType.PONG
                await asyncio.sleep(0.6)
            assert conn.frame_timeouts == 0
            assert conn.closed is False
        finally:
            await conn.close()
    finally:
        server.close()
        await server.wait_closed()


def test_frame_assembly_timeout_is_frame_error() -> None:
    from overlay.transport.frame import FrameError

    assert issubclass(FrameAssemblyTimeout, FrameError)
    with pytest.raises(FrameError):
        raise FrameAssemblyTimeout("stage=payload received=30 expected=60")
