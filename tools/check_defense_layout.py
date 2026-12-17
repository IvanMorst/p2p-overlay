"""Проверка вёрстки презентации без рендеринга.

Оценивает, помещается ли текст в свои рамки (по метрике шрифта и кеглю),
и находит пересечения рамок с текстом на одном слайде.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import ImageFont
from pptx import Presentation
from pptx.util import Emu

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "docs" / "Презентация-к-защите.pptx"

EMU_PER_PT = 12700
EMU_PER_IN = 914400
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\calibri.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
]
_font_cache: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}


def font(size_pt: int, bold: bool):
    key = (size_pt, bold)
    if key not in _font_cache:
        path = next((p for p in FONT_CANDIDATES if Path(p).exists()), None)
        if path is None:
            raise SystemExit("нет доступного TTF-шрифта для измерения")
        _font_cache[key] = ImageFont.truetype(path, size_pt)
    return _font_cache[key]


def text_width_pt(text: str, size_pt: int, bold: bool) -> float:
    return font(size_pt, bold).getlength(text)


def wrap_lines(text: str, size_pt: int, bold: bool, width_pt: float) -> int:
    """Число строк при переносе по словам."""
    if not text:
        return 1
    lines = 0
    for hard in text.split("\n"):
        words = hard.split(" ")
        current = ""
        count = 1
        for word in words:
            candidate = word if not current else current + " " + word
            if text_width_pt(candidate, size_pt, bold) <= width_pt or not current:
                current = candidate
            else:
                count += 1
                current = word
        lines += count
    return lines


def shape_text_metrics(shape):
    """(ширина, высота) текста в EMU, максимальный кегль и признак жирности."""
    tf = shape.text_frame
    width_pt = (shape.width - tf.margin_left - tf.margin_right) / EMU_PER_PT
    total_pt = 0.0
    max_size = 0.0
    for para in tf.paragraphs:
        runs = [r for r in para.runs if r.text]
        if not runs:
            total_pt += 8
            continue
        size = max((r.font.size.pt if r.font.size else 18) for r in runs)
        bold = any(bool(r.font.bold) for r in runs)
        text = "".join(r.text for r in runs)
        lines = wrap_lines(text, int(round(size)), bold, width_pt)
        total_pt += lines * size * 1.22
        total_pt += (para.space_after.pt if para.space_after else 0)
        max_size = max(max_size, size)
    height_emu = int(total_pt * EMU_PER_PT)
    return height_emu, max_size


prs = Presentation(PATH)
problems: list[str] = []

for idx, slide in enumerate(prs.slides, start=1):
    print(f"--- slide {idx}")
    boxes = []
    for shape in slide.shapes:
        if shape.has_table:
            tbl = shape.table
            for r, row in enumerate(tbl.rows):
                for c, cell in enumerate(row.cells):
                    col_w = tbl.columns[c].width - cell.margin_left - cell.margin_right
                    row_h = tbl.rows[r].height
                    size = 16
                    bold = c == 0 or r == 0
                    for para in cell.text_frame.paragraphs:
                        for run in para.runs:
                            if run.font.size:
                                size = run.font.size.pt
                                bold = bool(run.font.bold)
                    lines = wrap_lines(cell.text, int(round(size)), bold,
                                       col_w / EMU_PER_PT)
                    need = lines * size * 1.22 * EMU_PER_PT
                    if need > row_h - Emu(20000):
                        problems.append(
                            f"slide {idx}: таблица r{r}c{c} требует {need / EMU_PER_IN:.2f}in "
                            f"при высоте строки {row_h / EMU_PER_IN:.2f}in: {cell.text[:60]!r}"
                        )
            continue
        if not shape.has_text_frame or not shape.text_frame.text.strip():
            continue
        need, size = shape_text_metrics(shape)
        avail = shape.height - shape.text_frame.margin_top - shape.text_frame.margin_bottom
        flag = "OVERFLOW" if need > avail else "ok"
        print(f"   [{flag}] {size:>4.0f}pt need={need / EMU_PER_IN:5.2f}in "
              f"avail={avail / EMU_PER_IN:5.2f}in :: "
              f"{shape.text_frame.text.replace(chr(10), ' / ')[:70]!r}")
        if need > avail:
            problems.append(
                f"slide {idx}: текст не помещается ({need / EMU_PER_IN:.2f}in > "
                f"{avail / EMU_PER_IN:.2f}in): {shape.text_frame.text[:70]!r}"
            )
        boxes.append((shape, need))

    # пересечения рамок с текстом
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, _ = boxes[i]
            b, _ = boxes[j]
            ax2, ay2 = a.left + a.width, a.top + a.height
            bx2, by2 = b.left + b.width, b.top + b.height
            ox = min(ax2, bx2) - max(a.left, b.left)
            oy = min(ay2, by2) - max(a.top, b.top)
            if ox > Emu(60000) and oy > Emu(60000):
                problems.append(
                    f"slide {idx}: пересечение рамок "
                    f"{a.text_frame.text[:28]!r} и {b.text_frame.text[:28]!r} "
                    f"({ox / EMU_PER_IN:.2f}x{oy / EMU_PER_IN:.2f}in)"
                )
    print()

print("PROBLEMS:" if problems else "PROBLEMS: none")
for p in problems:
    print(" -", p)
