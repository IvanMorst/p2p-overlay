"""Тесты записи и разбора контрольного pcap-дампа."""

from __future__ import annotations

from pathlib import Path

import pytest

from overlay.metrics.capture import (
    LINKTYPE_ETHERNET,
    PCAP_MAGIC,
    TLS_APPLICATION_DATA,
    TLS_HANDSHAKE,
    TcpStream,
    application_records,
    first_content_type,
    read_pcap,
    split_tls_records,
    write_pcap,
)


def _tls_record(content_type: int, payload: bytes) -> bytes:
    return bytes([content_type, 0x03, 0x03]) + len(payload).to_bytes(2, "big") + payload


def _streams() -> list[TcpStream]:
    handshake = _tls_record(TLS_HANDSHAKE, b"\x01" + b"H" * 200)
    application = _tls_record(TLS_APPLICATION_DATA, b"\xaa" * 300)
    return [
        TcpStream(
            src_ip="10.0.0.1",
            src_port=50000,
            dst_ip="10.0.0.2",
            dst_port=7000,
            payload=handshake + application,
            label="client->server",
        ),
        TcpStream(
            src_ip="10.0.0.2",
            src_port=7000,
            dst_ip="10.0.0.1",
            dst_port=50000,
            payload=application,
            label="server->client",
        ),
    ]


def test_pcap_roundtrip_preserves_payload(tmp_path: Path) -> None:
    path = tmp_path / "capture.pcap"
    written = write_pcap(path, _streams())
    assert written.packets > 0
    assert path.exists()

    dump = read_pcap(path)
    assert dump.packets == written.packets
    combined = b"".join(dump.payloads)
    for stream in _streams():
        assert stream.payload in combined


def test_pcap_header_is_standard(tmp_path: Path) -> None:
    import struct

    path = tmp_path / "capture.pcap"
    write_pcap(path, _streams())
    raw = path.read_bytes()
    magic, major, minor, _tz, _sig, snaplen, link_type = struct.unpack(">IHHiIII", raw[:24])
    assert magic == PCAP_MAGIC
    assert (major, minor) == (2, 4)
    assert link_type == LINKTYPE_ETHERNET
    assert snaplen == 65_535


def test_pcap_splits_stream_into_mss_chunks(tmp_path: Path) -> None:
    payload = bytes(range(256)) * 20  # 5120 байт
    stream = TcpStream(
        src_ip="10.0.0.1",
        src_port=1,
        dst_ip="10.0.0.2",
        dst_port=2,
        payload=payload,
        label="s",
    )
    path = tmp_path / "capture.pcap"
    written = write_pcap(path, [stream], mss=1000)
    assert written.packets == 6
    dump = read_pcap(path)
    assert b"".join(dump.payloads) == payload


def test_tls_records_are_parsed_from_capture(tmp_path: Path) -> None:
    path = tmp_path / "capture.pcap"
    write_pcap(path, _streams())
    dump = read_pcap(path)
    client = dump.payloads[0]

    records = split_tls_records(client)
    assert [kind for kind, _raw in records] == [TLS_HANDSHAKE, TLS_APPLICATION_DATA]
    assert first_content_type(client) == TLS_HANDSHAKE
    assert application_records(client)


def test_capture_report_finds_plaintext(tmp_path: Path) -> None:
    stream = TcpStream(
        src_ip="10.0.0.1",
        src_port=1,
        dst_ip="10.0.0.2",
        dst_port=2,
        payload=b"GET /plain-text HTTP/1.1",
        label="plain",
    )
    path = tmp_path / "capture.pcap"
    write_pcap(path, [stream])
    dump = read_pcap(path)
    assert dump.contains(b"plain-text")
    assert not dump.contains(b"absent")


def test_read_pcap_rejects_foreign_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.pcap"
    path.write_bytes(b"\x00" * 32)
    with pytest.raises(ValueError):
        read_pcap(path)


def test_write_pcap_skips_empty_streams(tmp_path: Path) -> None:
    path = tmp_path / "empty.pcap"
    report = write_pcap(
        path,
        [
            TcpStream(
                src_ip="10.0.0.1",
                src_port=1,
                dst_ip="10.0.0.2",
                dst_port=2,
                payload=b"",
            )
        ],
    )
    assert report.packets == 0
    assert read_pcap(path).packets == 0


def test_ipv6_literal_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        write_pcap(
            tmp_path / "v6.pcap",
            [
                TcpStream(
                    src_ip="::1",
                    src_port=1,
                    dst_ip="::2",
                    dst_port=2,
                    payload=b"data",
                )
            ],
        )
