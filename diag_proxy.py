"""Диагностика шага перехвата: где именно встаёт отправка через прокси."""
import asyncio, dataclasses, logging, shutil, sys, tempfile
from pathlib import Path

sys.path.insert(0, "src"); sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

handler = logging.FileHandler("results/diag-proxy.log", mode="w", encoding="utf-8")
logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)

from tests.lab import LabParams, make_lab
from tests.proxy import RecordingProxy


async def main() -> None:
    tmp = Path(tempfile.mkdtemp(dir="results"))
    lab = make_lab(tmp, LabParams(
        n=11, security_mode="tls13", request_timeout=2.0, connect_timeout=2.0,
        tunnel_build_timeout=6.0, tunnel_data_timeout=2.0, tunnel_health_interval=0.5,
    ))
    await lab.start()
    source, target, r1, r2 = (lab.node(i) for i in (0, 1, 2, 3))
    proxy = RecordingProxy(target_host="127.0.0.1", target_port=r1.bound_port)
    await proxy.start()
    contacts = {c.node_id: c for c in source.table.all_contacts()}
    print("контактов:", len(contacts), "| r1 в таблице:", r1.node_id in contacts,
          "| r2:", r2.node_id in contacts, "| получатель:", target.node_id in contacts)
    proxied = dataclasses.replace(contacts[r1.node_id], host="127.0.0.1", port=proxy.port)
    keep = {proxied.node_id: proxied, r2.node_id: contacts[r2.node_id]}
    for node_id in list(contacts):
        if node_id == target.node_id:
            continue
        source.table.remove(node_id)
    for contact in keep.values():
        source.table.add(contact)
    source.peers.forget(r1.node_id)
    print("после обрезки контактов:", len(source.table))
    try:
        record = await asyncio.wait_for(
            source.send_message(target.node_id, "ФРАЗА-ДИАГ-77"), 25
        )
        print("доставлено:", record.status, record.hops)
    except Exception as e:
        print("ОШИБКА:", type(e).__name__, str(e)[:200])
    print("перехвачено байт:", len(proxy.client_to_server))
    await proxy.stop()
    await lab.stop()
    shutil.rmtree(tmp, ignore_errors=True)


asyncio.run(main())