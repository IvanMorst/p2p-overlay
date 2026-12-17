"""Запись перехваченного трафика в формат pcap для контрольного дампа.

Модуль нужен для подтверждающего артефакта: перехваченный между двумя узлами
поток сохраняется в файл, который открывается в Wireshark и позволяет
убедиться, что прикладной текст в канале отсутствует, а записи
``application_data`` присутствуют.

Кадры формируются с корректными заголовками Ethernet/IPv4/TCP и контрольными
суммами, поэтому дамп разбирается стандартными анализаторами, а не только
нашим читателем.
"""

from __future__ import annotations

import struct
import time
from dataclasses import dataclass, field
from pathlib import Path

PCAP_MAGIC = 0xA1B2C3D4
PCAP_VERSION = (2, 4)
LINKTYPE_ETHERNET = 1
SNAPLEN = 65_535

ETHERNET_HEADER = 14
IPV4_HEADER = 20
TCP_HEADER = 20
DEFAULT_MSS = 1400

_ETHERTYPE_IPV4 = 0x0800
_IPPROTO_TCP = 6
_TCP_FLAG_PSH_ACK = 0x18
_TCP_WINDOW = 65_535

TLS_HANDSHAKE = 0x16
TLS_APPLICATION_DATA = 0x17
TLS_ALERT = 0x15


@dataclass(slots=True)
class TcpStream:
    """Одно направление обмена: адреса, порты и перехваченные байты."""

    src_ip: str
    src_port: int
    dst_ip: str
    dst_port: int
    payload: bytes
    label: str = ""

    def __len__(self) -> int:
        return len(self.payload)


@dataclass(slots=True)
class CaptureReport:
    """Итог разбора сохранённого дампа."""

    packets: int
    bytes_total: int
    streams: int
    payloads: list[bytes] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)

    def contains(self, needle: bytes) -> bool:
        return any(needle in payload for payload in self.payloads)


