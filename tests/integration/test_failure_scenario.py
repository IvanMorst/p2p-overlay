"""Автоматический прогон сценария отказов (этап 6).

Проверяется не факт остановки узла, а результат каждой инъекции отказа:
хранитель, кандидат поиска и активный ретранслятор.
"""

from __future__ import annotations

import json
from pathlib import Path


async def test_failure_scenario_passes_all_checks(tmp_path: Path) -> None:
    from tools.scenario_failures import run_scenario

    report = await run_scenario(tmp_path / "scenario", nodes=7)

    assert report["all_passed"], report["checks"]
    checks = {item["check"]: item for item in report["checks"]}
    assert set(checks) == {
        "holder_failure",
        "lookup_candidate_failure",
        "relay_failure",
    }

    holder = checks["holder_failure"]["details"]
    assert holder["record_found"] is True
    assert holder["signature_valid"] is True
    assert holder["replication_holders"] >= 3

    lookup = checks["lookup_candidate_failure"]["details"]
    assert lookup["target_found"] is True
    assert lookup["stopped_candidate_excluded"] is True
    assert lookup["unreachable_excluded"] >= 1

    relay = checks["relay_failure"]["details"]
    assert relay["delivered"] is True
    assert relay["failed_relay_detected"], "недоступный ретранслятор не обнаружен"
    assert relay["survivor_relay_alive"] is True
    assert relay["victim_absent_from_route"] is True
    assert relay["rebuilds"] >= 1


async def test_failure_scenario_writes_raw_artifacts(tmp_path: Path) -> None:
    from tools.scenario_failures import run_scenario

    out = tmp_path / "artifacts"
    report = await run_scenario(out, nodes=7)

    report_path = out / "report.json"
    events_path = out / "events.jsonl"
    assert report_path.exists() and events_path.exists()

    saved = json.loads(report_path.read_text(encoding="utf-8"))
    assert saved["all_passed"] is True
    assert saved["events_count"] == report["events_count"] > 0

    events = [
        json.loads(line)
        for line in events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    kinds = {event["kind"] for event in events}
    assert {
        "lab.started",
        "holder.published",
        "holder.stopped",
        "holder.recovered",
        "lookup.candidate_stopped",
        "lookup.recovered",
        "relay.tunnel_built",
        "relay.stopped",
        "relay.diagnosis",
        "relay.recovered",
    } <= kinds
    assert all("ts" in event for event in events)


async def test_failure_scenario_rejects_small_stand(tmp_path: Path) -> None:
    """Маленький стенд отвергается с понятной причиной, а не молча падает."""
    import pytest

    from tools.scenario_failures import run_scenario

    with pytest.raises(ValueError, match="не менее 7 узлов"):
        await run_scenario(tmp_path / "small", nodes=4)


async def test_failure_scenario_is_reproducible(tmp_path: Path) -> None:
    """Один и тот же сценарий проходит дважды без ручных правок."""
    from tools.scenario_failures import run_scenario

    first = await run_scenario(tmp_path / "run1", nodes=7)
    second = await run_scenario(tmp_path / "run2", nodes=7)

    assert first["all_passed"] and second["all_passed"]
    assert {item["check"] for item in first["checks"]} == {
        item["check"] for item in second["checks"]
    }
