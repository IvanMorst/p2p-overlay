"""Сборка пояснительной записки (.docx) курсовой работы.

Источники содержания: пояснительная записка (вне репозитория), docs/EXPERIMENT.md, docs/THREAT-MODEL.md,
docs/COMPLIANCE.md, ARCHITECTURE.md, PROTOCOL.md, README.md, USERGUIDE.md и
сырые данные artifacts/experiment/raw/*.jsonl.
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(r"C:\Users\Ivan Morst\Desktop\DeekKR\python")
DOCS = ROOT / "docs"
IMAGES = DOCS / "images"
OUTPUT = DOCS / "Пояснительная-записка.docx"
RAW = ROOT / "artifacts" / "experiment" / "raw"

BODY_FONT = "Times New Roman"
BODY_SIZE = 14
TABLE_SIZE = 10
CAPTION_SIZE = 12
HEADING1_SIZE = 16
HEADING2_SIZE = 14
FIRST_LINE_INDENT = Cm(1.25)


# --------------------------------------------------------------------- утилиты


def style_run(run, size: int = BODY_SIZE, bold: bool = False, italic: bool = False) -> None:
    run.font.name = BODY_FONT
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), BODY_FONT)


def body_paragraph(doc, text, *, style=None, size=BODY_SIZE, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                   indent=True, spacing=1.5, space_before=0, space_after=0):
    paragraph = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    paragraph.alignment = align
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = FIRST_LINE_INDENT if indent else Cm(0)
    fmt.line_spacing = spacing
    fmt.space_before = Pt(space_before)
    fmt.space_after = Pt(space_after)
    run = paragraph.add_run(text)
    style_run(run, size=size, bold=bold)
    return paragraph


def h1(doc, text):
    paragraph = doc.add_heading(text, level=1)
    paragraph.paragraph_format.space_before = Pt(18)
    paragraph.paragraph_format.space_after = Pt(8)
    for run in paragraph.runs:
        style_run(run, size=HEADING1_SIZE, bold=True)
        run.font.color.rgb = RGBColor(0, 0, 0)
    return paragraph


def h2(doc, text):
    paragraph = doc.add_heading(text, level=2)
    paragraph.paragraph_format.space_before = Pt(12)
    paragraph.paragraph_format.space_after = Pt(6)
    for run in paragraph.runs:
        style_run(run, size=HEADING2_SIZE, bold=True)
        run.font.color.rgb = RGBColor(0, 0, 0)
    return paragraph


def bullet(doc, text):
    paragraph = doc.add_paragraph(style="List Bullet")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Cm(0)
    fmt.left_indent = Cm(1.25)
    fmt.line_spacing = 1.5
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    run = paragraph.add_run(text)
    style_run(run)
    return paragraph


def caption(doc, text):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Cm(0)
    fmt.line_spacing = 1.5
    fmt.space_before = Pt(6)
    fmt.space_after = Pt(3)
    run = paragraph.add_run(text)
    style_run(run, size=CAPTION_SIZE, italic=False)
    return paragraph


def set_cell_width(cell, width_cm: float) -> None:
    cell.width = Cm(width_cm)
    tcpr = cell._tc.get_or_add_tcPr()
    tcw = tcpr.find(qn("w:tcW"))
    if tcw is None:
        tcw = OxmlElement("w:tcW")
        tcpr.append(tcw)
    tcw.set(qn("w:w"), str(int(width_cm * 567)))
    tcw.set(qn("w:type"), "dxa")


def shade_cell(cell, fill: str = "D9D9D9") -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def add_table(doc, header, rows, widths, *, size=TABLE_SIZE, align_center=None):
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    align_center = align_center or []
    for index, title in enumerate(header):
        cell = table.rows[0].cells[index]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.line_spacing = 1.0
        paragraph.paragraph_format.space_before = Pt(1)
        paragraph.paragraph_format.space_after = Pt(1)
        run = paragraph.add_run(title)
        style_run(run, size=size, bold=True)
        shade_cell(cell)
        set_cell_width(cell, widths[index])
    for row_data in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row_data):
            cell = cells[index]
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER if index in align_center else WD_ALIGN_PARAGRAPH.LEFT
            )
            paragraph.paragraph_format.line_spacing = 1.0
            paragraph.paragraph_format.space_before = Pt(1)
            paragraph.paragraph_format.space_after = Pt(1)
            run = paragraph.add_run(str(value))
            style_run(run, size=size)
            set_cell_width(cell, widths[index])
    return table


def add_image(doc, path: Path, width_cm: float = 15.5):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    return paragraph


def code_block(doc, lines):
    for line in lines:
        paragraph = doc.add_paragraph()
        fmt = paragraph.paragraph_format
        fmt.first_line_indent = Cm(0)
        fmt.left_indent = Cm(0.5)
        fmt.line_spacing = 1.0
        fmt.space_before = Pt(0)
        fmt.space_after = Pt(0)
        run = paragraph.add_run(line)
        style_run(run, size=11)
    return None


TOC_ENTRIES: list[tuple[int, str]] = [
    (1, "Содержание"),
    (1, "1. Цель, задачи, объект и предмет"),
    (2, "1.1. Цель работы"),
    (2, "1.2. Задачи работы"),
    (2, "1.3. Объект и предмет исследования"),
    (2, "1.4. Уровень выполнения и проектные ограничения"),
    (1, "2. Сравнение Kademlia с двумя структурированными альтернативами"),
    (1, "3. Сравнение механизмов защиты канала"),
    (1, "4. Модель угроз и границы применимости"),
    (2, "4.1. Активы"),
    (2, "4.2. Обязательные угрозы и противодействия"),
    (2, "4.3. Что работа не обещает"),
    (2, "4.4. Границы доверия"),
    (1, "5. Архитектура и взаимодействие подсистем"),
    (2, "5.1. Состав подсистем"),
    (2, "5.2. Границы модулей"),
    (2, "5.3. Публичный фасад узла"),
    (1, "6. Формат кадра и таблица сообщений протокола"),
    (2, "6.1. Формат кадра"),
    (2, "6.2. Типы сообщений протокола"),
    (2, "6.3. Выбор формата сериализации"),
    (1, "7. Алгоритмы bootstrap, поиска, хранения, refresh и republish"),
    (2, "7.1. Bootstrap"),
    (2, "7.2. Итеративный поиск (lookup)"),
    (2, "7.3. Хранение записей"),
    (2, "7.4. Периодический refresh"),
    (2, "7.5. Переопубликование (republish) и истечение TTL"),
    (1, "8. Формат подписанной DHT-записи и разрешение конфликтов"),
    (2, "8.1. Обязательные проверки записи"),
    (2, "8.2. Разрешение конфликтов и защита от отката"),
    (1, "9. Протокол построения и восстановления туннеля"),
    (2, "9.1. Построение маршрута"),
    (2, "9.2. Передача данных и состояния туннеля"),
    (2, "9.3. End-to-end защита"),
    (2, "9.4. Обнаружение отказа и восстановление"),
    (1, "10. Описание стенда с раздельными графами"),
    (2, "10.1. Разделение графов"),
    (2, "10.2. Наблюдаемые характеристики графов на N = 13"),
    (2, "10.3. Режимы защиты и состав стенда"),
    (1, "11. План эксперимента, факторы, отклики и объём выборки"),
    (2, "11.1. Факторы и фиксированные условия"),
    (2, "11.2. Сценарии, отклики и объём выборки"),
    (2, "11.3. Критерий готовности сети и правило статистики"),
    (1, "12. Результаты эксперимента"),
    (2, "12.1. Объём наблюдений и показатели по конфигурациям"),
    (2, "12.2. Описательные статистики"),
    (2, "12.3. Сырые данные и графики"),
    (1, "13. Обсуждение причин результатов, угрозы валидности и ограничения"),
    (2, "13.1. Интерпретация результатов"),
    (2, "13.2. Угрозы валидности"),
    (2, "13.3. Ограничения работы"),
    (1, "14. Заключение"),
    (1, "15. Список источников"),
    (1, "Приложение А. Перечень сокращений"),
    (1, "Приложение Б. Карта воспроизведения"),
    (1, "Приложение В. Декларация использования ИИ"),
]


def add_toc(doc):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.line_spacing = 1.0
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    begin.set(qn("w:dirty"), "true")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = r'TOC \o "1-2" \h \z \u'
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    for element in (begin, instr, separate):
        run._element.append(element)

    # Предварительное содержимое поля: структура видна сразу после открытия,
    # номера страниц проставляет Word при обновлении поля (F9).
    first = True
    for level, text in TOC_ENTRIES:
        if first:
            entry = paragraph
            first = False
        else:
            entry = doc.add_paragraph()
        entry.paragraph_format.first_line_indent = Cm(0)
        entry.paragraph_format.left_indent = Cm(0.75 * (level - 1))
        entry.paragraph_format.line_spacing = 1.15
        entry.paragraph_format.space_before = Pt(0)
        entry.paragraph_format.space_after = Pt(0)
        entry.alignment = WD_ALIGN_PARAGRAPH.LEFT
        if level == 1:
            entry.paragraph_format.space_before = Pt(4)
        entry_run = entry.add_run(text + "\t")
        style_run(entry_run, size=13 if level == 1 else 12, bold=(level == 1))
        page_run = entry.add_run("—")
        style_run(page_run, size=13 if level == 1 else 12, bold=(level == 1))

    tail = doc.add_paragraph()
    tail.paragraph_format.first_line_indent = Cm(0)
    tail.paragraph_format.line_spacing = 1.0
    end_run = tail.add_run()
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    end_run._element.append(end)

    note = doc.add_paragraph()
    note.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    note.paragraph_format.first_line_indent = FIRST_LINE_INDENT
    note.paragraph_format.line_spacing = 1.5
    note_run = note.add_run(
        "Номера страниц в оглавлении проставляет Word: щелкните оглавление и "
        "выберите «Обновить поле» (или нажмите F9). Структура разделов уже "
        "соответствует стилям «Заголовок 1» и «Заголовок 2»."
    )
    style_run(note_run, size=12)
    return None


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Cm(0)
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instr, end):
        run._element.append(element)
    style_run(run, size=12)


# ------------------------------------------------------------------- документ


def configure_document() -> Document:
    doc = Document()
    section = doc.sections[0]
    section.left_margin = Cm(3)
    section.right_margin = Cm(1.5)
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(BODY_SIZE)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(0)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), BODY_FONT)

    add_page_number(section.footer.paragraphs[0])
    return doc


def title_page(doc):
    lines = [
        ("Министерство науки и высшего образования Российской Федерации", True),
        (
            "ФГБОУ ВО «Владимирский государственный университет "
            "имени Александра Григорьевича и Николая Григорьевича Столетовых»",
            True,
        ),
        ("(ВлГУ)", False),
        ("Кафедра информатики и защиты информации", False),
    ]
    for text, bold in lines:
        body_paragraph(
            doc, text, bold=bold, align=WD_ALIGN_PARAGRAPH.CENTER,
            indent=False, spacing=1.0, space_after=3,
        )
    for _ in range(3):
        body_paragraph(doc, "", indent=False, spacing=1.0)
    body_paragraph(
        doc, "ПОЯСНИТЕЛЬНАЯ ЗАПИСКА", bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, spacing=1.0, space_after=3,
    )
    body_paragraph(
        doc, "к курсовой работе", align=WD_ALIGN_PARAGRAPH.CENTER,
        indent=False, spacing=1.0, space_after=12,
    )
    body_paragraph(
        doc, "«Защищённая оверлейная сеть передачи данных на основе пиринговых протоколов»",
        bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, spacing=1.0, space_after=6,
    )
    body_paragraph(
        doc, "ВЛГУ.100301.001.5.00 ПЗ", bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, spacing=1.0, space_after=18,
    )
    info = [
        "Дисциплина: «Сети и системы передачи информации»",
        "Направление: 10.03.01 «Информационная безопасность»",
        "Студент: Моисеев Иоанн Владимирович, гр. ИБ-123",
        "Руководитель: Матвеева Анна Павловна, к.т.н., доцент кафедры ИЗИ ВлГУ",
        "Срок выполнения: 4.09.2026–25.12.2026",
        "Версия документа: tag v1.0",
    ]
    for line in info:
        body_paragraph(doc, line, align=WD_ALIGN_PARAGRAPH.LEFT, indent=False, spacing=1.0, space_after=3)
    for _ in range(2):
        body_paragraph(doc, "", indent=False, spacing=1.0)
    body_paragraph(
        doc, "Владимир, 2026", align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, spacing=1.0,
    )
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def main() -> int:
    doc = configure_document()

    # ------------------------------------------------------------- титул
    title_page(doc)

    h1(doc, "Содержание")
    add_toc(doc)

    # ------------------------------------------------------------------ 1
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    h1(doc, "1. Цель, задачи, объект и предмет")
    body_paragraph(
        doc,
        "Работа посвящена разработке и экспериментальному исследованию узла "
        "децентрализованной оверлейной сети передачи данных, построенного поверх стека "
        "TCP/IP и не использующего центральный каталог. Ниже зафиксированы цель, "
        "перечень задач, объект и предмет исследования, а также выбранный уровень "
        "выполнения работы.",
    )
    h2(doc, "1.1. Цель работы")
    body_paragraph(
        doc,
        "Цель — разработать и экспериментально исследовать узел децентрализованной "
        "оверлейной P2P-сети поверх стека TCP/IP, обеспечивающий идентификацию без "
        "центрального каталога, распределённый поиск средствами Kademlia DHT, "
        "многопереходную туннельную доставку, аутентифицированную и конфиденциальную "
        "передачу прикладных данных, обработку отказа промежуточного узла и сбор "
        "машинно-читаемых экспериментальных данных.",
    )
    h2(doc, "1.2. Задачи работы")
    for index, text in enumerate(
        [
            "выбрать уровень выполнения и зафиксировать проектное решение до начала реализации;",
            "реализовать транспорт с собственным кадрированием поверх TCP;",
            "реализовать идентичность на Ed25519 и Kademlia DHT с ограниченными k-bucket;",
            "реализовать подписанные адресные записи с TTL и репликацией;",
            "реализовать защищённый канал на TLS 1.3 с взаимной аутентификацией;",
            "реализовать туннель с подтверждением переходов и end-to-end защитой;",
            "провести эксперимент и обработать его результаты.",
        ],
        start=1,
    ):
        body_paragraph(doc, f"{index}) {text}")
    h2(doc, "1.3. Объект и предмет исследования")
    body_paragraph(
        doc,
        "Объект исследования — защищённые децентрализованные оверлейные сети передачи "
        "данных. Предмет — алгоритмы Kademlia DHT, ограниченные таблицы маршрутизации, "
        "распределённое хранение подписанных записей, многопереходная ретрансляция, "
        "аутентифицированные защищённые сессии и устойчивость оверлея к отказам.",
    )
    h2(doc, "1.4. Уровень выполнения и проектные ограничения")
    body_paragraph(
        doc,
        "Работа выполнена на упрощённом уровне: N = 13, K_BUCKET_SIZE = 3, ALPHA = 3, "
        "R = 3 (кворум 2 из 3), не менее двух ретрансляторов в туннеле, TLS 1.3 с "
        "взаимной аутентификацией. Выбор зафиксирован до реализации последующих этапов, "
        "обоснование приведено в ARCHITECTURE.md.",
    )
    add_table(
        doc,
        ["Параметр", "Значение", "Обоснование"],
        [
            ["Уровень", "упрощённый", "закрывает обязательный объём ТЗ; продвинутые пункты оформляются отдельными расширениями"],
            ["Число узлов N", "13", "середина рекомендуемого диапазона 12–15, остаётся ресурс для отказов"],
            ["K_BUCKET_SIZE", "3", "требование упрощённого уровня"],
            ["ALPHA", "3", "фиксировано заданием для обоих уровней"],
            ["R (репликация)", "3, кворум 2", "требование раздела 10.3"],
            ["Ретрансляторов в туннеле", "2", "минимум упрощённого уровня"],
            ["Язык", "Python 3.11+", "читаемость сетевой и криптографической логики, asyncio для параллельных RPC"],
            ["Транспорт", "TCP + собственное кадрирование", "требование раздела 8"],
            ["Сериализация", "CBOR, канонический режим", "бинарность, поддержка bytes, детерминированность для подписей"],
            ["Защита канала", "TLS 1.3, mTLS, привязка ключа к NodeID", "требование раздела 11.2"],
        ],
        widths=[4.5, 4.5, 7.5],
    )
    caption(doc, "Таблица 1 — Проектное решение и его обоснование")

    # ------------------------------------------------------------------ 2
    h1(doc, "2. Сравнение Kademlia с двумя структурированными альтернативами")
    body_paragraph(
        doc,
        "В качестве основы распределённого поиска выбрана Kademlia. Для обоснования "
        "выбора она сопоставлена с двумя структурированными оверлеями — Chord и Pastry. "
        "Сравнение ведётся по метрике близости, способу маршрутизации, структуре таблицы "
        "маршрутизации, характеру знания узла о сети, симметричности путей и устойчивости "
        "к уходу отдельного узла.",
    )
    add_table(
        doc,
        ["Свойство", "Kademlia", "Chord", "Pastry"],
        [
            ["Метрика близости", "XOR: d(a, b) = a ⊕ b, симметрична", "разность по модулю 2^m", "префиксная + числовая близость"],
            ["Маршрутизация", "по префиксу XOR-расстояния, log N шагов", "кольцо + таблица переходов", "кольцо + префиксная таблица"],
            ["Таблица маршрутизации", "k-bucket по битам расстояния", "m переходов + список преемников", "таблица маршрутизации + лист"],
            ["Знание о сети", "узел знает узлы тем лучше, чем они ближе", "равномерно по кольцу", "равномерно + локальность"],
            ["Симметричность путей", "да (метрика симметрична)", "нет", "нет"],
            ["Устойчивость к уходу узла", "определяется размером bucket", "определяется списком преемников", "определяется листом"],
        ],
        widths=[3.4, 5.0, 3.6, 4.5],
        size=9,
    )
    caption(doc, "Таблица 2 — Сравнение Kademlia, Chord и Pastry")
    body_paragraph(
        doc,
        "Kademlia выбрана потому, что XOR-метрика симметрична и даёт однозначный порядок "
        "кандидатов, а k-bucket естественно ограничивает знание узла о сети: именно это "
        "требование проверяется отдельно в критериях невырожденности (раздел 12). Chord "
        "требует поддержания корректности кольца и списков преемников, Pastry — "
        "префиксных таблиц; при N = 13 выигрыш от их свойств не проявляется, а сложность "
        "реализации выше. Дополнительно рассмотрен CAN как альтернатива на основе "
        "многомерного пространства: он также не даёт выигрыша на выбранном масштабе, "
        "поскольку требует поддержания разбиения пространства между узлами.",
    )
    body_paragraph(
        doc,
        "Собственная реализация включает XOR-метрику (dht/xor.py), таблицу k-bucket с "
        "вытеснением по времени последнего наблюдения (dht/routing.py), итеративный поиск "
        "с параллелизмом ALPHA (dht/lookup.py) и RPC-слой PING, FIND_NODE, STORE, "
        "FIND_VALUE (dht/rpc.py, dht/service.py). Готовая сторонняя DHT как основная "
        "реализация не используется.",
    )

    # ------------------------------------------------------------------ 3
    h1(doc, "3. Сравнение механизмов защиты канала")
    body_paragraph(
        doc,
        "Механизмы защиты рассматривались раздельно: сравнивались стандартная защита "
        "канала, самоподписанные сертификаты с закреплением ключа, собственный "
        "протокол установления ключа, пошаговая защита без end-to-end шифрования и "
        "комбинация TLS 1.3 между узлами с отдельной end-to-end сессией поверх туннеля.",
    )
    add_table(
        doc,
        ["Механизм", "Что даёт", "Чего не даёт", "Применимость"],
        [
            [
                "TLS 1.3 + mTLS (выбран)",
                "стандартная проверка цепочки, отсутствие отката версии, отсутствие 0-RTT, forward secrecy",
                "требует PKI; при самоподписанных сертификатах проверка цепочки невозможна без отключения проверок",
                "используется",
            ],
            [
                "Самоподписанные сертификаты с pinning",
                "не нужен удостоверяющий центр",
                "отключение проверки цепочки либо ручное доверие каждому ключу; масштабируется плохо",
                "отклонён",
            ],
            [
                "Собственный AKE (Noise-подобный)",
                "минимум зависимостей, полный контроль транскрипта",
                "требует собственной реализации состава примитивов и защиты от ошибок",
                "продвинутый уровень, не реализован",
            ],
            [
                "Hop-by-hop TLS без end-to-end",
                "защищает каждый участок маршрута",
                "ретранслятор читает прикладной текст",
                "недостаточен по разделу 11.2",
            ],
            [
                "TLS 1.3 между узлами + отдельная e2e-сессия поверх туннеля (выбран)",
                "ретранслятор видит только шифротекст",
                "двойное шифрование даёт накладные расходы",
                "используется",
            ],
        ],
        widths=[3.4, 4.5, 5.2, 3.4],
        size=9,
    )
    caption(doc, "Таблица 3 — Сравнение механизмов защиты канала")
    body_paragraph(
        doc,
        "Режим 0-RTT запрещён: TLS 1.3 не гарантирует для ранних данных межсоединительную "
        "защиту от повтора и полную forward secrecy. Проверка сертификата не отключается: "
        "verify_mode = CERT_REQUIRED; параметр check_hostname = False используется только "
        "потому, что идентичность узла задаётся NodeID, а не доменным именем. Параметр "
        "минимума и максимума версии протокола выставлен в TLSv1_3, поэтому откат версии "
        "невозможен.",
    )

    # ------------------------------------------------------------------ 4
    h1(doc, "4. Модель угроз и границы применимости")
    body_paragraph(
        doc,
        "Модель угроз построена от перечня активов и обязательных угроз раздела 11.1 "
        "задания. Для каждой угрозы указано конкретное противодействие в реализации и "
        "способ проверки. Отдельно зафиксировано, чего работа не обещает. Полное "
        "описание — в docs/THREAT-MODEL.md.",
    )
    h2(doc, "4.1. Активы")
    add_table(
        doc,
        ["Актив", "Где находится", "Почему важен"],
        [
            ["Долговременный закрытый ключ Ed25519", "state_dir/identity/ed25519-private.pem", "определяет NodeID и право публиковать записи"],
            ["Сессионные ключи TLS 1.3", "память процесса, ssl.SSLObject", "защищают межузловой канал"],
            ["Ключи end-to-end сессии", "память процесса инициатора и получателя", "скрывают прикладной текст от ретрансляторов"],
            ["Подписанные адресные записи", "локальные хранилища хранителей", "маршрутизация к узлу по NodeID"],
            ["Содержимое прикладных сообщений", "история узла", "конфиденциальность переписки"],
        ],
        widths=[5.0, 5.5, 6.0],
        size=10,
    )
    caption(doc, "Таблица 4 — Активы, подлежащие защите")
    h2(doc, "4.2. Обязательные угрозы и противодействия")
    add_table(
        doc,
        ["Угроза", "Противодействие", "Проверка"],
        [
            ["Пассивный перехват канала", "TLS 1.3 с AEAD; прикладной текст внутри отдельной e2e-сессии", "artifacts/tls-dump/capture.pcap — маркера в дампе нет; tools/tls_probe.py"],
            ["Активная подмена узла", "взаимная аутентификация: сертификат подписан CA стенда, ключ сертификата повторно хешируется и сверяется с NodeID из HELLO", "test_tls_binding.py::test_inbound_hello_must_match_certificate_identity"],
            ["MITM", "валидный сертификат не позволяет выдать себя за другой узел: для чужого NodeID нужен закрытый ключ владельца", "test_tls_binding.py::test_inbound_certificate_key_must_match_hello_key"],
            ["Модификация кадра", "AEAD TLS: изменение шифротекста или поля рукопожатия приводит к отказу", "test_tls.py::test_tampered_ciphertext_is_rejected, test_tls_binding.py::test_tampered_handshake_record_is_rejected"],
            ["Повтор в текущей сессии", "учёт request_id в пределах соединения; повтор получает ERROR REPLAY_DETECTED без прикладного действия", "test_tls.py::test_replayed_frame_in_session_does_not_repeat_action"],
            ["Повтор из завершённой сессии", "ключи TLS 1.3 у каждого соединения свои; запись прошлой сессии не расшифровывается", "test_tls.py::test_cross_session_replay_is_rejected"],
            ["Подмена DHT-записи", "запись принимается после проверки подписи, связи NodeID с ключом, размера, адресов и TTL; инициатор проверяет её независимо от хранителя", "test_record.py, test_dht_storage.py::test_forged_record_is_rejected_by_holder"],
            ["Откат версии записи", "хранилище отвергает sequence_number меньше сохранённого; поиск сравнивает версии всех ответивших в раунде", "test_storage.py::test_store_rejects_rollback, test_record_freshness.py"],
            ["Отказ ретранслятора", "контроль доступности, состояние DEGRADED, автоматическое перестроение маршрута, журнал состояния каждого перехода", "test_tunnel_recovery.py, tools/scenario_failures.py"],
            ["Повтор прикладного сообщения", "уникальный message_id и ограниченный кэш дедупликации, не зависящий от туннеля", "test_tls_binding.py::test_same_message_id_in_new_tunnel_is_duplicate"],
        ],
        widths=[3.6, 6.6, 6.3],
        size=9,
    )
    caption(doc, "Таблица 5 — Обязательные угрозы, противодействия и проверки")
    h2(doc, "4.3. Что работа не обещает")
    body_paragraph(
        doc,
        "Перечисленные ниже ограничения являются частью результата и обязательно "
        "указываются при оценке работы.",
    )
    for text in [
        "Анонимность относительно глобального наблюдателя не обеспечена: узел аутентифицируется долговременным ключом, NodeID стабилен, а размеры и временные характеристики пакетов не скрываются.",
        "Устойчивость к неограниченной Sybil-атаке отсутствует: стенд не ограничивает число идентичностей, которые может создать противник; анализ Sybil/Eclipse — требование продвинутого уровня.",
        "Скрытие размеров и временных характеристик не реализовано: трафик не выравнивается, задержки не нормализуются.",
        "Защита от анализа трафика ретранслятором ограничена: ретранслятор не видит прикладной текст, но видит tunnel_id, номера кадров, объём и время передачи, а также соседние узлы маршрута.",
        "Компрометация узла равносильна компрометации его ключей: закрытый ключ хранится в файле без пароля (права 0600), аппаратная защита не предусмотрена.",
        "Ключ CA стенда является точкой доверия: его компрометация позволит выпустить сертификат для произвольного открытого ключа. Подделка чужого NodeID всё равно требует закрытого ключа владельца, так как NodeID вычисляется из открытого ключа, а не из имени в сертификате.",
        "Отказ CA означает невозможность новых подключений: списков отзыва и ротации сертификатов нет; сертификат выдаётся на срок certificate_lifetime_days.",
        "Диагностика отказов предполагает IP-достижимость underlay: проверка ретрансляторов выполняется прямыми соединениями, поэтому вывод «узел недоступен» означает лишь отсутствие прямого пути.",
        "Защита от отката времени: свежесть записи проверяется по локальным часам с допуском 60 секунд; при сильном расхождении часов узлы будут отвергать корректные записи.",
        "Производительность не исследовалась как защитное свойство: ограничений на частоту запросов (rate limiting) нет, узел может быть загружен потоком корректных по форме запросов.",
    ]:
        bullet(doc, text)
    h2(doc, "4.4. Границы доверия")
    body_paragraph(
        doc,
        "Ретранслятор находится внутри границы доверия по отношению к маршрутизации: он "
        "видит, что передаёт кадр. При этом он находится вне границы конфиденциальности "
        "прикладных данных: end-to-end сессия между инициатором и получателем для него "
        "непрозрачна. Узлу недоступны ключи соседей, открытый текст другого туннеля и "
        "содержимое чужих end-to-end сессий.",
    )

    # ------------------------------------------------------------------ 5
    h1(doc, "5. Архитектура и взаимодействие подсистем")
    body_paragraph(
        doc,
        "Узел — долгоживущий процесс на Python 3.11+, использующий asyncio. Внешние "
        "связи выполняются по TCP с защитой TLS 1.3. Поверх транспорта работают "
        "подсистемы идентичности, DHT, туннелей, прикладных сервисов и метрик. "
        "Подсистемы взаимодействуют через явные интерфейсы, а прикладной слой не имеет "
        "доступа к k-bucket и локальному хранилищу DHT.",
    )
    h2(doc, "5.1. Состав подсистем")
    add_table(
        doc,
        ["Подсистема", "Назначение", "Модули", "Статус"],
        [
            ["Transport", "TCP, кадрирование, тайм-ауты, сериализация, корреляция RPC", "transport/frame.py, transport/tcp.py, transport/codec.py", "реализовано"],
            ["Identity and Security", "долговременная идентичность, NodeID, HELLO, TLS 1.3, проверка ключа, защита от повторов", "identity.py, peers.py, security/", "реализовано"],
            ["DHT and Discovery", "XOR-метрика, k-bucket с LRU, bootstrap, RPC, итеративный поиск, записи, TTL, репликация", "dht/", "реализовано"],
            ["Tunnel Management", "построение, состояние, передача, контроль, перестроение", "tunnel/", "реализовано"],
            ["Application Services", "текстовые сообщения, подтверждения, история", "app/messages.py", "реализовано"],
            ["Metrics and Experimentation", "события, счётчики, экспорт JSONL/CSV, запись контрольного pcap", "metrics/events.py, metrics/capture.py", "реализовано"],
            ["User Interface", "консольный интерфейс, локальный интерфейс управления", "cli.py, control.py", "реализовано"],
        ],
        widths=[3.6, 6.4, 4.6, 1.9],
        size=9,
    )
    caption(doc, "Таблица 6 — Подсистемы узла")
    h2(doc, "5.2. Границы модулей")
    body_paragraph(
        doc,
        "Модуль transport.frame содержит структуры кадра и словари типов и не выполняет "
        "ввода-вывода; transport.codec реализует канонический CBOR; transport.tcp "
        "предоставляет StreamDecoder, Connection, serve и connect и ничего не знает о DHT, "
        "идентичности и туннелях. Модуль dht.routing хранит таблицу без сетевого "
        "взаимодействия, dht.rpc — клиентская сторона RPC, dht.service — серверная, "
        "dht.lookup — итеративный поиск. Модуль tunnel.route проверяет маршрут и лимиты "
        "без сети, tunnel.manager отвечает за построение, ретрансляцию, состояния и "
        "восстановление, tunnel.e2e поднимает TLS 1.3-сессию поверх туннеля через "
        "ssl.MemoryBIO. Единственная точка сборки подсистем — node.py.",
    )
    h2(doc, "5.3. Публичный фасад узла")
    body_paragraph(
        doc,
        "Прикладной слой обращается к узлу только через фасад: join(bootstrap_peers), "
        "lookup_node(target_node_id), put_record(key, signed_record, ttl), get_record(key), "
        "build_tunnel(destination_node_id, constraints), send_via_tunnel(tunnel_id, payload), "
        "close_tunnel(tunnel_id), get_network_state(). Дополнительно реализованы обёртки "
        "publish_self(), resolve_contact(node_id) и send_message(destination_node_id, text), "
        "которые используют тот же фасад. Прикладной слой не изменяет k-bucket и локальное "
        "хранилище DHT напрямую — это проверяется интеграционными тестами.",
    )

    # ------------------------------------------------------------------ 6
    h1(doc, "6. Формат кадра и таблица сообщений протокола")
    body_paragraph(
        doc,
        "Основной транспорт — TCP. Поскольку TCP передаёт поток байтов и не сохраняет "
        "границы прикладных сообщений, реализовано собственное кадрирование. UDP в "
        "текущей версии не используется.",
    )
    h2(doc, "6.1. Формат кадра")
    body_paragraph(
        doc,
        "Заголовок занимает ровно 24 байта, многобайтовые поля передаются в сетевом "
        "порядке байтов (big-endian). Структура заголовка в коде задана как "
        "struct.Struct(\">BBH16sI\").",
    )
    add_table(
        doc,
        ["Поле", "Смещение", "Размер", "Тип", "Назначение"],
        [
            ["version", "0", "1", "uint8", "версия протокола, сейчас 1"],
            ["type", "1", "1", "uint8", "тип сообщения"],
            ["flags", "2", "2", "uint16", "битовые признаки"],
            ["request_id", "4", "16", "bytes", "сопоставление запроса и ответа, дедупликация"],
            ["payload_length", "20", "4", "uint32", "длина payload в байтах, big-endian"],
            ["payload", "24", "перем.", "bytes", "сериализованные данные либо шифротекст"],
        ],
        widths=[3.2, 2.0, 1.8, 1.8, 7.7],
        align_center=[1, 2, 3],
    )
    caption(doc, "Таблица 7 — Структура заголовка кадра")
    body_paragraph(
        doc,
        "Константа MAX_FRAME_PAYLOAD равна 65 536 байт. Значение payload_length "
        "проверяется до выделения буфера под payload: при превышении поднимается "
        "исключение PayloadTooLarge, соединение закрывается, а узел продолжает работу. "
        "StreamDecoder корректно обрабатывает частичный заголовок, частичный payload, "
        "несколько кадров в одном чтении и разрыв внутри кадра: одно чтение никогда не "
        "считается одним кадром.",
    )
    h2(doc, "6.2. Типы сообщений протокола")
    add_table(
        doc,
        ["Код", "Имя", "Направление", "Назначение"],
        [
            ["0x00", "HELLO", "запрос", "представление узла на новом соединении"],
            ["0x01", "PING", "запрос", "проверка доступности"],
            ["0x02", "PONG", "ответ", "ответ на PING"],
            ["0x03", "HELLO_OK", "ответ", "подтверждение идентичности собеседника"],
            ["0x10", "FIND_NODE_REQUEST", "запрос", "поиск контактов, близких к цели"],
            ["0x11", "FIND_NODE_RESPONSE", "ответ", "список контактов"],
            ["0x20", "STORE_REQUEST", "запрос", "сохранение подписанной записи"],
            ["0x21", "STORE_RESPONSE", "ответ", "подтверждение или отказ хранителя"],
            ["0x30", "FIND_VALUE_REQUEST", "запрос", "поиск значения по ключу"],
            ["0x31", "FIND_VALUE_RESPONSE", "ответ", "значение либо близкие контакты"],
            ["0x40", "TUNNEL_BUILD", "запрос", "построение туннеля"],
            ["0x41", "TUNNEL_BUILD_OK", "ответ", "ретранслятор подтвердил включение"],
            ["0x42", "TUNNEL_BUILD_FAIL", "ответ", "ретранслятор отказал"],
            ["0x43", "TUNNEL_DATA", "запрос", "данные туннеля"],
            ["0x44", "TUNNEL_ACK", "ответ", "подтверждение передачи"],
            ["0x45", "TUNNEL_CLOSE", "запрос", "закрытие туннеля"],
            ["0x50", "APP_MESSAGE", "запрос", "прикладное сообщение"],
            ["0x51", "APP_ACK", "ответ", "подтверждение доставки"],
            ["0x7F", "ERROR", "любой", "ошибка протокола"],
        ],
        widths=[2.0, 5.2, 2.6, 7.7],
        size=9,
        align_center=[0, 2],
    )
    caption(doc, "Таблица 8 — Типы сообщений протокола")
    body_paragraph(
        doc,
        "Ошибки передаются кадром ERROR, полезная нагрузка которого — словарь CBOR "
        "{«code»: целое, «detail»: строка}. Используются коды BAD_VERSION, BAD_TYPE, "
        "PAYLOAD_TOO_LARGE, BAD_PAYLOAD, UNEXPECTED_REQUEST_ID, TIMEOUT, INTERNAL, "
        "IDENTITY_MISMATCH, BAD_RECORD, REPLAY_DETECTED, NOT_FOUND, TUNNEL_FAILED. "
        "Хранитель, отклоняя запись, отвечает причиной отказа в STORE_RESPONSE, а не "
        "кадром ошибки: отказ по TTL, подписи или версии — штатный результат операции, "
        "а не нарушение протокола.",
    )
    h2(doc, "6.3. Выбор формата сериализации")
    body_paragraph(
        doc,
        "Сериализация выполняется в каноническом CBOR: ключи словаря сортируются, числа "
        "кодируются минимальным представлением. Каноничность обязательна для подписи "
        "записей DHT и для детерминированного вычисления NodeID. Сравнение форматов "
        "выполняется скриптом tools/compare_codecs.py по сумме пяти типовых структур "
        "протокола.",
    )
    add_table(
        doc,
        ["Формат", "Размер", "Бинарные данные", "Каноничность", "Валидация"],
        [
            ["JSON", "907 байт", "требует base64", "порядок ключей зависит от порядка вставки", "схема внешняя"],
            ["MessagePack", "669 байт", "есть bin", "не задана спецификацией", "схема внешняя"],
            ["CBOR (канонический)", "669 байт", "есть bytes", "задана в RFC 8949, § 4.2", "схема внешняя"],
        ],
        widths=[3.4, 2.2, 3.0, 5.4, 2.5],
        size=10,
    )
    caption(doc, "Таблица 9 — Сравнение форматов сериализации")
    body_paragraph(
        doc,
        "CBOR и MessagePack дают одинаковый размер на этих структурах — на 27 % меньше, "
        "чем JSON, — но канонический режим CBOR гарантирует одинаковые байты для "
        "одинаковых логических структур, а MessagePack этого не гарантирует: порядок "
        "ключей и представление чисел зависят от реализации. Для подписи записей DHT и "
        "детерминированного NodeID это решающее различие, поэтому выбран CBOR.",
    )

    # ------------------------------------------------------------------ 7
    h1(doc, "7. Алгоритмы bootstrap, поиска, хранения, refresh и republish")
    body_paragraph(
        doc,
        "Ниже описаны пять алгоритмов, определяющих поведение узла в оверлее. Для "
        "каждого указано назначение, порядок действий и условия завершения.",
    )
    h2(doc, "7.1. Bootstrap")
    body_paragraph(
        doc,
        "Присоединение выполняется методом join([адреса]): узел соединяется с "
        "начальными адресами, обменивается кадрами HELLO и HELLO_OK, обучается первому "
        "контакту, выполняет self-lookup и публикует собственную адресную запись. Схемы "
        "star, ring, tree и multi-seed различаются только набором начальных адресов; в "
        "схеме ring кольцо замыкается, то есть последний узел становится bootstrap-узлом "
        "для первого. Bootstrap-контакт, для которого известен только адрес, допускается "
        "лишь при allow_bootstrap_trust = true; во всех остальных случаях ожидаемый "
        "NodeID известен из записи DHT и сверяется.",
    )
    h2(doc, "7.2. Итеративный поиск (lookup)")
    body_paragraph(
        doc,
        "Поиск ведётся итеративно: поддерживается пул кандидатов, за одну итерацию "
        "выполняется до ALPHA параллельных запросов, ответы объединяются с текущим "
        "пулом. Недоступный кандидат исключается из рабочего набора и не считается "
        "обойдённым. Поиск завершается, когда все k ближайших доступных кандидатов "
        "опрошены либо когда неопрошенных кандидатов не осталось. Серверная сторона "
        "ограничивает параметр count значением K_BUCKET_SIZE и возвращает не более "
        "K_BUCKET_SIZE валидных контактов в порядке возрастания XOR-расстояния до цели.",
    )
    h2(doc, "7.3. Хранение записей")
    body_paragraph(
        doc,
        "Запрос STORE принимается только после полной проверки записи. Кворум "
        "считается по хранителям: операция успешна при не менее чем двух подтверждениях "
        "из трёх (store_success_acks = 2 при replication_factor = 3); локальная копия "
        "владельца в кворум не входит. При поиске сравниваются версии всех ответивших в "
        "раунде, и используется запись с наибольшим sequence_number.",
    )
    h2(doc, "7.4. Периодический refresh")
    body_paragraph(
        doc,
        "Узел периодически выполняет поиск по случайным целям в зонах k-bucket. Цель "
        "строится через расстояние (d = 2^i + low) и потому гарантированно попадает в "
        "запрошенный bucket. Опрашиваются в том числе пустые bucket-зоны узла, что "
        "поддерживает актуальность знания о дальних частях пространства идентификаторов "
        "без обращения к полному реестру узлов.",
    )
    h2(doc, "7.5. Переопубликование (republish) и истечение TTL")
    body_paragraph(
        doc,
        "Владелец переопубликовывает запись с интервалом record_ttl_seconds × "
        "republish_fraction, не превышающим половины TTL, увеличивая sequence_number при "
        "каждой публикации. Истёкшие записи удаляются из хранилища и не выдаются по "
        "FIND_VALUE. Найденная валидная запись сохраняется и инициатором поиска, что "
        "увеличивает число хранителей без ручного вмешательства.",
    )
    add_table(
        doc,
        ["Алгоритм", "Условие завершения / успеха", "Ключевые параметры"],
        [
            ["bootstrap", "self-lookup завершён, своя запись опубликована", "bootstrap_peers, схема star/ring/tree/multi-seed"],
            ["lookup", "все k ближайших доступных опрошены либо неопрошенных нет", "ALPHA = 3, K_BUCKET_SIZE = 3, request_timeout"],
            ["хранение (STORE)", "не менее 2 подтверждений от 3 хранителей", "R = 3, store_success_acks = 2"],
            ["refresh", "поиск по случайной цели в зоне bucket выполнен", "refresh_interval_seconds = 60"],
            ["republish", "запись переопубликована с большим sequence_number", "record_ttl_seconds = 180, republish_fraction = 0.5"],
        ],
        widths=[3.0, 7.0, 6.5],
        size=10,
    )
    caption(doc, "Таблица 10 — Алгоритмы и их условия завершения")

    # ------------------------------------------------------------------ 8
    h1(doc, "8. Формат подписанной DHT-записи и разрешение конфликтов")
    body_paragraph(
        doc,
        "Адресная запись узла (NodeRecord) — единственный объект, который хранится в "
        "DHT и позволяет найти узел по его идентификатору. Запись самоподписанная: "
        "хранитель не может подменить содержимое, не имея закрытого ключа владельца.",
    )
    add_table(
        doc,
        ["Поле", "Тип", "Назначение"],
        [
            ["node_id", "bytes(32)", "идентификатор владельца записи"],
            ["identity_public_key", "bytes(44)", "DER SubjectPublicKeyInfo открытого ключа Ed25519"],
            ["addresses", "список объектов", "пары host и port, по которым узел доступен"],
            ["sequence_number", "uint", "монотонно возрастающий номер версии записи"],
            ["issued_at", "uint", "время выпуска, unix time в секундах"],
            ["expires_at", "uint", "время истечения, unix time в секундах"],
            ["signature", "bytes(64)", "подпись Ed25519 по каноническим байтам"],
        ],
        widths=[4.6, 2.8, 9.1],
    )
    caption(doc, "Таблица 11 — Структура подписанной адресной записи")
    body_paragraph(
        doc,
        "Каноническое представление — канонический CBOR без поля signature. Подпись "
        "Ed25519 вычисляется ровно по этим байтам и покрывает все остальные поля, включая "
        "список адресов и оба времени. Ключ хранения и поиска записи вычисляется как "
        "record_key = SHA-256(\"node:\" || NodeID). Размер канонических подписываемых "
        "байтов — 196, всей записи с подписью — 272 байта.",
    )
    h2(doc, "8.1. Обязательные проверки записи")
    body_paragraph(
        doc,
        "Проверки выполняются дважды: хранителем при приёме STORE и инициатором при "
        "разборе ответа FIND_VALUE. Инициатор проверяет найденное значение независимо "
        "от хранителя; запись, не прошедшую проверку, он отбрасывает и продолжает поиск "
        "без этого узла.",
    )
    add_table(
        doc,
        ["Проверка", "Отказ"],
        [
            ["длина node_id равна разрядности сети", "MalformedRecord"],
            ["NodeID = SHA-256(identity_public_key)", "RecordIdentityMismatch"],
            ["подпись по каноническим байтам", "BadRecordSignature"],
            ["размер закодированной записи не превышает max_record_bytes", "RecordTooLarge"],
            ["число адресов от 1 до max_addresses, формат host и port", "BadAddress"],
            ["issued_at ≤ now + 60 и expires_at > now", "NotYetValidRecord, ExpiredRecord"],
            ["expires_at > issued_at, TTL ≤ 4 × record_ttl_seconds", "NotYetValidRecord"],
            ["key = record_key", "RecordError"],
            ["sequence_number не меньше сохранённого", "StaleRecord"],
        ],
        widths=[9.5, 7.0],
        size=10,
    )
    caption(doc, "Таблица 12 — Обязательные проверки адресной записи")
    h2(doc, "8.2. Разрешение конфликтов и защита от отката")
    body_paragraph(
        doc,
        "Из нескольких валидных записей одного владельца используется запись с "
        "наибольшим sequence_number. Запись с меньшим номером считается попыткой отката "
        "и отвергается хранилищем. Запись с тем же номером, но другим содержимым также "
        "отклоняется. При поиске инициатор сравнивает версии всех ответивших в раунде, "
        "поэтому даже расхождение реплик не приводит к выдаче устаревших адресов.",
    )

    # ------------------------------------------------------------------ 9
    h1(doc, "9. Протокол построения и восстановления туннеля")
    body_paragraph(
        doc,
        "Туннель — зафиксированная последовательность различных узлов от инициатора к "
        "получателю. Инициатор и получатель промежуточными узлами не считаются. Маршрут "
        "передаётся целиком в первом кадре TUNNEL_BUILD, поэтому каждый ретранслятор "
        "видит только свой индекс и следующий переход.",
    )
    h2(doc, "9.1. Построение маршрута")
    body_paragraph(
        doc,
        "Построение рекурсивное: кадр TUNNEL_BUILD идёт по цепочке, а TUNNEL_BUILD_OK "
        "возвращается тем же путём, поэтому успех означает подтверждение каждого "
        "перехода. Ретранслятор проверяет маршрут: отсутствие дубликатов и петель, "
        "лимит max_hops, минимальное число ретрансляторов и положительный TTL. Адрес "
        "следующего перехода берётся из проверенного контакта таблицы маршрутизации, а "
        "при подключении NodeID сверяется с сертификатом TLS, поэтому инициатор не может "
        "направить трафик не тому узлу. Прямая доставка получателю не используется: при "
        "нехватке ретрансляторов операция завершается ошибкой "
        "(allow_direct_fallback = false).",
    )
    h2(doc, "9.2. Передача данных и состояния туннеля")
    body_paragraph(
        doc,
        "Данные идут кадрами TUNNEL_DATA в обе стороны: ретранслятор запоминает "
        "входящее соединение и пересылает кадр на противоположную сторону цепочки, не "
        "интерпретируя payload. Получатель подтверждает каждый кадр кадром TUNNEL_ACK.",
    )
    add_table(
        doc,
        ["Состояние", "Событие перехода"],
        [
            ["BUILDING", "отправлен TUNNEL_BUILD"],
            ["ACTIVE", "получен TUNNEL_BUILD_OK, end-to-end рукопожатие завершено"],
            ["DEGRADED", "нет подтверждения на пробный кадр, ошибка доставки, обрыв входящего соединения"],
            ["CLOSING", "вызван close_tunnel"],
            ["DEAD", "туннель закрыт или перестроен"],
        ],
        widths=[4.0, 12.5],
    )
    caption(doc, "Таблица 13 — Состояния туннеля")
    h2(doc, "9.3. End-to-end защита")
    body_paragraph(
        doc,
        "Между инициатором и получателем устанавливается отдельная сессия TLS 1.3 через "
        "ssl.MemoryBIO, записи которой пересылаются как полезная нагрузка туннеля. "
        "Ретранслятор видит только tunnel_id, номер кадра и шифротекст. Ключ сертификата "
        "получателя сверяется с ожидаемым NodeID, поэтому подмена конечной точки не "
        "проходит.",
    )
    h2(doc, "9.4. Обнаружение отказа и восстановление")
    body_paragraph(
        doc,
        "Если подтверждение не пришло за два интервала tunnel_health_interval_seconds, "
        "менеджер отправляет пробный пустой кадр и ждёт TUNNEL_ACK в течение "
        "tunnel_data_timeout_seconds. Отсутствие ответа переводит туннель в состояние "
        "DEGRADED, а следующая отправка автоматически строит новый маршрут, исключая "
        "отказавший ретранслятор. Перед перестроением каждый узел маршрута проверяется "
        "отдельно, поэтому из рабочего набора исключаются только недоступные "
        "ретрансляторы, а исправные узлы цепочки сохраняются. Журнал фактической "
        "последовательности узлов хранится в самом туннеле (hops, events) и выгружается "
        "в get_network_state()[\"tunnels\"].",
    )

    # ----------------------------------------------------------------- 10
    h1(doc, "10. Описание стенда с раздельными графами")
    body_paragraph(
        doc,
        "Стенд представляет собой N независимых узлов, каждый из которых имеет "
        "отдельные ключи, порт, таблицу маршрутизации, локальное хранилище, журнал и "
        "независимый жизненный цикл. Эксперимент выполнен на N = 13. Развёртывание "
        "оформлено независимыми процессами (tools/run_lab.py); в тестах используется "
        "стенд в одном процессе (tests/lab.py).",
    )
    h2(doc, "10.1. Разделение графов")
    body_paragraph(
        doc,
        "В работе разделяются четыре графа. Их смешение дало бы неверную "
        "интерпретацию результата, поэтому каждый граф наблюдается своим средством.",
    )
    add_table(
        doc,
        ["Граф", "Что это в работе", "Где наблюдается"],
        [
            ["Underlay", "IP-достижимость процессов стенда; соединения не ограничиваются", "tools/run_lab.py, таблица контактов"],
            ["Bootstrap", "начальные адреса, известные узлу при присоединении", "[network] bootstrap_peers; схемы star, ring, tree, multi-seed"],
            ["DHT-overlay", "контакты, реально лежащие в k-bucket после discovery и refresh", "overlay table --full, raw/buckets-*.json"],
            ["Туннельный маршрут", "последовательность ретрансляторов прикладной передачи", "overlay tunnels, raw/messages.jsonl"],
        ],
        widths=[3.0, 7.2, 6.3],
        size=10,
    )
    caption(doc, "Таблица 14 — Четыре графа стенда и средства их наблюдения")
    body_paragraph(
        doc,
        "Путь DHT-поиска туннелем не считается: туннель — заранее построенная цепочка "
        "ретрансляторов, по которой идёт прикладная передача. Схемы star, ring, tree и "
        "multi-seed — это схемы bootstrap, а не физические топологии; ограниченный "
        "underlay (эмуляция задержек и потерь средствами tc/netem) в работе не "
        "применялся, поэтому все узлы обладают полной IP-достижимостью друг друга.",
    )
    h2(doc, "10.2. Наблюдаемые характеристики графов на N = 13")
    body_paragraph(
        doc,
        "Ниже приведены фактически наблюдавшиеся характеристики. Число контактов в "
        "k-bucket взято из сырых данных (artifacts/experiment/raw/convergence.jsonl, "
        "поле contacts), число узлов — 13. Граф underlay на одной машине задан явно: "
        "все 13 узлов достижимы друг от друга по петлевому интерфейсу, поэтому число "
        "потенциальных связей underlay равно 12 для каждого узла.",
    )
    add_table(
        doc,
        ["Граф", "Наблюдение на N = 13"],
        [
            ["Underlay", "полная IP-связность: каждый узел достижим напрямую, ограничений нет"],
            ["Bootstrap", "star — все узлы получают один начальный адрес; ring — каждый узел получает предыдущий, кольцо замыкается"],
            ["DHT-overlay", "6–12 контактов на узел; максимум по всем 10 прогонам — 12 при N − 1 = 12; узел не хранит полного списка узлов"],
            ["Туннельный маршрут", "4 узла в записи маршрута (инициатор, 2 ретранслятора, получатель); 2 промежуточных перехода"],
        ],
        widths=[3.4, 13.1],
        size=10,
    )
    caption(doc, "Таблица 15 — Характеристики графов, наблюдавшиеся в эксперименте")
    body_paragraph(
        doc,
        "Раздельные графы проявляются и в артефактах: содержимое отдельных k-bucket "
        "выгружается по каждому узлу в raw/buckets-*.json (N узлов × 256 bucket), "
        "поэтому отчёт показывает распределение контактов по bucket, а не только "
        "суммарное число. Маршрут туннеля фиксируется в raw/messages.jsonl и доступен "
        "командой overlay tunnels. Никакой полный реестр NodeID → адрес в системе не "
        "ведётся: поиск использует только k-bucket.",
    )
    h2(doc, "10.3. Режимы защиты и состав стенда")
    add_table(
        doc,
        ["Элемент стенда", "Значение"],
        [
            ["Число узлов N", "13"],
            ["K_BUCKET_SIZE / ALPHA", "3 / 3"],
            ["R (репликация) / кворум", "3 / 2 из 3"],
            ["Ретрансляторов в туннеле", "2 (минимум и максимум равны 2 в эксперименте)"],
            ["record_ttl_seconds", "180"],
            ["refresh_interval_seconds", "60"],
            ["request_timeout / connect_timeout", "2,0 с / 2,0 с (конфигурация эксперимента)"],
            ["tunnel_build_timeout / tunnel_data_timeout", "6,0 с / 2,0 с"],
            ["tunnel_health_interval", "1,0 с"],
            ["Защита канала", "TLS 1.3, взаимная аутентификация, привязка ключа к NodeID"],
            ["Окружение прогона", "Windows-10-10.0.19045-SP0, Python 3.13.1, seed = 1"],
            ["Версия кода", "коммит 4bb481e5fb78a7c886d1766863caf84e1551bf41 (рабочее дерево изменено)"],
            ["Длительность полного прогона", "100,589 с"],
        ],
        widths=[6.5, 10.0],
        size=10,
    )
    caption(doc, "Таблица 16 — Состав и параметры стенда")
    body_paragraph(
        doc,
        "Эксперимент разворачивает узел в режиме TLS 1.3; режим plain существует только "
        "для изолированных тестов транспорта и DHT, явно помечается в журнале и метриках "
        "и в приёмочных сценариях не используется. Стенд занимает порты 7100+ и 9100+, "
        "чтобы не пересекаться с демонстрационными конфигурациями.",
    )

    # ----------------------------------------------------------------- 11
    h1(doc, "11. План эксперимента, факторы, отклики и объём выборки")
    body_paragraph(
        doc,
        "План закрывает раздел 15 задания: зафиксированы изменяемый фактор, отклики, "
        "объём выборки и правило вывода квантилей. Условие «одновременно изменяется "
        "только один фактор» выполнено: сравнение bootstrap-схем идёт при неизменных N, "
        "k, ALPHA, R, тайм-аутах и критерии готовности.",
    )
    h2(doc, "11.1. Факторы и фиксированные условия")
    add_table(
        doc,
        ["Параметр", "Значение", "Изменяется?"],
        [
            ["N (число узлов)", "13", "нет"],
            ["K_BUCKET_SIZE", "3", "нет"],
            ["ALPHA", "3", "нет"],
            ["R (репликация)", "3, кворум 2", "нет"],
            ["Ретрансляторов в туннеле", "2", "нет"],
            ["record_ttl_seconds", "180", "нет"],
            ["Тайм-ауты (request, connect)", "2 с", "нет"],
            ["Защита канала", "TLS 1.3, mTLS", "нет"],
            ["Bootstrap-схема", "star, ring", "да — единственный изменяемый фактор"],
        ],
        widths=[6.0, 6.0, 4.5],
        size=10,
    )
    caption(doc, "Таблица 17 — Факторы эксперимента")
    h2(doc, "11.2. Сценарии, отклики и объём выборки")
    add_table(
        doc,
        ["№", "Сценарий", "Отклики", "Объём", "Команда"],
        [
            ["1", "холодный запуск и сходимость", "время сходимости", "5 запусков на схему", "tools/run_experiment.py"],
            ["2", "FIND_NODE для отсутствующей цели", "длительность, RPC, итерации, доля успеха", "30 поисков на схему", "там же"],
            ["3", "STORE и FIND_VALUE с репликацией", "подтверждения, число хранителей", "5 инъекций на схему", "там же"],
            ["4", "отказ хранителя и повторный FIND_VALUE", "задержка чтения, валидность записи", "5 инъекций на схему", "там же"],
            ["5", "отказ кандидата поиска", "доля успеха, исключение недоступного", "в сценарии отказов", "tools/scenario_failures.py"],
            ["6", "построение туннеля и передача сообщения", "время построения, end-to-end задержка", "30 сообщений на схему", "tools/run_experiment.py"],
            ["7", "отказ активного ретранслятора", "время восстановления, новый маршрут", "5 инъекций на схему", "там же"],
            ["8", "негативные криптографические и replay-тесты", "доля отклонённых", "10 проверок", "pytest tests/negative, test_tls_binding.py"],
            ["9", "сравнение bootstrap-схем", "все перечисленные отклики", "2 схемы", "tools/run_experiment.py"],
        ],
        widths=[0.9, 4.4, 4.6, 3.2, 4.4],
        size=9,
        align_center=[0],
    )
    caption(doc, "Таблица 18 — Сценарии эксперимента и объём выборки")
    body_paragraph(
        doc,
        "Сценарий 10 (ограниченный underlay средствами tc/netem) относится к "
        "продвинутому уровню и в работе не выполнялся — данные по нему не собирались. "
        "Итоговый объём наблюдений: 10 запусков сходимости (5 на схему), 60 поисков "
        "(30 на схему), 10 инъекций отказа хранителя (5 на схему), 10 инъекций отказа "
        "ретранслятора (5 на схему), 60 передач прикладного сообщения (30 на схему) и "
        "2 наблюдения времени построения туннеля.",
    )
    h2(doc, "11.3. Критерий готовности сети и правило статистики")
    body_paragraph(
        doc,
        "Критерий готовности сети: два последовательных контрольных раунда дают не "
        "менее 95 % успешных поисков, а суммарное число контактов в таблицах изменяется "
        "не более чем на 10 %. Для всех 10 запусков сходимости зафиксированы 3 раунда и "
        "итоговая доля успешных поисков 1,0.",
    )
    body_paragraph(
        doc,
        "Квантили выводятся по правилу раздела 15.3: p95 приводится только при не менее "
        "чем 20 наблюдениях, p99 по малым выборкам не используется. Выбросы не "
        "удалялись. Поэтому для времени построения туннеля (2 наблюдения) и для времени "
        "восстановления (10 наблюдений) в таблицах стоит прочерк, а значения приводятся "
        "как ориентир.",
    )

    # ----------------------------------------------------------------- 12
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    h1(doc, "12. Результаты эксперимента")
    body_paragraph(
        doc,
        "Все значения получены из сырых файлов artifacts/experiment/raw/*.jsonl "
        "скриптом tools/analyze_results.py; графики построены из тех же файлов. Ни одно "
        "значение в этом разделе не вводилось вручную.",
    )
    h2(doc, "12.1. Объём наблюдений и показатели по конфигурациям")
    add_table(
        doc,
        ["Поток данных", "Записей"],
        [
            ["convergence (сходимость)", "10"],
            ["lookup (поиски)", "60"],
            ["storage (хранение и отказ хранителя)", "10"],
            ["tunnel (отказы ретранслятора)", "10"],
            ["messages (построение туннеля и сообщения)", "62"],
        ],
        widths=[10.0, 3.0],
        size=10,
        align_center=[1],
    )
    caption(doc, "Таблица 19 — Объём наблюдений по потокам данных")
    add_table(
        doc,
        ["Показатель", "star", "ring"],
        [
            ["Прогонов сходимости", "5", "5"],
            ["Доля сошедшихся", "1,0", "1,0"],
            ["Поисков", "30", "30"],
            ["Доля успешных поисков", "1,0", "1,0"],
            ["Доля поисков через промежуточный узел", "1,0", "1,0"],
            ["Доля целей, отсутствовавших в начале поиска", "1,0", "1,0"],
            ["Отказов хранителя", "5", "5"],
            ["Доля успешных чтений после отказа", "1,0", "1,0"],
            ["Отказов ретранслятора", "5", "5"],
            ["Доля успешных восстановлений", "1,0", "1,0"],
            ["Сообщений", "30", "30"],
            ["Доля доставленных", "1,0", "1,0"],
        ],
        widths=[9.0, 3.0, 3.0],
        size=10,
        align_center=[1, 2],
    )
    caption(doc, "Таблица 20 — Показатели по конфигурациям bootstrap")
    h2(doc, "12.2. Описательные статистики")
    add_table(
        doc,
        ["Метрика", "Единица", "Объём", "Минимум", "Максимум", "Медиана", "Среднее", "p95"],
        [
            ["время холодной сходимости", "с", "10", "0,349", "0,643", "0,463", "0,477", "—"],
            ["длительность DHT-поиска", "с", "60", "0,0067", "0,0315", "0,0093", "0,0109", "0,0169"],
            ["число RPC на поиск", "шт", "60", "4", "8", "5", "5,17", "6"],
            ["число итераций на поиск", "шт", "60", "2", "3", "2", "2,02", "2"],
            ["время построения туннеля", "с", "2", "0,0115", "0,0339", "0,0227", "0,0227", "—"],
            ["end-to-end задержка сообщения", "с", "60", "0,0013", "0,0042", "0,0014", "0,0016", "0,0020"],
            ["время восстановления после отказа", "с", "10", "4,03", "6,08", "4,07", "4,66", "—"],
            ["задержка чтения после отказа хранителя", "с", "10", "0,0022", "2,01", "0,0156", "0,809", "—"],
            ["ожидание подтверждения доставки", "с", "10", "4,03", "4,09", "4,06", "4,06", "—"],
        ],
        widths=[4.3, 1.5, 1.4, 1.7, 1.7, 1.7, 1.7, 1.5],
        size=9,
        align_center=[1, 2, 3, 4, 5, 6, 7],
    )
    caption(doc, "Таблица 21 — Описательные статистики по обязательным метрикам")
    body_paragraph(
        doc,
        "Прочерк в столбце p95 означает, что наблюдений меньше 20 и квантиль по правилу "
        "раздела 15.3 не приводится. Медиана времени холодной сходимости составила "
        "0,46 с, медиана длительности поиска — 9,3 мс, медиана end-to-end задержки "
        "сообщения — 1,4 мс, медиана времени восстановления после отказа ретранслятора — "
        "4,07 с, медиана задержки чтения после отказа хранителя — 15,6 мс.",
    )
    h2(doc, "12.3. Сырые данные и графики")
    body_paragraph(
        doc,
        "Сырые наблюдения хранятся по одному событию на строку в файлах "
        "artifacts/experiment/raw/*.jsonl и дублируются в CSV. Полный состав артефактов: "
        "manifest.json (версия кода, конфигурация, seed, временная база), "
        "raw/convergence.jsonl, raw/lookup.jsonl, raw/storage.jsonl, raw/tunnel.jsonl, "
        "raw/messages.jsonl, raw/buckets-*.json, analysis/summary.md и "
        "analysis/charts/*.svg. Ниже приведены графики, построенные из этих файлов.",
    )
    figures = [
        ("fig1-convergence.png", "Рисунок 1 — Время холодной сходимости по 10 прогонам (5 на каждую схему)"),
        ("fig2-lookup-duration.png", "Рисунок 2 — Длительность DHT-поиска по 60 измерениям"),
        ("fig3-lookup-rpc.png", "Рисунок 3 — Число RPC на один поиск (60 измерений)"),
        ("fig4-message-latency.png", "Рисунок 4 — End-to-end задержка сообщения по 60 наблюдениям"),
        ("fig5-recovery.png", "Рисунок 5 — Время восстановления доставки после отказа ретранслятора (10 инъекций)"),
        ("fig6-holder-read.png", "Рисунок 6 — Задержка чтения записи после отказа хранителя (10 инъекций)"),
    ]
    for name, text in figures:
        add_image(doc, IMAGES / name)
        caption(doc, text)
    body_paragraph(
        doc,
        "Отдельно проверена невырожденность DHT. Полный реестр NodeID → адрес в системе "
        "отсутствует: поиск использует только k-bucket (dht/lookup.py). В каждом из "
        "10 прогонов доля узлов, имеющих менее N − 1 контактов, составила не менее "
        "92,31 % при требуемых 80 %; в 9 прогонах из 10 эта доля равна 100 %. "
        "Максимальное наблюдённое число контактов одного узла — 12 при N − 1 = 12 "
        "(прогон star, запуск 1), минимальное по прогонам — 6. Во всех 60 контрольных "
        "поисках цель отсутствовала в таблице инициатора в начале поиска, и все 60 "
        "поисков прошли через промежуточный DHT-узел.",
    )

    # ----------------------------------------------------------------- 13
    h1(doc, "13. Обсуждение причин результатов, угрозы валидности и ограничения")
    h2(doc, "13.1. Интерпретация результатов")
    for text in [
        "Сходимость быстрая и стабильная: все 10 запусков сошлись менее чем за 0,7 с, "
        "различие схем лежит в пределах разброса (медианы 0,46 с против 0,52 с, "
        "перекрывающиеся диапазоны). При N = 13 сам bootstrap-граф перестаёт определять "
        "структуру DHT после первых же self-lookup.",
        "Поиск невырожден: 100 % контрольных поисков успешны, каждый прошёл через "
        "промежуточный узел, при этом ни один инициатор не располагал целевым контактом "
        "до начала поиска. Медиана 5 RPC и 2 итерации согласуется с теоретической "
        "оценкой O(log N) для Kademlia при N = 13.",
        "Задержка прикладного сообщения определяется локальным стендом: медиана 1,4 мс "
        "при p95 2,0 мс. Это задержка по уже установленной сессии — рукопожатие TLS и "
        "построение туннеля в неё не входят. Построение туннеля занимает около 23 мс, но "
        "наблюдений всего два, поэтому значение приведено только как ориентир.",
        "Восстановление после отказа ретранслятора занимает около 4 с и определяется "
        "тайм-аутом ожидания подтверждения (2 с), а не временем построения нового "
        "маршрута: система сначала фиксирует отсутствие подтверждения, затем "
        "диагностирует маршрут и строит новый. Медиана 4,07 с при разбросе 4,03–6,08 с.",
        "Отказ хранителя в большинстве случаев незаметен для читателя (медиана 15,6 мс). "
        "Единственное наблюдение на 2,01 с совпало с тайм-аутом запроса к остановленному "
        "хранителю: это ожидаемая плата за попытку обратиться к недоступному узлу, "
        "повторный поиск по оставшимся репликам дал верную запись.",
    ]:
        bullet(doc, text)
    h2(doc, "13.2. Угрозы валидности")
    for text in [
        "Масштаб стенда. Все узлы работают на одной машине — в одном процессе "
        "(tests/lab.py) либо в независимых процессах (tools/run_lab.py). Измеренные "
        "задержки характеризуют вычислительный узел, а не сеть; для оценки сетевых "
        "эффектов нужен ограниченный underlay (tc/netem), который не применялся. "
        "Сетевые задержки, потери и переупорядочивание не измерялись — данные не "
        "собирались.",
        "Малая выборка для построения туннеля: наблюдений два, поэтому p95 не "
        "приводится, а значение используется только как ориентир.",
        "Время восстановления зависит от настройки тайм-аута: указанные 4 с — следствие "
        "tunnel_data_timeout_seconds = 2 в конфигурации эксперимента, а не свойство "
        "алгоритма. При меньшем тайм-ауте обнаружение отказа ускорится ценой роста "
        "ложных срабатываний на медленном канале.",
        "Динамика сети не исследовалась: все измерения сделаны на неизменной "
        "конфигурации, поведение при непрерывном присоединении и уходе узлов не "
        "проверялось.",
        "Сравнение схем при N = 13 малоинформативно: для содержательного сравнения star "
        "и ring нужны больший N и ограниченный underlay, иначе различие схем маскируется "
        "полной IP-связностью.",
        "Данные одного прогона с максимумом контактов 12 (доля узлов ниже N − 1 равна "
        "92,31 %) показывают, что критерий невырожденности выполняется с запасом, но не "
        "гарантирован при каждом запуске: разброс по прогонам существует.",
    ]:
        bullet(doc, text)
    h2(doc, "13.3. Ограничения работы")
    body_paragraph(
        doc,
        "Уровень выполнения — упрощённый. Собственный протокол установления ключа, "
        "передача файлов, ограниченный underlay, пул из нескольких туннелей и "
        "профилирование ретрансляторов не реализованы: это требования продвинутого "
        "уровня. Развёртывание выполнено независимыми процессами, а не контейнерами. "
        "Работа не даёт утверждений об анонимности, масштабируемости и стойкости к "
        "Sybil-атаке: соответствующие измерения не проводились, данные не собирались. "
        "Оценок производительности при большом числе узлов, при ограниченной "
        "достижимости и при активном противнике с множеством идентичностей в работе нет.",
    )

    # ----------------------------------------------------------------- 14
    h1(doc, "14. Заключение")
    body_paragraph(
        doc,
        "В ходе работы разработан и экспериментально проверен узел децентрализованной "
        "оверлейной сети передачи данных. Получены следующие результаты.",
    )
    for text in [
        "Узел идентифицирует участников без центрального каталога: NodeID вычисляется "
        "из открытого ключа Ed25519, повторная проверка связи ключа и идентификатора "
        "выполняется при каждом получении ключа.",
        "Распределённый поиск невырожден: 60 из 60 контрольных поисков успешны, во всех "
        "цель отсутствовала у инициатора в начале поиска, все поиски прошли через "
        "промежуточный узел, 100 % узлов имеют менее N − 1 контактов в k-bucket.",
        "Подписанные адресные записи размещаются с репликацией на трёх хранителях и "
        "переживают отказ хранителя: во всех 10 инъекциях запись была прочитана и "
        "проверена как валидная.",
        "Защищённое соединение устанавливается с взаимной аутентификацией и привязкой "
        "ключа к NodeID; откат версии TLS и режим 0-RTT запрещены, проверка цепочки "
        "сертификатов не отключается.",
        "Прикладное сообщение доставляется через заданное число ретрансляторов с "
        "end-to-end защитой: 60 из 60 сообщений доставлены, ретранслятор видит только "
        "шифротекст.",
        "Доставка автоматически восстанавливается после отказа ретранслятора: во всех "
        "10 инъекциях построен новый действующий маршрут без отказавшего узла, медиана "
        "восстановления 4,07 с.",
        "Данные эксперимента собираются в машинно-читаемом виде и полностью "
        "воспроизводятся командами из приложения Б.",
    ]:
        bullet(doc, text)
    body_paragraph(
        doc,
        "Все приведённые числа следуют из сохранённых сырых данных. Утверждений об "
        "анонимности, масштабируемости и стойкости к Sybil-атаке в работе не делается: "
        "эти свойства не проверялись. Дальнейшее развитие работы связано с ограниченным "
        "underlay, увеличением N, реализацией rate limiting и анализом Sybil/Eclipse — "
        "то есть с пунктами продвинутого уровня, которые в текущем объёме не "
        "выполнялись.",
    )

    # ----------------------------------------------------------------- 15
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    h1(doc, "15. Список источников")
    sources = [
        "Маймунков П., Мазьер Д. Kademlia: одноранговая информационная система на основе метрики XOR (Maymounkov P., Mazières D. Kademlia: A Peer-to-peer Information System Based on the XOR Metric) // Proceedings of the 1st International Workshop on Peer-to-Peer Systems (IPTPS). — 2002.",
        "Стойка И., Моррис Р., Каргер Д., Каашок М. Ф., Балакришнан Х. Chord: масштабируемая служба поиска для интернет-приложений (Stoica I., Morris R., Karger D., Kaashoek M. F., Balakrishnan H. Chord: A Scalable Peer-to-peer Lookup Service for Internet Applications) // Proceedings of ACM SIGCOMM. — 2001. — С. 149–160.",
        "Роустрон А., Друшель П. Pastry: масштабируемое децентрализованное определение местоположения объектов и маршрутизация для крупномасштабных одноранговых систем (Rowstron A., Druschel P. Pastry: Scalable, Decentralized Object Location and Routing for Large-Scale Peer-to-Peer Systems) // IFIP/ACM International Conference on Distributed Systems Platforms (Middleware). — 2001. — С. 329–350.",
        "Ратнасами С., Фрэнсис П., Хэндли М., Карп Р., Шенкер С. Масштабируемая сеть с адресацией по содержимому (Ratnasamy S., Francis P., Handley M., Karp R., Shenker S. A Scalable Content-Addressable Network) // Proceedings of ACM SIGCOMM. — 2001. — С. 161–172.",
        "RFC 8949: Concise Binary Object Representation (CBOR) / C. Bormann, P. Hoffman. — IETF, 2020. — URL: https://www.rfc-editor.org/rfc/rfc8949.html (дата обращения: 17.12.2026).",
        "RFC 8446: The Transport Layer Security (TLS) Protocol Version 1.3 / E. Rescorla. — IETF, 2018. — URL: https://www.rfc-editor.org/rfc/rfc8446.html (дата обращения: 17.12.2026).",
        "RFC 8032: Edwards-Curve Digital Signature Algorithm (EdDSA) / S. Josefsson, I. Liusvaara. — IETF, 2017. — URL: https://www.rfc-editor.org/rfc/rfc8032.html (дата обращения: 17.12.2026).",
        "RFC 7748: Elliptic Curves for Security / A. Langley, M. Hamburg, S. Turner. — IETF, 2016. — URL: https://www.rfc-editor.org/rfc/rfc7748.html (дата обращения: 17.12.2026).",
        "RFC 5869: HMAC-based Extract-and-Expand Key Derivation Function (HKDF) / H. Krawczyk, P. Eronen. — IETF, 2010. — URL: https://www.rfc-editor.org/rfc/rfc5869.html (дата обращения: 17.12.2026).",
        "FIPS PUB 180-4: Secure Hash Standard (SHS). — Gaithersburg: National Institute of Standards and Technology, 2015. — URL: https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.180-4.pdf (дата обращения: 17.12.2026).",
        "libp2p. Kademlia DHT specification. — URL: https://github.com/libp2p/specs/blob/master/kad-dht/README.md (дата обращения: 17.12.2026).",
        "libp2p. Connection establishment and secure channels (Noise, TLS). — URL: https://github.com/libp2p/specs (дата обращения: 17.12.2026).",
        "Бене Ж. IPFS — адресуемая по содержимому, версионируемая одноранговая файловая система (Benet J. IPFS — Content Addressed, Versioned, P2P File System). — arXiv:1407.3561, 2014. — URL: https://arxiv.org/abs/1407.3561 (дата обращения: 17.12.2026).",
        "Кросби С., Уоллак Д. Анализ двух DHT на основе Kademlia в BitTorrent (Crosby S., Wallach D. An Analysis of BitTorrent's Two Kademlia-Based DHTs): технический отчёт. — Rice University, 2007.",
        "Сит Э., Моррис Р. Вопросы безопасности распределённых хэш-таблиц (Sit E., Morris R. Security Considerations for Peer-to-Peer Distributed Hash Tables) // IPTPS. — 2002. — С. 261–269.",
        "Дусёр Ж. Р. Атака Сивиллы (Douceur J. R. The Sybil Attack) // IPTPS. — 2002. — С. 251–260.",
        "MessagePack specification. — URL: https://msgpack.org/index.html (дата обращения: 17.12.2026).",
        "Python Software Foundation. asyncio — Asynchronous I/O. — URL: https://docs.python.org/3/library/asyncio.html (дата обращения: 17.12.2026).",
    ]
    for index, text in enumerate(sources, start=1):
        body_paragraph(doc, f"{index}. {text}")

    # ----------------------------------------------------------- приложения
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    h1(doc, "Приложение А. Перечень сокращений")
    abbreviations = [
        ["AKE", "Authenticated Key Exchange — протокол аутентифицированного обмена ключами"],
        ["API", "Application Programming Interface — программный интерфейс приложения"],
        ["CA", "Certificate Authority — удостоверяющий центр стенда"],
        ["CBOR", "Concise Binary Object Representation — компактное бинарное представление объектов (RFC 8949)"],
        ["DHT", "Distributed Hash Table — распределённая хэш-таблица"],
        ["Ed25519", "схема электронной подписи на кривой Эдвардса (RFC 8032)"],
        ["e2e", "end-to-end — сквозная защита между инициатором и получателем"],
        ["HKDF", "HMAC-based Key Derivation Function — функция вывода ключа (RFC 5869)"],
        ["JSON", "JavaScript Object Notation — текстовый формат обмена данными"],
        ["JSONL", "JSON Lines — формат, в котором каждое наблюдение записано отдельной строкой"],
        ["LRU", "Least Recently Used — вытеснение по времени последнего использования"],
        ["MITM", "Man-in-the-Middle — атака «человек посередине»"],
        ["mTLS", "mutual TLS — взаимная аутентификация сторон в TLS"],
        ["NodeID", "идентификатор узла, SHA-256 от канонического представления открытого ключа"],
        ["p95", "95-й процентиль выборки"],
        ["P2P", "peer-to-peer — одноранговая сеть"],
        ["PKI", "Public Key Infrastructure — инфраструктура открытых ключей"],
        ["RPC", "Remote Procedure Call — удалённый вызов процедуры (в работе — обмен кадрами запрос-ответ)"],
        ["SHA-256", "Secure Hash Algorithm 256 бит (FIPS 180-4)"],
        ["SPKI", "SubjectPublicKeyInfo — структура DER с открытым ключом"],
        ["TCP", "Transmission Control Protocol — протокол передачи с установлением соединения"],
        ["TLS", "Transport Layer Security — протокол защиты транспортного уровня"],
        ["TTL", "Time To Live — время жизни записи"],
        ["XOR", "исключающее ИЛИ; в Kademlia — метрика расстояния между идентификаторами"],
        ["P2P-узел", "экземпляр процесса, участвующий в оверлее"],
        ["Underlay", "базовая IP-сеть, поверх которой строится оверлей"],
        ["k-bucket", "список контактов, соответствующий одному биту XOR-расстояния"],
    ]
    add_table(doc, ["Сокращение", "Расшифровка"], abbreviations, widths=[3.2, 13.3], size=10)
    caption(doc, "Таблица 22 — Перечень сокращений")

    h1(doc, "Приложение Б. Карта воспроизведения")
    body_paragraph(
        doc,
        "Все результаты раздела 12 воспроизводятся следующими командами. Сценарий "
        "запускается без правки кода; версия кода и конфигурация фиксируются в "
        "manifest.json.",
    )
    code_block(
        doc,
        [
            "# установка окружения",
            "python -m venv .venv",
            ".venv\\Scripts\\activate            # Windows",
            "pip install -e \"[dev]\"",
            "",
            "# полный прогон измерений (около 100 секунд)",
            "python tools/run_experiment.py --nodes 13 --schemes star ring \\",
            "    --convergence-runs 5 --lookups 30 --holder-failures 5 \\",
            "    --relay-failures 5 --messages 30 --out artifacts/experiment",
            "",
            "# таблицы, статистика и графики — только из сырых файлов",
            "python tools/analyze_results.py --input artifacts/experiment",
            "",
            "# воспроизводимый сценарий трёх отказов",
            "python tools/scenario_failures.py --nodes 7 --out artifacts/scenario-failures",
            "",
            "# контрольный перехват TLS-сессии с сохранением pcap",
            "python tools/tls_probe.py --out artifacts/tls-dump",
            "",
            "# стенд из N узлов одной командой",
            "python tools/run_lab.py --nodes 4 --scheme star --send --duration 30 --dir results/lab4",
            "",
            "# тесты и статический анализ",
            "pytest -q",
            "pytest tests/unit -q",
            "pytest tests/negative -q",
            "ruff check src tests tools",
            "mypy src",
            "",
            "# сравнение форматов сериализации",
            "python tools/compare_codecs.py",
        ],
    )
    add_table(
        doc,
        ["Результат раздела 12", "Команда", "Артефакт"],
        [
            ["сходимость", "tools/run_experiment.py", "raw/convergence.jsonl, raw/convergence.csv"],
            ["поиски", "tools/run_experiment.py", "raw/lookup.jsonl, raw/lookup.csv"],
            ["хранение и отказ хранителя", "tools/run_experiment.py", "raw/storage.jsonl, raw/storage.csv"],
            ["отказы ретранслятора", "tools/run_experiment.py", "raw/tunnel.jsonl, raw/tunnel.csv"],
            ["сообщения и построение туннеля", "tools/run_experiment.py", "raw/messages.jsonl, raw/messages.csv"],
            ["содержимое k-bucket", "tools/run_experiment.py", "raw/buckets-*.json"],
            ["таблицы и статистика", "tools/analyze_results.py", "analysis/summary.md, analysis/analysis.json"],
            ["графики", "tools/analyze_results.py", "analysis/charts/*.svg"],
            ["сценарий трёх отказов", "tools/scenario_failures.py", "artifacts/scenario-failures/report.json"],
            ["контрольный pcap", "tools/tls_probe.py", "artifacts/tls-dump/capture.pcap, report.json"],
            ["иллюстрации записки", "tools/make_note_charts.py", "docs/images/fig1…fig6"],
        ],
        widths=[4.6, 5.4, 6.5],
        size=9,
    )
    caption(doc, "Таблица 23 — Карта воспроизведения результатов")
    body_paragraph(
        doc,
        "Иллюстрации записки строятся скриптом tools/make_note_charts.py из тех же сырых "
        "файлов raw/*.jsonl, что и таблицы раздела 12: отдельного источника данных у "
        "рисунков нет.",
    )

    h1(doc, "Приложение В. Декларация использования ИИ")
    body_paragraph(
        doc,
        "Ниже приведена краткая декларация. Полная версия оформляется отдельным файлом "
        "декларация ИИ (вне репозитория).",
    )
    for text in [
        "Инструменты и режим. При подготовке работы использовался ИИ-ассистент в режиме "
        "агента, выполняющего команды в репозитории: чтение документов и исходного кода, "
        "запуск скриптов, сборка файлов .docx. Чат-режим и автодополнение в редакторе "
        "применялись для формулировок и черновых текстов.",
        "Что создавалось с участием ИИ. Черновик структуры и текста пояснительной "
        "записки (пояснительная записка (вне репозитория)), перенос черновика в формат .docx, а также сборочные "
        "скрипты для иллюстраций и документа. Исходный код оверлея, конфигурации "
        "эксперимента и скрипты измерений написаны автором работы; ИИ их не писал.",
        "Три случая неполного или неверного предложения ИИ. Первый: в черновике был "
        "указан максимум 11 контактов на узел, тогда как в сырых данных встречается 12 "
        "при N − 1 = 12 — ошибка обнаружена сверкой с raw/convergence.jsonl и "
        "manifest.json. Второй: в предварительной таблице сценариев объём отказов "
        "хранителя и ретранслятора был указан как 5 наблюдений, тогда как в данных по "
        "10 наблюдений на каждый сценарий (по 5 на схему) — ошибка обнаружена подсчётом "
        "строк в raw/storage.jsonl и raw/tunnel.jsonl. Третий: предлагалось сослаться на "
        "файл декларация ИИ (вне репозитория) как на существующий, хотя в репозитории его нет — "
        "проверено поиском по файлам, ссылка заменена на явное указание, что полная "
        "версия оформляется отдельно.",
        "Решение, принятое вопреки предложению ИИ. Для защиты канала предлагалось "
        "использовать самоподписанные сертификаты с закреплением ключа как более простое "
        "решение; выбран TLS 1.3 с взаимной аутентификацией и CA стенда, потому что "
        "закрепление ключа требует либо отключения проверки цепочки, либо ручного "
        "доверия каждому ключу, что расходится с требованием не отключать проверку "
        "сертификатов.",
        "Что сделано без ИИ. Проектное решение и обоснование уровня, реализация "
        "транспорта, DHT, туннеля и защиты канала, конфигурации стенда, проведение "
        "измерений и анализ причин результатов.",
        "Что требует дополнительного пояснения автора. Автоматически сгенерированные "
        "иллюстрации записки (docs/images/fig1…fig6) получены скриптом из сырых данных; "
        "при защите следует быть готовым показать их источник. Полная версия "
        "декларация ИИ (вне репозитория) на момент сборки записки не подготовлена.",
    ]:
        bullet(doc, text)

    doc.save(OUTPUT)
    print("сохранено:", OUTPUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
