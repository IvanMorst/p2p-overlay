"""Обработка сырых данных эксперимента и построение графиков.

Читает ``raw/*.jsonl``, считает описательные статистики (объём, минимум,
максимум, медиана, среднее) и строит таблицы (Markdown, CSV) и графики (SVG).
Графики строятся только из сырых файлов: отдельный скрипт, без ручных правок.

Квантили выводятся по правилу раздела 15.3 ТЗ: p95 — только при не менее чем
20 наблюдениях, p99 по малой выборке не приводится.

Запуск::

    python tools/analyze_results.py --input artifacts/experiment --out artifacts/experiment/analysis
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MIN_OBSERVATIONS_FOR_P95 = 20

STREAMS = ("convergence", "lookup", "storage", "tunnel", "messages")


@dataclass(slots=True)
class Metric:
    """Описательная статистика одной метрики."""

    name: str
    unit: str
    count: int
    minimum: float
    maximum: float
    median: float
    mean: float
    p95: float | None

    def to_row(self) -> dict[str, Any]:
        return {
            "метрика": self.name,
            "единица": self.unit,
            "объём": self.count,
            "минимум": _round(self.minimum),
            "максимум": _round(self.maximum),
            "медиана": _round(self.median),
            "среднее": _round(self.mean),
            "p95": _round(self.p95) if self.p95 is not None else "—",
        }


def _round(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def read_stream(directory: Path, stream: str) -> list[dict[str, Any]]:
    path = directory / f"{stream}.jsonl"
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def describe(name: str, values: Iterable[float], unit: str = "с") -> Metric | None:
    samples = [float(value) for value in values if value is not None]
    if not samples:
        return None
    ordered = sorted(samples)
    p95 = None
    if len(samples) >= MIN_OBSERVATIONS_FOR_P95:
        index = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
        p95 = ordered[index]
    return Metric(
        name=name,
        unit=unit,
        count=len(samples),
        minimum=ordered[0],
        maximum=ordered[-1],
        median=statistics.median(ordered),
        mean=statistics.fmean(ordered),
        p95=p95,
    )


def _values(rows: list[dict[str, Any]], field: str, **filters: Any) -> list[float]:
    result: list[float] = []
    for row in rows:
        if any(row.get(key) != value for key, value in filters.items()):
            continue
        value = row.get(field)
        if isinstance(value, (int, float)):
            result.append(float(value))
    return result


def _share(rows: list[dict[str, Any]], field: str, **filters: Any) -> float:
    relevant = [row for row in rows if all(row.get(k) == v for k, v in filters.items())]
    if not relevant:
        return 0.0
    positive = sum(1 for row in relevant if row.get(field))
    return round(positive / len(relevant), 4)


def build_metrics(rows: dict[str, list[dict[str, Any]]]) -> list[Metric]:
    """Собрать обязательные метрики упрощённого уровня (раздел 15.2 ТЗ)."""
    metrics: list[Metric] = []
    convergence = rows["convergence"]
    lookups = rows["lookup"]
    storage = rows["storage"]
    tunnels = rows["tunnel"]
    messages = rows["messages"]

    for name, values in (
        ("время холодной сходимости", _values(convergence, "duration_s")),
        ("длительность DHT lookup", _values(lookups, "duration_s")),
    ):
        metric = describe(name, values)
        if metric:
            metrics.append(metric)

    for name, values, unit in (
        ("число RPC на lookup", _values(lookups, "rpc_count"), "шт"),
        ("число итераций на lookup", _values(lookups, "iterations"), "шт"),
    ):
        metric = describe(name, values, unit)
        if metric:
            metrics.append(metric)

    metric = describe("время построения туннеля", _values(messages, "build_duration_s"))
    if metric:
        metrics.append(metric)
    metric = describe(
        "end-to-end задержка сообщения",
        _values(messages, "latency_s", kind="message"),
    )
    if metric:
        metrics.append(metric)
    metric = describe("время восстановления после отказа", _values(tunnels, "recovery_s"))
    if metric:
        metrics.append(metric)
    metric = describe("задержка чтения записи после отказа", _values(storage, "latency_s"))
    if metric:
        metrics.append(metric)
    metric = describe("ожидание подтверждения доставки", _values(tunnels, "message_latency_s"))
    if metric:
        metrics.append(metric)
    return metrics


def build_summary(rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Сводка долей успеха и признаков невырожденности."""
    convergence = rows["convergence"]
    lookups = rows["lookup"]
    storage = rows["storage"]
    tunnels = rows["tunnel"]
    messages = rows["messages"]

    schemes = sorted(
        {
            row.get("scheme")
            for stream in rows.values()
            for row in stream
            if row.get("scheme")
        }
    )
    per_scheme: dict[str, Any] = {}
    for scheme in schemes:
        scheme_lookups = [row for row in lookups if row.get("scheme") == scheme]
        scheme_tunnels = [row for row in tunnels if row.get("scheme") == scheme]
        scheme_storage = [row for row in storage if row.get("scheme") == scheme]
        per_scheme[scheme] = {
            "сходимость_прогонов": len(
                [row for row in convergence if row.get("scheme") == scheme]
            ),
            "сходимость_успешных": _share(convergence, "converged", scheme=scheme),
            "поисков": len(scheme_lookups),
            "доля_успешных_поисков": _share(scheme_lookups, "found"),
            "доля_через_промежуточный_узел": _share(scheme_lookups, "used_intermediate"),
            "доля_целей_отсутствовавших_в_начале": _share(
                scheme_lookups, "target_absent_at_start"
            ),
            "отказов_хранителя": len(scheme_storage),
            "хранитель_успешно_прочитан": _share(scheme_storage, "success"),
            "отказов_ретранслятора": len(scheme_tunnels),
            "восстановление_успешно": _share(scheme_tunnels, "success"),
            "доля_новых_маршрутов_без_отказавшего": _share(
                scheme_tunnels, "victim_absent"
            ),
            "сообщений": len([row for row in messages if row.get("kind") == "message"]),
        }
        delivered = [
            row
            for row in messages
            if row.get("scheme") == scheme
            and row.get("kind") == "message"
            and row.get("status") == "delivered"
        ]
        per_scheme[scheme]["доля_доставленных"] = (
            round(len(delivered) / max(1, len([
                row for row in messages
                if row.get("scheme") == scheme and row.get("kind") == "message"
            ])), 4)
        )

    contacts = _values(convergence, "max_contacts")
    shares = _values(convergence, "share_below_n_minus_1")
    return {
        "схемы": schemes,
        "по_схемам": per_scheme,
        "невырожденность": {
            "наблюдений": len(contacts),
            "минимум_контактов": min(contacts) if contacts else None,
            "максимум_контактов": max(contacts) if contacts else None,
            # Худшая доля — это минимум по прогонам: именно он проверяется
            # против порога 80 %.
            "худшая_доля_узлов_ниже_N_minus_1": min(shares) if shares else None,
            "критерий_выполнен": all(share >= 0.8 for share in shares) if shares else None,
        },
    }


