"""Построение иллюстраций ПЗ из сырых данных эксперимента.

Скрипт читает только ``artifacts/experiment/raw/*.jsonl`` и рисует PNG-графики
для пояснительной записки. Формат PNG выбран потому, что SVG не встраивается
в .docx; набор метрик совпадает с ``tools/analyze_results.py``.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"C:\Users\Ivan Morst\Desktop\DeekKR\python")
RAW = ROOT / "artifacts" / "experiment" / "raw"
OUT = ROOT / "docs" / "images"

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\times.ttf",
    r"C:\Windows\Fonts\arial.ttf",
)
FONT_BOLD_CANDIDATES = (
    r"C:\Windows\Fonts\timesbd.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
)

SCALE = 2  # рисуем в удвоенном разрешении, в документ вставляем с меньшим размером


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for path in FONT_BOLD_CANDIDATES if bold else FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size * SCALE)
    return ImageFont.load_default()


def read_stream(name: str) -> list[dict]:
    path = RAW / f"{name}.jsonl"
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def new_canvas(width: int = 820, height: int = 360) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (width * SCALE, height * SCALE), "white")
    return image, ImageDraw.Draw(image)


def axes(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], top_label: str) -> None:
    left, top, right, bottom = box
    draw.line([(left, top), (left, bottom)], fill=(60, 60, 60), width=SCALE)
    draw.line([(left, bottom), (right, bottom)], fill=(60, 60, 60), width=SCALE)
    draw.text((left - 6 * SCALE, top - 16 * SCALE), top_label, font=load_font(10), fill=(40, 40, 40))


def title(draw: ImageDraw.ImageDraw, width: int, text: str) -> None:
    font = load_font(12, bold=True)
    length = draw.textlength(text, font=font)
    draw.text(((width * SCALE - length) / 2, 10 * SCALE), text, font=font, fill=(20, 20, 20))


def bar_chart(values, labels, heading, path, unit="с", color=(59, 110, 165), rotate=False):
    width, height = 820, 360
    image, draw = new_canvas(width, height)
    box = (70 * SCALE, 45 * SCALE, 790 * SCALE, 300 * SCALE)
    left, top, right, bottom = box
    top_value = max(values) if values else 1.0
    top_value = top_value if top_value > 0 else 1.0
    title(draw, width, heading)
    axes(draw, box, f"{top_value:.3g} {unit}")
    step = (right - left) / max(1, len(values))
    bar = max(3 * SCALE, step * 0.62)
    small = load_font(9)
    for index, value in enumerate(values):
        bar_height = (bottom - top) * (value / top_value)
        x = left + index * step + (step - bar) / 2
        y = bottom - bar_height
        draw.rectangle([x, y, x + bar, bottom], fill=color)
        if rotate:
            draw.text((x + bar / 2, bottom + 4 * SCALE), labels[index], font=small,
                      fill=(40, 40, 40), anchor="ma")
        else:
            draw.text((x + bar / 2, bottom + 4 * SCALE), labels[index], font=small,
                      fill=(40, 40, 40), anchor="ma")
    image = image.resize((width, height), Image.LANCZOS)
    image.save(path)
    return path


def line_chart(values, heading, path, unit="с", color=(180, 83, 9)):
    width, height = 820, 360
    image, draw = new_canvas(width, height)
    box = (70 * SCALE, 45 * SCALE, 790 * SCALE, 300 * SCALE)
    left, top, right, bottom = box
    top_value = max(values) if values else 1.0
    title(draw, width, heading)
    axes(draw, box, f"{top_value:.3g} {unit}")
    if values:
        count = len(values)
        points = []
        for index, value in enumerate(values):
            x = left + (right - left) * (index / max(1, count - 1))
            y = bottom - (bottom - top) * (value / top_value)
            points.append((x, y))
        draw.line(points, fill=color, width=2 * SCALE)
        if count <= 40:
            for x, y in points:
                draw.ellipse([x - 3 * SCALE, y - 3 * SCALE, x + 3 * SCALE, y + 3 * SCALE], fill=color)
    image = image.resize((width, height), Image.LANCZOS)
    image.save(path)
    return path


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    convergence = read_stream("convergence")
    lookups = read_stream("lookup")
    storage = read_stream("storage")
    tunnels = read_stream("tunnel")
    messages = [row for row in read_stream("messages") if row.get("kind") == "message"]

    created = []

    # Рис. 1 — время холодной сходимости по прогонам.
    values = [row["duration_s"] for row in convergence]
    labels = [f"{row['scheme']}-{row['run_index']}" for row in convergence]
    created.append(bar_chart(values, labels, "Время холодной сходимости по прогонам", OUT / "fig1-convergence.png"))

    # Рис. 2 — длительность поиска.
    values = [row["duration_s"] for row in lookups]
    created.append(line_chart(values, "Длительность DHT-поиска по порядку измерений", OUT / "fig2-lookup-duration.png"))

    # Рис. 3 — число RPC на поиск.
    values = [row["rpc_count"] for row in lookups]
    labels = ["" for _ in values]
    created.append(bar_chart(values, labels, "Число RPC на поиск", OUT / "fig3-lookup-rpc.png",
                             unit="RPC", color=(47, 133, 90)))

    # Рис. 4 — end-to-end задержка сообщения.
    values = [row["latency_s"] for row in messages]
    created.append(line_chart(values, "End-to-end задержка сообщения (установленная сессия)",
                              OUT / "fig4-message-latency.png"))

    # Рис. 5 — восстановление после отказа ретранслятора.
    values = [row["recovery_s"] for row in tunnels]
    labels = [str(index + 1) for index in range(len(values))]
    created.append(bar_chart(values, labels, "Время восстановления доставки после отказа ретранслятора",
                             OUT / "fig5-recovery.png", color=(155, 44, 44)))

    # Рис. 6 — задержка чтения после отказа хранителя.
    values = [row["latency_s"] for row in storage]
    labels = [str(index + 1) for index in range(len(values))]
    created.append(bar_chart(values, labels, "Задержка чтения записи после отказа хранителя",
                             OUT / "fig6-holder-read.png", color=(107, 70, 193)))

    for path in created:
        print("создан:", path)

    print("медиана поиска:", statistics.median([row["duration_s"] for row in lookups]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
