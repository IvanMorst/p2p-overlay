"""Сборка презентации к защите курсовой работы (8 слайдов, 16:9).

Источники фактов: доклад и слайды (вне репозитория), docs/EXPERIMENT.md, docs/THREAT-MODEL.md,
ARCHITECTURE.md, PROTOCOL.md, README.md, artifacts/experiment/*.

Запуск:
    python tools/make_defense_slides.py
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "Презентация-к-защите.pptx"

# --- палитра ---------------------------------------------------------------
NAVY = RGBColor(0x14, 0x2A, 0x4C)
BLUE = RGBColor(0x1F, 0x5C, 0x99)
LIGHT = RGBColor(0xEA, 0xF1, 0xF8)
ACCENT = RGBColor(0xB4, 0x3A, 0x2E)
GREY = RGBColor(0x44, 0x4A, 0x52)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN = RGBColor(0x1E, 0x6B, 0x45)
AMBER = RGBColor(0xB0, 0x6A, 0x00)

FONT = "Calibri"

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)

# --- геометрия по умолчанию (модульные константы, чтобы не вызывать
#     Inches()/Pt() в значениях аргументов по умолчанию) ---------------------
CONTENT_X = Inches(0.55)
CONTENT_Y = Inches(1.15)
CONTENT_W = Inches(12.2)
BULLETS_H = Inches(4.6)
WHY_Y = Inches(6.35)
WHY_W = Inches(12.45)
WHY_H = Inches(0.62)
WHY_X = Inches(0.45)
TABLE_ROW_H = Inches(0.42)
ARROW_WIDTH = Pt(1.5)
SHAPE_LINE_WIDTH = Pt(1.25)
CELL_MARGIN_X = Inches(0.08)
CELL_MARGIN_Y = Inches(0.02)

# --- подтверждённые числа (artifacts/experiment/analysis/summary.md) -------
NUM_CONVERGENCE = "0.46 с"
NUM_LOOKUP = "9.3 мс"
NUM_RPC = "5"
NUM_ITER = "2"
NUM_E2E = "1.4 мс"
NUM_RECOVERY = "4.07 с"
NUM_TESTS = "218"
NUM_LOOKUPS = "60"
NUM_BUCKETS = "92 %"
GIT_HASH = "fa44ee6"
TAG = "v1.0"


def add_slide(prs: Presentation):
    return prs.slides.add_slide(prs.slide_layouts[6])


def textbox(slide, x, y, w, h, *, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    return box, tf


def set_run(run, text, *, size=18, bold=False, color=GREY, italic=False):
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    run.font.name = FONT
    return run


def title(slide, text, *, size=30):
    box, tf = textbox(slide, Inches(0.45), Inches(0.22), Inches(12.45), Inches(0.72))
    set_run(tf.paragraphs[0].add_run(), text, size=size, bold=True, color=NAVY)
    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.45), Inches(0.92), Inches(12.45), Pt(2.2)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = BLUE
    line.line.fill.background()
    line.shadow.inherit = False
    return box


def bullets(slide, items, *, x=CONTENT_X, y=CONTENT_Y, w=CONTENT_W,
            h=BULLETS_H, size=19, gap=8):
    box, tf = textbox(slide, x, y, w, h)
    first = True
    for item in items:
        if isinstance(item, tuple):
            head, tail = item
        else:
            head, tail = item, None
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(gap)
        p.line_spacing = 1.0
        set_run(p.add_run(), "• ", size=size, bold=True, color=BLUE)
        set_run(p.add_run(), head, size=size, bold=True, color=NAVY)
        if tail:
            set_run(p.add_run(), " " + tail, size=size, color=GREY)
    return box


def why_line(slide, text, *, y=WHY_Y, size=15):
    box = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, WHY_X, y, WHY_W, WHY_H
    )
    box.fill.solid()
    box.fill.fore_color.rgb = LIGHT
    box.line.color.rgb = BLUE
    box.line.width = Pt(1)
    box.shadow.inherit = False
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.14)
    tf.margin_right = Inches(0.14)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    set_run(p.add_run(), "Почему так, а не иначе: ", size=size, bold=True, color=ACCENT)
    set_run(p.add_run(), text, size=size, color=NAVY)
    return box


def shape_box(slide, x, y, w, h, text, *, size=15, fill=LIGHT, line=BLUE,
              color=NAVY, bold=True, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    box = slide.shapes.add_shape(shape, x, y, w, h)
    box.fill.solid()
    box.fill.fore_color.rgb = fill
    box.line.color.rgb = line
    box.line.width = SHAPE_LINE_WIDTH
    box.shadow.inherit = False
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    set_run(p.add_run(), text, size=size, bold=bold, color=color)
    return box


def arrow(slide, x1, y1, x2, y2, *, color=BLUE, width=ARROW_WIDTH):
    conn = slide.shapes.add_connector(1, x1, y1, x2, y2)  # 1 = straight
    conn.line.color.rgb = color
    conn.line.width = width
    return conn


def table(slide, rows, *, x=CONTENT_X, y=CONTENT_Y, w=CONTENT_W,
          col_widths=None, row_h=TABLE_ROW_H, head_size=17, body_size=16):
    n_rows = len(rows)
    n_cols = len(rows[0])
    height = row_h * n_rows
    shape = slide.shapes.add_table(n_rows, n_cols, x, y, w, height)
    tbl = shape.table
    if col_widths:
        for idx, cw in enumerate(col_widths):
            tbl.columns[idx].width = cw
    for r, row in enumerate(rows):
        tbl.rows[r].height = row_h
        for c, value in enumerate(row):
            cell = tbl.cell(r, c)
            cell.margin_left = CELL_MARGIN_X
            cell.margin_right = CELL_MARGIN_X
            cell.margin_top = CELL_MARGIN_Y
            cell.margin_bottom = CELL_MARGIN_Y
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r == 0:
                cell.fill.fore_color.rgb = NAVY
            else:
                cell.fill.fore_color.rgb = WHITE if r % 2 else LIGHT
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            set_run(
                p.add_run(),
                str(value),
                size=head_size if r == 0 else body_size,
                bold=(r == 0 or c == 0),
                color=WHITE if r == 0 else (NAVY if c == 0 else GREY),
            )
    return tbl


# ---------------------------------------------------------------------------
def slide1(prs):
    slide = add_slide(prs)
    title(slide, "1. Паспорт и задача", size=30)

    rows = [
        ("Параметр", "Значение", "Где в коде"),
        (
            "tag, хэш коммита",
            f"tag {TAG}; хэш печатается на экране: git rev-parse --short {TAG}",
            "репозиторий: git tag -l",
        ),
        (
            "Уровень, параметры",
            "упрощённый; N = 13, k = 3, ALPHA = 3, R = 3 (кворум 2 из 3), "
            "ретрансляторов 2, TTL записи 180 с, republish 0.5, refresh 60 с",
            "ARCHITECTURE.md, «Проектное решение»; src/overlay/config.py",
        ),
        (
            "Язык, стек, библиотеки",
            "Python 3.13, asyncio, cbor2 6.3.0 (MIT), cryptography 50.0.2 (Apache-2.0 OR BSD-3)",
            "pyproject.toml; docs/COMPLIANCE.md",
        ),
        (
            "Формат сериализации",
            "канонический CBOR",
            "src/overlay/transport/codec.py",
        ),
        (
            "Формула NodeID",
            "NodeID = SHA-256(DER SubjectPublicKeyInfo)[:node_id_bits/8], ключ Ed25519",
            "src/overlay/identity.py:compute_node_id",
        ),
        (
            "Защита канала",
            "TLS 1.3 с взаимной аутентификацией; TLS 1.2 и 0-RTT запрещены",
            "src/overlay/security/tls.py:TlsSecurity",
        ),
        (
            "Где проверяется связь ключа и NodeID",
            "на обеих сторонах при рукопожатии: ключ сертификата сверяется с ключом из HELLO и с NodeID",
            "src/overlay/peers.py:_bind_certificate_to_identity; security/trust.py:verify_peer_certificate",
        ),
        (
            "Защита от повтора",
            "request_id в пределах соединения и message_id на прикладном уровне",
            "transport/tcp.py:_seen_requests; security/replay.py:ReplayGuard",
        ),
        (
            "Условие остановки lookup",
            "все k ближайших доступных кандидатов опрошены либо неопрошенных не осталось; "
            "недоступный исключается и не считается обойдённым",
            "src/overlay/dht/lookup.py:Lookup.run",
        ),
        (
            "Выбор ретрансляторов",
            "случайная выборка из живых кандидатов с журналом «выбран / отклонён и почему»",
            "src/overlay/tunnel/manager.py:_select_relays",
        ),
        (
            "Пороги перехода в DEGRADED",
            "health_interval = 2.0 с, data_timeout = 5.0 с, max_retries = 3, TTL туннеля 300 с",
            "src/overlay/config.py; tunnel/manager.py:_health_loop",
        ),
        (
            "TTL записи, republish",
            "record_ttl_seconds = 180, republish_fraction = 0.5, refresh_interval_seconds = 60",
            "src/overlay/config.py; node.py:_maintenance_loop",
        ),
    ]
    table(slide, rows, y=Inches(1.0), row_h=Inches(0.37),
          col_widths=[Inches(2.5), Inches(5.3), Inches(4.4)],
          head_size=13, body_size=11.5)

    task, tf = textbox(slide, Inches(0.55), Inches(5.86), Inches(12.2), Inches(0.6))
    p = tf.paragraphs[0]
    set_run(p.add_run(), "Задача: ", size=12, bold=True, color=ACCENT)
    set_run(
        p.add_run(),
        "узел оверлейной сети находит собеседника без центрального каталога, доставляет "
        "прикладное сообщение через ретрансляторы и переживает отказ промежуточного узла. "
        "Модель угроз: противник в underlay, но не глобальный наблюдатель и не неограниченный Sybil.",
        size=12,
        color=NAVY,
    )

    why_line(
        slide,
        "готовые DHT-библиотеки (libp2p, kad) — запрещены ТЗ и скрыли бы проверяемые "
        "механизмы; своя реализация даёт контроль над k-bucket, lookup и журналом.",
        y=Inches(6.6),
    )
    return slide


def slide2(prs):
    slide = add_slide(prs)
    title(slide, "2. Архитектура и графы стенда", size=30)

    # --- подсистемы (левая половина) ---
    label, tf = textbox(slide, Inches(0.5), Inches(0.99), Inches(5.4), Inches(0.38))
    set_run(tf.paragraphs[0].add_run(), "Подсистемы узла", size=15, bold=True, color=ACCENT)

    shape_box(slide, Inches(0.5), Inches(1.4), Inches(5.4), Inches(0.42),
              "CLI / локальный интерфейс управления", size=13, fill=NAVY, line=NAVY,
              color=WHITE)
    shape_box(slide, Inches(0.5), Inches(1.9), Inches(5.4), Inches(0.48),
              "Node — фасад: join, lookup_node, put/get_record, build_tunnel, send_via_tunnel",
              size=11, fill=WHITE, line=NAVY, color=NAVY)
    arrow(slide, Inches(3.2), Inches(1.82), Inches(3.2), Inches(1.9))

    subs = [
        "Transport\nTCP, кадр 24 Б, CBOR",
        "Identity / Security\nEd25519, TLS 1.3",
        "DHT\nk-bucket, lookup,\nзаписи, TTL",
        "Tunnel\nмаршрут, ретрансляция,\ne2e-сессия",
        "App\nсообщения,\nдедупликация",
        "Metrics\nJSONL, счётчики,\npcap",
    ]
    x0, y0, w, h, gx, gy = 0.5, 2.55, 1.72, 0.78, 0.12, 0.1
    for i, text in enumerate(subs):
        col, row = i % 3, i // 3
        x = x0 + col * (w + gx)
        y = y0 + row * (h + gy)
        shape_box(slide, Inches(x), Inches(y), Inches(w), Inches(h), text, size=10)
    arrow(slide, Inches(3.2), Inches(2.38), Inches(3.2), Inches(2.55))

    # --- четыре графа (правая половина) ---
    label, tf = textbox(slide, Inches(6.3), Inches(0.99), Inches(6.6), Inches(0.38))
    set_run(tf.paragraphs[0].add_run(), "Четыре разных графа стенда", size=15,
            bold=True, color=ACCENT)

    graphs = [
        ("Underlay", "IP-достижимость процессов;\nсоединения не ограничиваются"),
        ("Bootstrap-граф", "начальные адреса при входе;\nсхемы star / ring / tree"),
        ("DHT-overlay", "контакты в k-bucket после\ndiscovery и refresh"),
        ("Маршрут туннеля", "последовательность\nретрансляторов передачи"),
    ]
    gy = 1.36
    for i, (head, body) in enumerate(graphs):
        y = gy + i * 0.78
        box = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.3), Inches(y), Inches(6.6), Inches(0.68)
        )
        box.fill.solid()
        box.fill.fore_color.rgb = WHITE if i % 2 else LIGHT
        box.line.color.rgb = BLUE
        box.line.width = Pt(1)
        box.shadow.inherit = False
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = Inches(0.1)
        p = tf.paragraphs[0]
        set_run(p.add_run(), head + " — ", size=13, bold=True, color=NAVY)
        set_run(p.add_run(), body.replace("\n", " "), size=12, color=GREY)

    thesis = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.5), Inches(4.3), Inches(5.4), Inches(1.98)
    )
    thesis.fill.solid()
    thesis.fill.fore_color.rgb = LIGHT
    thesis.line.color.rgb = ACCENT
    thesis.line.width = Pt(1.5)
    thesis.shadow.inherit = False
    tf = thesis.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.12)
    tf.margin_right = Inches(0.12)
    p = tf.paragraphs[0]
    set_run(p.add_run(), "«Звезда» и «кольцо» — это схемы bootstrap,\n", size=17,
            bold=True, color=ACCENT)
    set_run(p.add_run(), "а не физическая топология: underlay полносвязный, "
                         "структуру DHT задают self-lookup и refresh, а не схема входа.",
            size=14, color=NAVY)

    why_line(
        slide,
        "ограниченный underlay (tc/netem) не реализован — без него сравнение star/ring "
        "маскируется полной IP-связностью; поэтому схемы заявлены как bootstrap, а не топологии.",
        y=Inches(6.6),
    )
    return slide


def slide3(prs):
    slide = add_slide(prs)
    title(slide, "3. Поиск и хранение", size=30)

    left = [
        ("NodeID = SHA-256(DER SPKI открытого ключа)", "[:NODE_ID_BITS/8], по умолчанию 256 бит"),
        ("k-bucket:", "индекс = длина общего префикса = bit_length(XOR) − 1; порядок LRU"),
        ("Полный bucket:", "новый контакт не вытесняет старый — сначала PING, замена только недоступного"),
        ("Запись NodeRecord:", "node_id, ключ, адреса, sequence_number, issued_at, expires_at, подпись Ed25519"),
        ("Подпись:", "по каноническому CBOR без поля signature; проверяют и хранитель, и инициатор"),
        ("TTL и версия:", "TTL 120–300 с, republish ≤ TTL/2, sequence_number растёт; откат отвергается"),
        ("Репликация R = 3:", "кворум 2 из 3 по хранителям; локальная копия в кворум не входит"),
    ]
    bullets(slide, left, x=Inches(0.5), y=Inches(1.05), w=Inches(7.6), h=Inches(5.1),
            size=15, gap=6)

    steps = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.3), Inches(1.05), Inches(4.6), Inches(5.1)
    )
    steps.fill.solid()
    steps.fill.fore_color.rgb = LIGHT
    steps.line.color.rgb = BLUE
    steps.line.width = Pt(1.25)
    steps.shadow.inherit = False
    tf = steps.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = Inches(0.14)
    tf.margin_right = Inches(0.14)
    tf.margin_top = Inches(0.12)
    lines = [
        ("Шаги lookup", 17, True, ACCENT),
        ("1. пул кандидатов из k-bucket", 14, False, NAVY),
        ("2. до ALPHA = 3 запросов параллельно за итерацию", 14, False, NAVY),
        ("3. ответы расширяют пул, недоступные исключаются", 14, False, NAVY),
        ("4. повтор, пока есть неопрошенные", 14, False, NAVY),
        ("", 8, False, NAVY),
        ("Условие остановки", 17, True, ACCENT),
        ("все k ближайших ДОСТУПНЫХ кандидатов опрошены, либо неопрошенных не осталось, "
         "либо исчерпан лимит итераций", 14, False, NAVY),
        ("", 8, False, NAVY),
        ("Факт (60 поисков)", 17, True, ACCENT),
        ("медиана 9.3 мс, 5 RPC, 2 итерации, успех 100 %, всегда через промежуточный узел", 14,
         False, GREEN),
    ]
    first = True
    for text, size, bold, color in lines:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(4)
        set_run(p.add_run(), text, size=size, bold=bold, color=color)

    why_line(
        slide,
        "готовый полный реестр NodeID → адрес запрещён ТЗ и сделал бы поиск вырожденным; "
        "lookup использует только k-bucket, поэтому не менее 92 % узлов имеют меньше N − 1 контактов.",
        y=Inches(6.4),
    )
    return slide


def slide4(prs):
    slide = add_slide(prs)
    title(slide, "4. Защищённая сессия", size=30)

    items = [
        ("TLS 1.3, только 1.3:", "minimum_version = maximum_version = TLSv1_3; откат на 1.2 и ниже невозможен"),
        ("Взаимная аутентификация:", "обе стороны предъявляют сертификат CA стенда, verify_mode = CERT_REQUIRED"),
        ("Ключ сертификата = identity-ключ Ed25519:", "NodeID вычисляется из того же открытого ключа"),
        ("Где проверяется привязка:", "из сертификата извлекается SPKI → NodeID пересчитывается → "
                                       "сверяется с HELLO и с ожидаемым NodeID из записи DHT"),
        ("0-RTT не используется:", "ранние данные не принимаются — исключён повтор и ослабление forward secrecy"),
        ("Защита от повтора:", "request_id уникален в пределах соединения → ERROR REPLAY_DETECTED "
                                "без прикладного действия; запись прошлой сессии не расшифровывается"),
        ("Контроль:", "в pcap только handshake и application_data, маркера открытого текста нет"),
    ]
    bullets(slide, items, y=Inches(1.1), size=16, gap=8)

    why_line(
        slide,
        "самоподписанные сертификаты с pinning — отклонены: пришлось бы отключать проверку цепочки "
        "или вручную доверять каждому ключу; собственный AKE (Noise) — продвинутый уровень, не реализован.",
        y=Inches(6.4),
    )
    return slide


def slide5(prs):
    slide = add_slide(prs)
    title(slide, "5. Туннель, сообщение, повтор", size=30)

    # схема маршрута
    chain = ["Инициатор", "Ретранслятор 1", "Ретранслятор 2", "Получатель"]
    x0, w, gap = 0.5, 2.7, 0.55
    for i, name in enumerate(chain):
        x = x0 + i * (w + gap)
        fill = NAVY if i in (0, 3) else LIGHT
        color = WHITE if i in (0, 3) else NAVY
        shape_box(slide, Inches(x), Inches(1.05), Inches(w), Inches(0.55), name,
                  size=14, fill=fill, line=NAVY, color=color)
        if i < len(chain) - 1:
            arrow(slide, Inches(x + w), Inches(1.32), Inches(x + w + gap), Inches(1.32))

    label, tf = textbox(slide, Inches(0.5), Inches(1.68), Inches(12.3), Inches(0.34))
    set_run(tf.paragraphs[0].add_run(),
            "TUNNEL_BUILD идёт по цепочке, TUNNEL_BUILD_OK возвращается тем же путём — "
            "успех означает подтверждение КАЖДОГО перехода",
            size=13, italic=True, color=ACCENT)

    items = [
        ("Маршрут:", "зафиксированная последовательность различных узлов; ретранслятор видит только "
                      "свой индекс и следующий переход; проверяются петли, дубликаты, max_hops, min_relays"),
        ("message_id:", "16 случайных байт, уникален для сообщения и переживает переподключение"),
        ("Подтверждение:", "получатель отвечает TUNNEL_ACK на каждый кадр TUNNEL_DATA; "
                            "APP_ACK со статусом delivered / duplicate / rejected"),
        ("Дедупликация:", "повтор с тем же message_id не создаёт второго прикладного действия; "
                           "кэш не зависит от туннеля"),
        ("Что знает ретранслятор:", "tunnel_id, номер кадра, объём и время передачи, соседние узлы "
                                      "маршрута. Прикладной текст закрыт отдельной e2e-сессией TLS 1.3"),
    ]
    bullets(slide, items, y=Inches(2.05), size=15, gap=8)

    why_line(
        slide,
        "прямая доставка в обход ретрансляторов запрещена (allow_direct_fallback = false): "
        "иначе «туннель» засчитывался бы без ретрансляции; при нехватке узлов операция завершается ошибкой.",
        y=Inches(6.6),
    )
    return slide


def slide6(prs):
    slide = add_slide(prs)
    title(slide, "6. Отказ и восстановление", size=30)

    states = [
        ("BUILDING", "отправлен\nTUNNEL_BUILD", LIGHT, NAVY),
        ("ACTIVE", "BUILD_OK +\ne2e-рукопожатие", LIGHT, NAVY),
        ("DEGRADED", "нет подтверждения,\nошибка доставки,\nобрыв входа", RGBColor(0xFB, 0xE9, 0xE7), ACCENT),
        ("CLOSING", "вызван\nclose_tunnel", LIGHT, NAVY),
        ("DEAD", "закрыт или\nперестроен", RGBColor(0xEC, 0xEC, 0xEC), GREY),
    ]
    x0, w, gap = 0.5, 2.3, 0.25
    for i, (name, trigger, fill, color) in enumerate(states):
        x = x0 + i * (w + gap)
        shape_box(slide, Inches(x), Inches(1.05), Inches(w), Inches(0.5), name,
                  size=15, fill=fill, line=color, color=color)
        sub, tf = textbox(slide, Inches(x), Inches(1.58), Inches(w), Inches(0.62))
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        set_run(p.add_run(), trigger.replace("\n", " "), size=10.5, color=GREY)
        if i < len(states) - 1:
            arrow(slide, Inches(x + w), Inches(1.3), Inches(x + w + gap), Inches(1.3))

    note, tf = textbox(slide, Inches(0.5), Inches(2.28), Inches(12.3), Inches(0.34))
    set_run(tf.paragraphs[0].add_run(),
            "DEGRADED — рабочее состояние: следующая отправка автоматически строит новый маршрут",
            size=13, italic=True, color=ACCENT)

    items = [
        ("Порог обнаружения:", "нет подтверждения за два интервала tunnel_health_interval_seconds → "
                                "пробный пустой кадр → ожидание TUNNEL_ACK tunnel_data_timeout_seconds = 2 с"),
        ("Выбор нового маршрута:", "перед перестроением каждый узел маршрута проверяется отдельно, "
                                    "поэтому исключаются только недоступные, а исправные сохраняются"),
        ("Журнал:", "состояние каждого перехода отдельно (#1 жив, #2 недоступен, получатель жив), "
                     "счётчик rebuilds"),
        ("Факт (10 инъекций):", "восстановление доставки 1.0; медиана 4.07 с при разбросе 4.03–6.08 с"),
    ]
    bullets(slide, items, y=Inches(2.72), h=Inches(3.6), size=14.5, gap=6)

    why_line(
        slide,
        "прямой fallback на получателя отклонён: он маскировал бы отказ и не проверял "
        "многопереходную доставку; вместо этого строится новый маршрут через живые ретрансляторы.",
        y=Inches(6.6),
    )
    return slide


def slide7(prs):
    slide = add_slide(prs)
    title(slide, "7. Результаты, ограничения, ошибка, ИИ", size=30)

    # ключевая цифра
    key = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.5), Inches(1.02), Inches(6.0), Inches(1.62)
    )
    key.fill.solid()
    key.fill.fore_color.rgb = LIGHT
    key.line.color.rgb = GREEN
    key.line.width = Pt(1.5)
    key.shadow.inherit = False
    tf = key.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.12)
    p = tf.paragraphs[0]
    set_run(p.add_run(), "Ключевая цифра: DHT lookup — медиана 9.3 мс\n", size=17,
            bold=True, color=GREEN)
    set_run(p.add_run(), "60 наблюдений, 5 RPC, 2 итерации, успех 100 %; "
                         "источник — raw/lookup.jsonl, обработка tools/analyze_results.py",
            size=12, color=NAVY)

    lim = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.7), Inches(1.02), Inches(6.2), Inches(1.62)
    )
    lim.fill.solid()
    lim.fill.fore_color.rgb = RGBColor(0xFB, 0xE9, 0xE7)
    lim.line.color.rgb = ACCENT
    lim.line.width = Pt(1.5)
    lim.shadow.inherit = False
    tf = lim.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.12)
    p = tf.paragraphs[0]
    set_run(p.add_run(), "Что не доказано\n", size=17, bold=True, color=ACCENT)
    set_run(p.add_run(), "нет анонимности против глобального наблюдателя; нет защиты от "
                         "неограниченной Sybil-атаки; размеры и тайминги не скрываются; "
                         "отказ CA блокирует новые подключения", size=12, color=NAVY)

    nondeg = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.5), Inches(2.72), Inches(12.4), Inches(0.66)
    )
    nondeg.fill.solid()
    nondeg.fill.fore_color.rgb = LIGHT
    nondeg.line.color.rgb = BLUE
    nondeg.line.width = Pt(1.25)
    nondeg.shadow.inherit = False
    tf = nondeg.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.14)
    tf.margin_right = Inches(0.14)
    p = tf.paragraphs[0]
    set_run(p.add_run(), "Невырожденность DHT: ", size=13, bold=True, color=NAVY)
    set_run(
        p.add_run(),
        "не менее 92 % узлов имеют менее N − 1 контактов (в 9 из 10 запусков — 100 %); "
        "максимум 12 контактов при N − 1 = 12. Источник — analysis/summary.md "
        "(худшая доля 0.9231), пересчёт по raw/convergence.jsonl.",
        size=12,
        color=GREY,
    )

    bug = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.5), Inches(3.46), Inches(12.4), Inches(1.42)
    )
    bug.fill.solid()
    bug.fill.fore_color.rgb = WHITE
    bug.line.color.rgb = BLUE
    bug.line.width = Pt(1.25)
    bug.shadow.inherit = False
    tf = bug.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.14)
    tf.margin_right = Inches(0.14)
    lines = [
        ("Найденная ошибка: недобранный кадр держал соединение бесконечно", 15, True, NAVY),
        ("Симптом: обрыв посередине кадра не диагностировался — чтение ждало остаток payload без "
         "предела по времени, в журнале не было ни причины, ни счётчика.", 12.5, False, GREY),
        ("Способ поиска: негативные тесты частичного заголовка и payload "
         "(tests/negative/test_partial_frame.py, 8 тестов) + чтение StreamDecoder.", 12.5, False, GREY),
        ("Исправление: frame_assembly_timeout_seconds (по умолчанию 30 с), PartialFrame.describe() "
         "с этапом и числом байт, счётчики frame_timeouts и partial_frames_dropped.", 12.5, False, GREY),
    ]
    first = True
    for text, size, bold, color in lines:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(2)
        set_run(p.add_run(), text, size=size, bold=bold, color=color)

    ai = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.5), Inches(4.98), Inches(12.4), Inches(1.3)
    )
    ai.fill.solid()
    ai.fill.fore_color.rgb = LIGHT
    ai.line.color.rgb = BLUE
    ai.line.width = Pt(1.25)
    ai.shadow.inherit = False
    tf = ai.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.14)
    tf.margin_right = Inches(0.14)
    lines = [
        ("Что сделано самостоятельно, что с ИИ", 15, True, NAVY),
        ("С участием ИИ: весь код подсистем, тесты, инструменты, документация; записка и "
         "презентация сгенерированы скриптами.", 12.5, False, GREY),
        ("Без ИИ и вопреки ИИ: строки [ЗАПОЛНИТЬ АВТОРОМ] — полная декларация в "
         "декларация ИИ (вне репозитория), краткая версия на слайде 8.", 12.5, False, GREY),
    ]
    first = True
    for text, size, bold, color in lines:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(2)
        set_run(p.add_run(), text, size=size, bold=bold, color=color)

    why_line(
        slide,
        "вместо округлённого «100 % узлов» приведена худшая доля по прогонам (92.31 %): "
        "выбросы не удалялись, p95 не даётся там, где меньше 20 наблюдений.",
        y=Inches(6.35),
    )
    return slide


def slide8(prs):
    slide = add_slide(prs)
    title(slide, "8. Декларация использования ИИ (краткая версия)", size=30)

    bullets(
        slide,
        [
            ("1. Инструменты и режим:",
             "агент, выполняющий команды (чтение и запись файлов, pytest, ruff, mypy, git), "
             "и чат с той же моделью."),
            ("2. Что создано с участием ИИ:",
             "весь код подсистем, тесты, инструменты стенда и эксперимента, документация; "
             "записка и презентация сгенерированы скриптами по исходным документам."),
        ],
        y=Inches(1.02), h=Inches(1.15), size=13, gap=6,
    )

    label, tf = textbox(slide, Inches(0.55), Inches(2.2), Inches(12.2), Inches(0.36))
    set_run(tf.paragraphs[0].add_run(), "3. Три случая, когда предложение ИИ оказалось неверным",
            size=13, bold=True, color=ACCENT)

    table(
        slide,
        [
            ("Случай", "Как обнаружено", "Как исправлено"),
            ("Неверное сопоставление номера отказавшего перехода с узлом маршрута",
             "тест test_failure_scenario_is_reproducible падал в серии",
             "функция _route_position в tunnel/manager.py"),
            ("Удаление каталога .idea вместе с индексом",
             "автор заметил при попытке запушить коммиты",
             "каталог восстановлен; нужно git rm --cached"),
            ("«100 % узлов, максимум 11 контактов»",
             "пересчёт по raw/convergence.jsonl",
             "92.31 % и 12 контактов; в analyze_results.py min вместо max"),
        ],
        y=Inches(2.54), row_h=Inches(0.56),
        col_widths=[Inches(4.2), Inches(4.2), Inches(3.8)],
        head_size=12, body_size=11,
    )

    bullets(
        slide,
        [
            ("4. Решение вопреки ИИ:", "[ЗАПОЛНИТЬ АВТОРОМ]"),
            ("5. Написано без ИИ:", "[ЗАПОЛНИТЬ АВТОРОМ]"),
            ("6. Не могу объяснить сегодня:", "[ЗАПОЛНИТЬ АВТОРУ ЧЕСТНО]"),
        ],
        y=Inches(4.5), h=Inches(1.15), size=13, gap=6,
    )

    note, tf = textbox(slide, Inches(0.55), Inches(5.78), Inches(12.2), Inches(0.6))
    p = tf.paragraphs[0]
    set_run(p.add_run(), "Полная версия — декларация ИИ (вне репозитория) в репозитории. ", size=12,
            bold=True, color=NAVY)
    set_run(p.add_run(), "Пункты 4–6 заполняет автор: это факты личного опыта, "
                         "и за него их утверждать нельзя.", size=12, color=GREY)

    why_line(
        slide,
        "пункты 4–6 оставлены прочерками, а не заполнены правдоподобным текстом: "
        "выдуманный ответ по осям «Опыт разработки» и «Объяснение причин» даёт ноль.",
        y=Inches(6.45),
    )
    return slide


def main() -> None:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    slide1(prs)
    slide2(prs)
    slide3(prs)
    slide4(prs)
    slide5(prs)
    slide6(prs)
    slide7(prs)
    slide8(prs)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"saved: {OUT}")
    print(f"slides: {len(prs.slides)}")


if __name__ == "__main__":
    main()