def render_metrics_table(metrics: list[Metric]) -> str:
    header = "| Метрика | Единица | Объём | Минимум | Максимум | Медиана | Среднее | p95 |"
    divider = "|---|---|---:|---:|---:|---:|---:|---:|"
    lines = [header, divider]
    for metric in metrics:
        row = metric.to_row()
        lines.append(
            "| {метрика} | {единица} | {объём} | {минимум} | {максимум} | "
            "{медиана} | {среднее} | {p95} |".format(**row)
        )
    lines.append("")
    lines.append(
        f"p95 приводится только при не менее чем {MIN_OBSERVATIONS_FOR_P95} наблюдениях; "
        "иначе в столбце стоит «—»."
    )
    return "\n".join(lines)


def render_summary_table(summary: dict[str, Any]) -> str:
    per_scheme = summary["по_схемам"]
    if not per_scheme:
        return "Нет данных."
    columns = [
        ("сходимость_прогонов", "Прогонов сходимости"),
        ("сходимость_успешных", "Доля сошедшихся"),
        ("поисков", "Поисков"),
        ("доля_успешных_поисков", "Доля успешных поисков"),
        ("доля_через_промежуточный_узел", "Через промежуточный узел"),
        ("доля_целей_отсутствовавших_в_начале", "Цель отсутствовала в начале поиска"),
        ("отказов_хранителя", "Отказов хранителя"),
        ("хранитель_успешно_прочитан", "Чтение после отказа"),
        ("отказов_ретранслятора", "Отказов ретранслятора"),
        ("восстановление_успешно", "Восстановление"),
        ("сообщений", "Сообщений"),
        ("доля_доставленных", "Доля доставленных"),
    ]
    header = "| Показатель | " + " | ".join(per_scheme.keys()) + " |"
    divider = "|---|" + "|".join("---:" for _ in per_scheme) + "|"
    lines = [header, divider]
    for key, label in columns:
        cells = [str(per_scheme[scheme].get(key, "—")) for scheme in per_scheme]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