def _checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\x00"
    total = 0
    for index in range(0, len(data), 2):
        total += (data[index] << 8) | data[index + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF


def _ip_bytes(address: str) -> bytes:
    parts = address.split(".")
    if len(parts) != 4:
        raise ValueError(f"only IPv4 literals are supported, got {address!r}")
    return bytes(int(part) for part in parts)


def _ethernet_header() -> bytes:
    # Условные MAC-адреса: важно лишь то, чтобы кадр разбирался анализатором.
    dst = b"\x02\x00\x00\x00\x00\x01"
    src = b"\x02\x00\x00\x00\x00\x02"
    return dst + src + struct.pack(">H", _ETHERTYPE_IPV4)


def _ipv4_header(src: bytes, dst: bytes, total_length: int, ident: int) -> bytes:
    header = struct.pack(
        ">BBHHHBBH4s4s",
        0x45,
        0,
        total_length,
        ident & 0xFFFF,
        0x4000,
        64,
        _IPPROTO_TCP,
        0,
        src,
        dst,
    )
    checksum = _checksum(header)
    return header[:10] + struct.pack(">H", checksum) + header[12:]


def _tcp_header(
    src_ip: bytes,
    dst_ip: bytes,
    src_port: int,
    dst_port: int,
    seq: int,
    ack: int,
    payload: bytes,
) -> bytes:
    header = struct.pack(
        ">HHIIBBHHH",
        src_port,
        dst_port,
        seq & 0xFFFFFFFF,
        ack & 0xFFFFFFFF,
        5 << 4,
        _TCP_FLAG_PSH_ACK,
        _TCP_WINDOW,
        0,
        0,
    )
    pseudo = src_ip + dst_ip + struct.pack(">BBH", 0, _IPPROTO_TCP, len(header) + len(payload))
    checksum = _checksum(pseudo + header + payload)
    return header[:16] + struct.pack(">H", checksum) + header[18:]


def _frame(stream: TcpStream, seq: int, payload: bytes, ident: int) -> bytes:
    src = _ip_bytes(stream.src_ip)
    dst = _ip_bytes(stream.dst_ip)
    tcp = _tcp_header(src, dst, stream.src_port, stream.dst_port, seq, 0, payload)
    ip = _ipv4_header(src, dst, IPV4_HEADER + len(tcp) + len(payload), ident)
    return _ethernet_header() + ip + tcp + payload


def write_pcap(
    path: Path,
    streams: list[TcpStream],
    *,
    mss: int = DEFAULT_MSS,
    started_at: float | None = None,
) -> CaptureReport:
    """Сохранить перехваченные потоки в pcap и вернуть сводку по дампу."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = started_at if started_at is not None else time.time()
    packets: list[tuple[float, bytes]] = []
    ident = 1
    for stream in streams:
        if not stream.payload:
            continue
        # Начальные последовательности разнесены по потокам, чтобы анализ был
        # однозначным.
        seq = 0x1000 + (stream.src_port * 7 + stream.dst_port) % 0xFFFF
        offset = 0
        while offset < len(stream.payload):
            chunk = stream.payload[offset : offset + mss]
            packets.append((stamp, _frame(stream, seq, chunk, ident)))
            seq += len(chunk)
            offset += len(chunk)
            ident = (ident + 1) & 0xFFFF
            stamp += 0.000_001

    with path.open("wb") as handle:
        handle.write(
            struct.pack(
                ">IHHiIII",
                PCAP_MAGIC,
                PCAP_VERSION[0],
                PCAP_VERSION[1],
                0,
                0,
                SNAPLEN,
                LINKTYPE_ETHERNET,
            )
        )
        for moment, frame in packets:
            seconds = int(moment)
            microseconds = int((moment - seconds) * 1_000_000)
            handle.write(
                struct.pack(">IIII", seconds, microseconds, len(frame), len(frame))
            )
            handle.write(frame)

    return CaptureReport(
        packets=len(packets),
        bytes_total=sum(len(frame) for _moment, frame in packets),
        streams=len([s for s in streams if s.payload]),
        payloads=[stream.payload for stream in streams if stream.payload],
        labels=[stream.label for stream in streams if stream.payload],
    )


def read_pcap(path: Path) -> CaptureReport:
    """Прочитать pcap и вернуть TCP-payload каждого кадра."""
    data = Path(path).read_bytes()
    if len(data) < 24:
        raise ValueError("pcap is truncated: global header is missing")
    magic, major, minor, _tz, _sig, _snaplen, link_type = struct.unpack(">IHHiIII", data[:24])
    if magic != PCAP_MAGIC:
        raise ValueError(f"unexpected pcap magic: 0x{magic:08x}")
    if (major, minor) != PCAP_VERSION:
        raise ValueError(f"unexpected pcap version: {major}.{minor}")
    if link_type != LINKTYPE_ETHERNET:
        raise ValueError(f"unexpected link type: {link_type}")

    payloads: list[bytes] = []
    offset = 24
    packets = 0
    while offset + 16 <= len(data):
        _sec, _usec, incl_len, _orig_len = struct.unpack(">IIII", data[offset : offset + 16])
        offset += 16
        frame = data[offset : offset + incl_len]
        offset += incl_len
        packets += 1
        if len(frame) < ETHERNET_HEADER + IPV4_HEADER + TCP_HEADER:
            continue
        ip_start = ETHERNET_HEADER
        ihl = (frame[ip_start] & 0x0F) * 4
        protocol = frame[ip_start + 9]
        if protocol != _IPPROTO_TCP:
            continue
        tcp_start = ip_start + ihl
        data_offset = (frame[tcp_start + 12] >> 4) * 4
        payload_start = tcp_start + data_offset
        payloads.append(bytes(frame[payload_start:]))
    return CaptureReport(
        packets=packets,
        bytes_total=sum(len(payload) for payload in payloads),
        streams=len(payloads),
        payloads=payloads,
    )


def split_tls_records(buffer: bytes) -> list[tuple[int, bytes]]:
    """Разобрать поток TLS-записей: ``(content_type, raw_record)``."""
    records: list[tuple[int, bytes]] = []
    offset = 0
    while offset + 5 <= len(buffer):
        content_type = buffer[offset]
        length = int.from_bytes(buffer[offset + 3 : offset + 5], "big")
        end = offset + 5 + length
        if end > len(buffer):
            break
        records.append((content_type, bytes(buffer[offset:end])))
        offset = end
    return records


def application_records(buffer: bytes) -> list[bytes]:
    """Выбрать записи ``application_data`` из потока TLS-записей."""
    return [raw for kind, raw in split_tls_records(buffer) if kind == TLS_APPLICATION_DATA]


def first_content_type(buffer: bytes) -> int | None:
    """Тип первой TLS-записи потока (``0x16`` для рукопожатия)."""
    if len(buffer) < 5:
        return None
    return buffer[0]


__all__ = [
    "DEFAULT_MSS",
    "LINKTYPE_ETHERNET",
    "PCAP_MAGIC",
    "SNAPLEN",
    "TLS_ALERT",
    "TLS_APPLICATION_DATA",
    "TLS_HANDSHAKE",
    "CaptureReport",
    "TcpStream",
    "application_records",
    "first_content_type",
    "read_pcap",
    "split_tls_records",
    "write_pcap",
]
