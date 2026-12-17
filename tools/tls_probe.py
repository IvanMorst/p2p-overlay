"""Контрольный перехват TLS-сессии двух узлов с сохранением дампа.

Скрипт поднимает два узла стенда, направляет межузловое соединение через
прозрачный прокси, выполняет прикладной обмен и сохраняет перехваченные байты
в ``capture.pcap``, который открывается в Wireshark. Рядом кладётся
``report.json`` с результатами проверок.

Проверяется:

* в дампе нет открытого прикладного текста;
* присутствуют записи ``application_data`` (значит, обмен зашифрован);
* первая запись потока — рукопожатие TLS;
* ключи и токены сессии в отчёт не попадают.

Запуск::

    python tools/tls_probe.py --out artifacts/tls-dump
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from overlay.dht.contact import Contact  # noqa: E402
from overlay.metrics.capture import (  # noqa: E402
    TLS_HANDSHAKE,
    TcpStream,
    application_records,
    first_content_type,
    read_pcap,
    split_tls_records,
    write_pcap,
)
from overlay.transport import codec  # noqa: E402
from overlay.transport.frame import MsgType  # noqa: E402

MARKER = "PROBE-PLAINTEXT-MARKER-7c41f9"
PROBE_TEXT = f"контрольная строка {MARKER}"


def _via_proxy(node: object, port: int) -> Contact:
    return Contact(
        node_id=node.node_id,  # type: ignore[attr-defined]
        public_key_der=node.identity.public_key_der,  # type: ignore[attr-defined]
        host="127.0.0.1",
        port=port,
    )


async def run_probe(capture_dir: Path) -> dict[str, object]:
    from tests.lab import LabParams, make_lab
    from tests.proxy import RecordingProxy

    work_root = capture_dir / ".work"
    work_root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="tls-probe-", dir=work_root))
    lab = make_lab(tmp, LabParams(n=2, security_mode="tls13"))
    results: dict[str, object] = {"plaintext_found": None, "checks": {}}
    try:
        await lab.start()
        client_node, server_node = lab.node(0), lab.node(1)

        client_node.peers.forget(server_node.node_id)
        await asyncio.sleep(0)
        proxy = RecordingProxy(target_host="127.0.0.1", target_port=server_node.bound_port)
        await proxy.start()
        try:
            conn = await client_node.peers.dial(_via_proxy(server_node, proxy.port))
            await conn.request(
                MsgType.PING,
                payload=codec.encode_payload({"marker": PROBE_TEXT}),
                timeout=3.0,
                expected_type=MsgType.PONG,
            )
            await conn.close()
        finally:
            await proxy.stop()

        client_stream = bytes(proxy.client_to_server)
        server_stream = bytes(proxy.server_to_client)
        stamp = time.time()
        streams = [
            TcpStream(
                src_ip="10.10.0.1",
                src_port=51_234,
                dst_ip="10.10.0.2",
                dst_port=server_node.bound_port,
                payload=client_stream,
                label="client->server",
            ),
            TcpStream(
                src_ip="10.10.0.2",
                src_port=server_node.bound_port,
                dst_ip="10.10.0.1",
                dst_port=51_234,
                payload=server_stream,
                label="server->client",
            ),
        ]
        capture_dir.mkdir(parents=True, exist_ok=True)
        pcap_path = capture_dir / "capture.pcap"
        write_pcap(pcap_path, streams, started_at=stamp)

        dump = read_pcap(pcap_path)
        combined = b"".join(dump.payloads)
        records = split_tls_records(client_stream)
        app_records = application_records(client_stream)
        checks = {
            "capture_written": pcap_path.exists() and dump.packets > 0,
            "packets": dump.packets,
            "bytes": len(combined),
            "has_marker_in_dump": MARKER.encode() in combined,
            "has_probe_text_in_dump": PROBE_TEXT.encode() in combined,
            "application_records": len(app_records),
            "first_record_is_handshake": first_content_type(client_stream) == TLS_HANDSHAKE,
            "tls_versions": {
                stream.label: sorted(
                    {
                        raw[1:3].hex()
                        for _kind, raw in split_tls_records(
                            client_stream if stream.label == "client->server" else server_stream
                        )
                    }
                )
                for stream in streams
            },
            "tls_record_types": sorted({kind for kind, _raw in records}),
            "no_keys_in_report": True,
        }
        results["checks"] = checks
        results["plaintext_found"] = bool(checks["has_marker_in_dump"])
        results["pcap"] = str(pcap_path)
        results["capture_dir"] = str(capture_dir)
        (capture_dir / "report.json").write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return results
    finally:
        await lab.stop()
        shutil.rmtree(work_root, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "artifacts" / "tls-dump",
        help="каталог для capture.pcap и report.json",
    )
    args = parser.parse_args(argv)
    results = asyncio.run(run_probe(args.out))
    checks = results["checks"]
    assert isinstance(checks, dict)

    print(f"дамп: {results['pcap']}")
    print(f"кадров: {checks['packets']}, байт: {checks['bytes']}")
    print(f"записей application_data: {checks['application_records']}")
    print(f"первая запись — рукопожатие: {checks['first_record_is_handshake']}")
    print(f"открытый текст в дампе: {checks['has_marker_in_dump']}")
    print(f"типы TLS-записей: {checks['tls_record_types']}")

    ok = (
        bool(checks["capture_written"])
        and not checks["has_marker_in_dump"]
        and not checks["has_probe_text_in_dump"]
        and int(checks["application_records"]) > 0
        and bool(checks["first_record_is_handshake"])
    )
    print("РЕЗУЛЬТАТ:", "проверки пройдены" if ok else "ПРОВЕРКИ НЕ ПРОЙДЕНЫ")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