# --------------------------------------------------------------------- графики


def _svg_header(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
    ]


def bar_chart(
    values: list[float],
    labels: list[str],
    title: str,
    path: Path,
    *,
    unit: str = "с",
    color: str = "#3b6ea5",
) -> None:
    """Столбчатая диаграмма значений."""
    width, height = 820, 380
    margin_left, margin_bottom, margin_top = 70, 70, 50
    plot_width = width - margin_left - 30
    plot_height = height - margin_bottom - margin_top
    top = max(values) if values else 1.0
    top = top if top > 0 else 1.0
    lines = _svg_header(width, height)
    lines.append(
        f'<text x="{width // 2}" y="28" text-anchor="middle" '
        f'font-family="sans-serif" font-size="16">{title}</text>'
    )
    count = max(1, len(values))
    step = plot_width / count
    bar_width = max(4.0, step * 0.6)
    for index, value in enumerate(values):
        bar_height = plot_height * (value / top)
        x = margin_left + index * step + (step - bar_width) / 2
        y = margin_top + plot_height - bar_height
        lines.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_width:.2f}" '
            f'height="{bar_height:.2f}" fill="{color}"/>'
        )
        if index < len(labels):
            lines.append(
                f'<text x="{x + bar_width / 2:.2f}" y="{margin_top + plot_height + 16}" '
                f'text-anchor="middle" font-family="sans-serif" font-size="10">'
                f"{labels[index]}</text>"
            )
    lines.append(
        f'<line x1="{margin_left}" y1="{margin_top + plot_height}" '
        f'x2="{width - 30}" y2="{margin_top + plot_height}" stroke="#333"/>'
    )
    lines.append(
        f'<text x="12" y="{margin_top + 10}" font-family="sans-serif" '
        f'font-size="11">{_round(top)} {unit}</text>'
    )
    lines.append(
        f'<text x="12" y="{margin_top + plot_height}" font-family="sans-serif" '
        f'font-size="11">0 {unit}</text>'
    )
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def line_chart(
    values: list[float],
    title: str,
    path: Path,
    *,
    unit: str = "с",
    color: str = "#b45309",
) -> None:
    """Линейный график последовательности измерений."""
    width, height = 820, 380
    margin_left, margin_bottom, margin_top = 70, 60, 50
    plot_width = width - margin_left - 30
    plot_height = height - margin_bottom - margin_top
    top = max(values) if values else 1.0
    top = top if top > 0 else 1.0
    lines = _svg_header(width, height)
    lines.append(
        f'<text x="{width // 2}" y="28" text-anchor="middle" '
        f'font-family="sans-serif" font-size="16">{title}</text>'
    )
    if values:
        step = plot_width / max(1, len(values) - 1) if len(values) > 1 else 0
        points = []
        for index, value in enumerate(values):
            x = margin_left + (index * step if len(values) > 1 else plot_width / 2)
            y = margin_top + plot_height - plot_height * (value / top)
            points.append(f"{x:.2f},{y:.2f}")
        lines.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="2" '
            f'points="{" ".join(points)}"/>'
        )
        for point in points:
            x, y = point.split(",")
            lines.append(f'<circle cx="{x}" cy="{y}" r="2.5" fill="{color}"/>')
    lines.append(
        f'<line x1="{margin_left}" y1="{margin_top + plot_height}" '
        f'x2="{width - 30}" y2="{margin_top + plot_height}" stroke="#333"/>'
    )
    lines.append(
        f'<text x="12" y="{margin_top + 10}" font-family="sans-serif" '
        f'font-size="11">{_round(top)} {unit}</text>'
    )
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_charts(rows: dict[str, list[dict[str, Any]]], out_dir: Path) -> list[str]:
    """Построить графики из сырых данных; вернуть список имён файлов."""
    charts_dir = out_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []

    convergence = rows["convergence"]
    values = _values(convergence, "duration_s")
    if values:
        labels = [
            f"{row.get('scheme', '?')}-{row.get('run_index', index)}"
            for index, row in enumerate(convergence)
        ]
        bar_chart(
            values,
            labels,
            "Время холодной сходимости по прогонам",
            charts_dir / "convergence.svg",
        )
        created.append("convergence.svg")

    lookups = rows["lookup"]
    values = _values(lookups, "duration_s")
    if values:
        line_chart(
            values,
            "Длительность DHT lookup по порядку измерений",
            charts_dir / "lookup-duration.svg",
        )
        created.append("lookup-duration.svg")
    values = _values(lookups, "rpc_count")
    if values:
        bar_chart(
            values,
            [str(index) for index in range(len(values))],
            "Число RPC на поиск",
            charts_dir / "lookup-rpc.svg",
            unit="RPC",
            color="#2f855a",
        )
        created.append("lookup-rpc.svg")

    messages = [row for row in rows["messages"] if row.get("kind") == "message"]
    values = _values(messages, "latency_s")
    if values:
        line_chart(
            values,
            "End-to-end задержка сообщения (установленная сессия)",
            charts_dir / "message-latency.svg",
        )
        created.append("message-latency.svg")

    tunnels = rows["tunnel"]
    values = _values(tunnels, "recovery_s")
    if values:
        bar_chart(
            values,
            [str(index + 1) for index in range(len(values))],
            "Время восстановления доставки после отказа ретранслятора",
            charts_dir / "recovery.svg",
            color="#9b2c2c",
        )
        created.append("recovery.svg")

    storage = rows["storage"]
    values = _values(storage, "latency_s")
    if values:
        bar_chart(
            values,
            [str(index + 1) for index in range(len(values))],
            "Задержка чтения записи после отказа хранителя",
            charts_dir / "holder-read.svg",
            color="#6b46c1",
        )
        created.append("holder-read.svg")
    return created


