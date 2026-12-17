"""Проверка собранной презентации: число слайдов, тексты, таблицы, размеры."""

from __future__ import annotations

import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "docs" / "Презентация-к-защите.pptx"

prs = Presentation(PATH)
print(f"file: {PATH}")
print(f"size: {prs.slide_width} x {prs.slide_height} EMU "
      f"= {prs.slide_width / 914400:.3f} x {prs.slide_height / 914400:.3f} in")
print(f"slides: {len(prs.slides)}")
print()

problems: list[str] = []
for idx, slide in enumerate(prs.slides, start=1):
    texts: list[str] = []
    tables = 0
    shapes = 0
    for shape in slide.shapes:
        shapes += 1
        if shape.has_text_frame and shape.text_frame.text.strip():
            texts.append(shape.text_frame.text.strip())
        if shape.has_table:
            tables += 1
            for row in shape.table.rows:
                texts.append(" | ".join(c.text for c in row.cells))
        # выход за границы слайда
        if shape.left is not None and shape.top is not None:
            right = shape.left + (shape.width or 0)
            bottom = shape.top + (shape.height or 0)
            if right > prs.slide_width + Emu(1000) or bottom > prs.slide_height + Emu(1000):
                problems.append(
                    f"slide {idx}: shape '{shape.shape_type}' выходит за границы "
                    f"(right={right / 914400:.2f}in bottom={bottom / 914400:.2f}in)"
                )
    joined = "\n".join(texts)
    has_why = "Почему так, а не иначе" in joined
    print(f"--- slide {idx}: shapes={shapes}, tables={tables}, why_line={has_why}")
    for t in texts:
        print("   ", t.replace("\n", " / ")[:300])
    print()
    if idx >= 2 and not has_why:
        problems.append(f"slide {idx}: нет строки «Почему так, а не иначе»")

print("PROBLEMS:" if problems else "PROBLEMS: none")
for p in problems:
    print(" -", p)
sys.exit(0)
