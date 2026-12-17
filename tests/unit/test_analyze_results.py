"""Тесты обработки результатов эксперимента: статистика, таблицы, графики."""

from __future__ import annotations

import json
from pathlib import Path

from tools.analyze_results import (
    MIN_OBSERVATIONS_FOR_P95,
    analyze,
    build_metrics,
    build_summary,
    describe,
    read_stream,
)


def _write_stream(directory: Path, stream: str, rows: list[dict[str, object]]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{stream}.jsonl"
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def _synthetic(directory: Path, *, lookups: int = 25) -> None:
    raw = directory / "raw"
    _write_stream(
        raw,
        "convergence",
        [
            {
                "scheme": "star",
                "run_index": index,
                "duration_s": 0.4 + index * 0.01,
                "converged": True,
                "contacts": [5, 6, 6],
                "max_contacts": 11,
                "share_below_n_minus_1": 1.0,
            }
            for index in range(5)
        ]
        + [
            {
                "scheme": "ring",
                "run_index": index,
                "duration_s": 0.35 + index * 0.01,
                "converged": True,
                "contacts": [5, 6, 6],
                "max_contacts": 11,
                "share_below_n_minus_1": 1.0,
            }
            for index in range(5)
        ],
    )
    _write_stream(
        raw,
        "lookup",
        [
            {
                "scheme": "star",
                "index": index,
                "duration_s": 0.01 + index * 0.0001,
                "rpc_count": 5,
                "iterations": 2,
                "found": True,
                "used_intermediate": True,
                "target_absent_at_start": True,
            }
            for index in range(lookups)
        ],
    )
    _write_stream(
        raw,
        "storage",
        [
            {"scheme": "star", "index": index, "latency_s": 0.02, "success": True}
            for index in range(5)
        ],
    )
    _write_stream(
        raw,
        "tunnel",
        [
            {
                "scheme": "star",
                "index": index,
                "recovery_s": 4.0 + index * 0.1,
                "message_latency_s": 4.0,
                "success": True,
                "victim_absent": True,
            }
            for index in range(5)
        ],
    )
    _write_stream(
        raw,
        "messages",
        [{"scheme": "star", "kind": "tunnel_build", "build_duration_s": 0.02}]
        + [
            {
                "scheme": "star",
                "index": index,
                "kind": "message",
                "status": "delivered",
                "latency_s": 0.0015,
                "hops": ["a", "b", "c", "d"],
            }
            for index in range(30)
        ],
    )


def test_describe_reports_required_statistics() -> None:
    metric = describe("метрика", [3, 1, 2, 4], "с")
    assert metric is not None
    assert metric.count == 4
    assert metric.minimum == 1
    assert metric.maximum == 4
    assert metric.median == 2.5
    assert metric.mean == 2.5
    assert metric.p95 is None, "p95 не приводится по малой выборке"


def test_describe_gives_p95_only_with_enough_observations() -> None:
    metric = describe("метрика", [float(value) for value in range(100)], "с")
    assert metric is not None
    assert metric.count == 100
    assert metric.p95 is not None
    assert metric.p95 >= metric.median
    assert metric.count >= MIN_OBSERVATIONS_FOR_P95


def test_describe_skips_empty_samples() -> None:
    assert describe("пусто", []) is None
    assert describe("none", [None]) is None


def test_read_stream_ignores_broken_lines(tmp_path: Path) -> None:
    directory = tmp_path / "raw"
    directory.mkdir(parents=True)
    (directory / "lookup.jsonl").write_text(
        '{"a": 1}\n\n{bad json}\n{"a": 2}\n', encoding="utf-8"
    )
    rows = read_stream(directory, "lookup")
    assert rows == [{"a": 1}, {"a": 2}]


def test_build_metrics_covers_required_metrics(tmp_path: Path) -> None:
    _synthetic(tmp_path)
    rows = {stream: read_stream(tmp_path / "raw", stream) for stream in
            ("convergence", "lookup", "storage", "tunnel", "messages")}
    names = {metric.name for metric in build_metrics(rows)}
    assert "время холодной сходимости" in names
    assert "длительность DHT lookup" in names
    assert "число RPC на lookup" in names
    assert "число итераций на lookup" in names
    assert "end-to-end задержка сообщения" in names
    assert "время восстановления после отказа" in names


def test_build_summary_counts_success_rates(tmp_path: Path) -> None:
    _synthetic(tmp_path)
    rows = {stream: read_stream(tmp_path / "raw", stream) for stream in
            ("convergence", "lookup", "storage", "tunnel", "messages")}
    summary = build_summary(rows)
    star = summary["по_схемам"]["star"]
    assert star["поисков"] == 25
    assert star["доля_успешных_поисков"] == 1.0
    assert star["доля_целей_отсутствовавших_в_начале"] == 1.0
    assert star["восстановление_успешно"] == 1.0
    assert star["доля_доставленных"] == 1.0
    assert summary["невырожденность"]["критерий_выполнен"] is True


def test_analyze_produces_tables_and_charts(tmp_path: Path) -> None:
    _synthetic(tmp_path)
    out = tmp_path / "analysis"
    report = analyze(tmp_path, out)

    assert (out / "summary.md").exists()
    assert (out / "analysis.json").exists()
    assert report["charts"], "графики не построены"
    for chart in report["charts"]:
        path = out / "charts" / chart
        assert path.exists()
        assert path.read_text(encoding="utf-8").startswith("<svg")

    markdown = (out / "summary.md").read_text(encoding="utf-8")
    assert "Объём наблюдений" in markdown
    assert "Описательные статистики" in markdown
    assert "p95" in markdown
    assert report["streams"]["lookup"] == 25
    assert report["streams"]["messages"] == 31


def test_analyze_reports_missing_p95_for_small_samples(tmp_path: Path) -> None:
    _synthetic(tmp_path, lookups=5)
    report = analyze(tmp_path, tmp_path / "analysis")
    lookup_metric = next(
        row for row in report["metrics"] if row["метрика"] == "длительность DHT lookup"
    )
    assert lookup_metric["объём"] == 5
    assert lookup_metric["p95"] == "—"


def test_experiment_config_manifest_is_serialisable() -> None:
    from tools.run_experiment import ExperimentConfig, _within

    manifest = ExperimentConfig(nodes=13, schemes=["star"]).to_manifest()
    assert manifest["nodes"] == 13
    assert manifest["schemes"] == ["star"]
    assert json.dumps(manifest, ensure_ascii=False)

    assert _within([10, 10], [10, 10], 0.1) is True
    assert _within([11, 10], [10, 10], 0.05) is True
    assert _within([20, 10], [10, 10], 0.05) is False
    assert _within([10], [10, 10], 0.1) is False