def analyze(input_dir: Path, out_dir: Path) -> dict[str, Any]:
    rows = {stream: read_stream(input_dir / "raw", stream) for stream in STREAMS}
    out_dir.mkdir(parents=True, exist_ok=True)

    metrics = build_metrics(rows)
    summary = build_summary(rows)
    charts = write_charts(rows, out_dir)

    report = {
        "input": str(input_dir / "raw"),
        "metrics": [metric.to_row() for metric in metrics],
        "summary": summary,
        "charts": charts,
        "streams": {stream: len(items) for stream, items in rows.items()},
    }
    (out_dir / "analysis.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    markdown = [
        "# Результаты эксперимента",
        "",
        "Все значения получены из сырых файлов `raw/*.jsonl` скриптом "
        "`tools/analyze_results.py`.",
        "",
        "## Объём наблюдений",
        "",
        "| Поток данных | Записей |",
        "|---|---:|",
    ]
    for stream, count in report["streams"].items():
        markdown.append(f"| {stream} | {count} |")
    markdown.extend(
        [
            "",
            "## Показатели по конфигурациям",
            "",
            render_summary_table(summary),
            "",
            "## Описательные статистики",
            "",
            render_metrics_table(metrics),
            "",
            "## Графики",
            "",
        ]
    )
    for chart in charts:
        markdown.append(f"- `charts/{chart}`")
    markdown.append("")
    markdown.append(
        "Невырожденность DHT: "
        + json.dumps(summary["невырожденность"], ensure_ascii=False)
    )
    (out_dir / "summary.md").write_text("\n".join(markdown), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="каталог прогона")
    parser.add_argument("--out", type=Path, default=None, help="каталог результатов")
    args = parser.parse_args(argv)
    out_dir = args.out or (args.input / "analysis")
    report = analyze(args.input, out_dir)

    print(f"вход: {report['input']}")
    print("записей по потокам:", report["streams"])
    print(f"метрик: {len(report['metrics'])}, графиков: {len(report['charts'])}")
    for row in report["metrics"]:
        print(
            f"  {row['метрика']}: n={row['объём']} min={row['минимум']} "
            f"max={row['максимум']} медиана={row['медиана']} среднее={row['среднее']} "
            f"p95={row['p95']}"
        )
    nondegeneracy = report["summary"]["невырожденность"]
    print(
        "невырожденность: критерий выполнен =",
        nondegeneracy["критерий_выполнен"],
        f"(наблюдений {nondegeneracy['наблюдений']})",
    )
    print("итог:", out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
