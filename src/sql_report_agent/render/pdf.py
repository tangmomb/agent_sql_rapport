"""Mettre en page un rapport préparé et l'écrire en PDF avec ReportLab."""

from functools import cache, lru_cache
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from PIL import Image as PilImage
from PIL import ImageDraw
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    HRFlowable,
    Image,
    LayoutError,
    LongTable,
    PageTemplate,
    Paragraph,
    Spacer,
)

from sql_report_agent.fonts import SANS_BOLD, SANS_MEDIUM, SANS_REGULAR, SERIF_DISPLAY
from sql_report_agent.formatting import french_value
from sql_report_agent.tools.charts import IONIS_BACKGROUND
from sql_report_agent.tools.report import PreparedReport, format_value
from sql_report_agent.tools.sql import SqlResult, SqlValue

TABLE_DISPLAY_ROWS = 50
TABLE_CELL_CHARS = 180
LEFT_MARGIN = 18 * mm
RIGHT_MARGIN = 18 * mm
TOP_MARGIN = 30 * mm
BOTTOM_MARGIN = 20 * mm
IONIS_MASTHEAD_HEIGHT = 38 * mm
BODY_FONT = "ReportSans"
MEDIUM_FONT = "ReportSansMedium"
BOLD_FONT = "ReportSansBold"
TITLE_FONT = "ReportSerif"
INK = HexColor("#182c3d")
MUTED = HexColor("#5b6f7c")
TEAL = HexColor("#167f7a")
HEADING = HexColor("#175b59")
RULE = HexColor("#d5e1e3")
TINT = HexColor("#eef5f5")
WARNING = HexColor("#9a6418")
WARNING_INK = HexColor("#553d21")
WARNING_TINT = HexColor("#fbf3e6")
IONIS_INK = HexColor("#19191b")
IONIS_MUTED = HexColor("#6b7079")
IONIS_RULE = HexColor("#e6e2dc")
IONIS_RED = HexColor("#d11920")
IONIS_TINT = HexColor("#f6ece8")
IONIS_PAGE = HexColor(IONIS_BACKGROUND)
PdfTheme = Literal["default", "ionis"]

# Sélection du bandeau de ionis.tanguym.fr, embarquée pour le rendu hors ligne.
# Uniquement des vignettes 16:9 : les Shorts verticaux laissent des bandes noires.
# L'ordre évite de juxtaposer deux vignettes de même couleur.
# Deux rangées de cinq vignettes ; les Shorts verticaux sont exclus.
# fmt: off
CHANNEL_VIDEO_IDS = (
    "ycIRe75HVz4", "gWXh7nGBItw", "GTe6uM0HIAw", "d53bUKpX7Ho", "ZRXy0v1WaQI",
    "QsleDu4qbGU", "HdQDzNHJotE", "TjdeNf1kfYY", "lkHHsIWmlPM", "nrDNGLYHIdg",
)
MOSAIC_COLUMNS = 5
# Part des vignettes dans le mélange avec le fond noir : un simple motif de texture.
MOSAIC_OPACITY = 0.16
# fmt: on


class PdfError(RuntimeError):
    """Le moteur de rendu PDF ne peut pas produire le fichier."""


@cache
def _register_fonts() -> None:
    for name, path in (
        (BODY_FONT, SANS_REGULAR),
        (MEDIUM_FONT, SANS_MEDIUM),
        (BOLD_FONT, SANS_BOLD),
        (TITLE_FONT, SERIF_DISPLAY),
    ):
        pdfmetrics.registerFont(TTFont(name, path))
    pdfmetrics.registerFontFamily(
        BODY_FONT, normal=BODY_FONT, bold=BOLD_FONT, italic=BODY_FONT, boldItalic=BOLD_FONT
    )


@lru_cache(maxsize=2)
def _styles(ionis: bool) -> dict[str, ParagraphStyle]:
    _register_fonts()
    ink = IONIS_INK if ionis else INK
    muted = IONIS_MUTED if ionis else MUTED
    accent = IONIS_RED if ionis else TEAL
    body = ParagraphStyle(
        "body",
        fontName=BODY_FONT,
        fontSize=10,
        leading=15.5,
        textColor=ink,
        allowOrphans=0,
        allowWidows=0,
    )
    cell = ParagraphStyle(
        "cell",
        parent=body,
        fontSize=8.8,
        leading=12,
        allowOrphans=1,
        allowWidows=1,
    )
    head = ParagraphStyle(
        "column", parent=cell, fontName=BOLD_FONT, fontSize=8, leading=10.5, textColor=muted
    )
    heading = ParagraphStyle(
        "heading",
        parent=body,
        fontName=BOLD_FONT if ionis else TITLE_FONT,
        fontSize=15 if ionis else 18,
        leading=20 if ionis else 23,
        textColor=ink if ionis else HEADING,
        keepWithNext=True,
        spaceAfter=8,
    )
    label = ParagraphStyle(
        "label",
        parent=body,
        fontName=BOLD_FONT,
        fontSize=8.5,
        leading=11,
        textColor=accent,
        keepWithNext=True,
    )
    return {
        "body": body,
        "title": ParagraphStyle(
            "title",
            parent=body,
            fontName=BOLD_FONT if ionis else TITLE_FONT,
            fontSize=28,
            leading=33,
            spaceAfter=18,
            keepWithNext=True,
        ),
        "label": label,
        "question": ParagraphStyle(
            "question",
            parent=body,
            fontName=BOLD_FONT if ionis else TITLE_FONT,
            fontSize=24 if ionis else 27,
            leading=29 if ionis else 32,
            spaceBefore=6,
            spaceAfter=18,
            allowOrphans=1,
            allowWidows=1,
        ),
        "summary_label": ParagraphStyle(
            "summary_label",
            parent=label,
            spaceAfter=6,
            textColor=HexColor("#a6222a") if ionis else HEADING,
        ),
        "summary": ParagraphStyle("summary", parent=body, fontSize=10.5, leading=16.5),
        "heading": heading,
        "note": ParagraphStyle("note", parent=body, fontSize=8, leading=11, textColor=muted),
        "column": head,
        "column_number": ParagraphStyle("column_number", parent=head, alignment=TA_RIGHT),
        "cell": cell,
        "cell_first": ParagraphStyle("cell_first", parent=cell, fontName=MEDIUM_FONT),
        "cell_number": ParagraphStyle("cell_number", parent=cell, alignment=TA_RIGHT),
        "warning_title": ParagraphStyle(
            "warning_title", parent=label, textColor=WARNING, spaceAfter=6
        ),
        "warning": ParagraphStyle(
            "warning",
            parent=body,
            fontSize=9.5,
            leading=14,
            textColor=WARNING_INK,
            spaceAfter=4,
        ),
        "warning_item": ParagraphStyle(
            "warning_item",
            parent=body,
            fontSize=9.5,
            leading=14,
            textColor=WARNING_INK,
            leftIndent=12,
            bulletFontName=BODY_FONT,
            spaceBefore=2,
        ),
    }


class _Callout(Flowable):
    """Encadré teinté avec un filet d'accent à gauche, sécable entre deux pages."""

    def __init__(
        self,
        content: list[Flowable],
        *,
        background: Color,
        accent: Color,
        padding: tuple[float, float] = (14, 18),
        space_before: float = 6,
        space_after: float = 14,
        keep_together: bool = False,
    ) -> None:
        super().__init__()
        self.keep_together = keep_together
        self.content = content
        self.background = background
        self.accent = accent
        self.padding = padding
        self.spaceBefore = space_before
        self.spaceAfter = space_after
        self._sizes: list[float] = []

    def _inner_width(self, width: float) -> float:
        return width - 2 * self.padding[1] - 3

    def wrap(self, available_width: float, available_height: float) -> tuple[float, float]:
        inner = self._inner_width(available_width)
        self._sizes = [item.wrap(inner, available_height)[1] for item in self.content]
        spacing = sum(
            item.getSpaceAfter() + following.getSpaceBefore()
            for item, following in zip(self.content, self.content[1:], strict=False)
        )
        self.width = available_width
        self.height = sum(self._sizes) + spacing + 2 * self.padding[0]
        return self.width, self.height

    def split(self, available_width: float, available_height: float) -> list[Flowable]:
        if self.keep_together:
            return []
        inner = self._inner_width(available_width)
        room = available_height - 2 * self.padding[0]
        head: list[Flowable] = []
        for index, item in enumerate(self.content):
            height = item.wrap(inner, room)[1]
            if height <= room:
                head.append(item)
                room -= height + item.getSpaceAfter()
                continue
            parts = item.split(inner, room)
            if len(parts) < 2:
                tail = self.content[index:]
            else:
                head.append(parts[0])
                tail = [*parts[1:], *self.content[index + 1 :]]
            break
        else:
            return [self]
        if not head or all(getattr(item, "keepWithNext", False) for item in head):
            return []
        options = {"background": self.background, "accent": self.accent, "padding": self.padding}
        return [
            _Callout(head, space_after=0, **options),
            _Callout(tail, space_before=0, space_after=self.spaceAfter, **options),
        ]

    def draw(self) -> None:
        canvas = self.canv
        canvas.saveState()
        canvas.setFillColor(self.background)
        canvas.rect(0, 0, self.width, self.height, stroke=0, fill=1)
        canvas.setFillColor(self.accent)
        canvas.rect(0, 0, 3, self.height, stroke=0, fill=1)
        canvas.restoreState()
        y = self.height - self.padding[0]
        previous: Flowable | None = None
        for item, height in zip(self.content, self._sizes, strict=True):
            if previous is not None:
                y -= previous.getSpaceAfter() + item.getSpaceBefore()
            y -= height
            item.drawOn(canvas, 3 + self.padding[1], y)
            previous = item


class _Table(LongTable):
    """Tableau qui garde au moins trois lignes de part et d'autre d'un saut de page."""

    MIN_ROWS = 3

    def split(self, available_width: float, available_height: float) -> list[Flowable]:
        body_rows = len(self._cellvalues) - self.repeatRows
        if body_rows < 2 * self.MIN_ROWS:
            return super().split(available_width, available_height)
        self._calc(available_width, available_height)
        heights = self._rowHeights
        used = sum(heights[: self.repeatRows])
        fitting = 0
        for height in heights[self.repeatRows :]:
            if used + height > available_height:
                break
            used += height
            fitting += 1
        if fitting >= body_rows or body_rows - fitting >= self.MIN_ROWS:
            return super().split(available_width, available_height)
        # Avancer la coupure pour laisser au moins trois lignes sur la page suivante.
        head = body_rows - self.MIN_ROWS
        if head < self.MIN_ROWS:
            return []
        return super().split(available_width, sum(heights[: self.repeatRows + head]) + 0.5)


class _SectionRule(HRFlowable):
    """Filet entre deux sections, omis en haut de page sous le filet de l'en-tête."""

    def draw(self) -> None:
        frame = getattr(getattr(self.canv, "_doctemplate", None), "frame", None)
        if not getattr(frame, "_atTop", False):
            super().draw()


class _ChartSection(Flowable):
    """Section avec graphique, gardée d'un bloc : le graphique rétrécit un peu
    plutôt que de laisser un grand blanc en bas de page."""

    MIN_SCALE = 0.75

    def __init__(self, items: list[Flowable], image: Image, frame_height: float) -> None:
        super().__init__()
        self.items = items
        self.image = image
        self.frame_height = frame_height
        self.natural = (image.drawWidth, image.drawHeight)
        self._others = 0.0
        self._sizes: list[float] = []

    def getSpaceBefore(self) -> float:  # noqa: N802 (API ReportLab)
        return self.items[0].getSpaceBefore()

    def getSpaceAfter(self) -> float:  # noqa: N802 (API ReportLab)
        return self.items[-1].getSpaceAfter()

    def wrap(self, available_width: float, available_height: float) -> tuple[float, float]:
        self.image.drawWidth, self.image.drawHeight = self.natural
        self._sizes = [item.wrap(available_width, 0xFFFFFFF)[1] for item in self.items]
        spacing = sum(
            item.getSpaceAfter() + following.getSpaceBefore()
            for item, following in zip(self.items, self.items[1:], strict=False)
        )
        image_height = self.natural[1]
        others = sum(self._sizes) + spacing - image_height
        self._others = others
        scale = 1.0
        if others + image_height > available_height:
            fitted = (available_height - others) / image_height
            if fitted >= self.MIN_SCALE:
                scale = fitted
        self.image.drawWidth = self.natural[0] * scale
        self.image.drawHeight = image_height * scale
        self._sizes[self.items.index(self.image)] = self.image.drawHeight
        self.width = available_width
        self.height = others + self.image.drawHeight
        return self.width, self.height

    def split(self, available_width: float, available_height: float) -> list[Flowable]:
        # Trop haut même réduit : passer d'un bloc à la page suivante (liste vide),
        # sauf si le bloc dépasse une page entière ; il suit alors le flux normal.
        self.wrap(available_width, available_height)
        self.image.drawWidth, self.image.drawHeight = self.natural
        # Un long texte commence ici ; seule sa fin accompagne le graphique.
        text_index = self.items.index(self.image) - 1
        text = self.items[text_index]
        if isinstance(text, Paragraph) and text_index > 0:
            above = sum(self._sizes[:text_index]) + sum(
                item.getSpaceAfter() + following.getSpaceBefore()
                for item, following in zip(
                    self.items[:text_index], self.items[1 : text_index + 1], strict=True
                )
            )
            # Au moins deux lignes du texte restent avec le graphique.
            keep = 2 * text.style.leading + 1
            room = min(available_height - above, self._sizes[text_index] - keep)
            parts = text.split(available_width, room)
            if len(parts) == 2:
                rest = _ChartSection(
                    [parts[1], *self.items[text_index + 1 :]], self.image, self.frame_height
                )
                return [*self.items[:text_index], parts[0], rest]
        if self._others + self.natural[1] * self.MIN_SCALE <= self.frame_height:
            return []
        return list(self.items)

    def draw(self) -> None:
        y = self.height
        previous: Flowable | None = None
        for item, height in zip(self.items, self._sizes, strict=True):
            if previous is not None:
                y -= previous.getSpaceAfter() + item.getSpaceBefore()
            y -= height
            item.drawOn(self.canv, 0, y)
            previous = item


def _plain_text(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    # Espaces fines absentes de la police : les remplacer par leurs équivalents.
    normalized = normalized.replace("\u202f", "\u00a0").replace("\u2009", " ")
    return escape(normalized, quote=False).replace("\n", "<br/>")


def _paragraph(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_plain_text(text), style)


def _cell(value: SqlValue, column: str = "") -> str:
    if (french := french_value(value, column=column)) is not None:
        return french
    text = format_value(value)
    return text if len(text) <= TABLE_CELL_CHARS else text[:TABLE_CELL_CHARS] + "…"


def _table(
    result: SqlResult, width: float, styles: dict[str, ParagraphStyle], *, ionis: bool
) -> list[Flowable]:
    if not result.rows:
        return [_paragraph("Aucune ligne dans le résultat SQL.", styles["note"])]
    numeric = [kind in {"integer", "real"} for kind in result.types]
    shown = result.rows[:TABLE_DISPLAY_ROWS]
    labels = [column.replace("_", " ").strip() for column in result.columns]
    labels = [label[:1].upper() + label[1:] for label in labels]
    texts = [
        [_cell(value, column) for value, column in zip(row, result.columns, strict=True)]
        for row in shown
    ]

    def cell_style(index: int) -> ParagraphStyle:
        if numeric[index]:
            return styles["cell_number"]
        return styles["cell_first"] if index == 0 else styles["cell"]

    rows = [
        [
            _paragraph(label, styles["column_number" if is_number else "column"])
            for label, is_number in zip(labels, numeric, strict=True)
        ]
    ]
    rows.extend(
        [_paragraph(text, cell_style(index)) for index, text in enumerate(row)] for row in texts
    )
    # Réserver davantage de place aux libellés, sans laisser une valeur isolée
    # monopoliser la largeur. Les cellules restent sécables sur plusieurs lignes.
    weights = []
    floors = []
    for index, label in enumerate(labels):
        values = [pdfmetrics.stringWidth(row[index], BODY_FONT, 8.8) for row in texts]
        lengths = sorted([pdfmetrics.stringWidth(label, BOLD_FONT, 8), *values])
        typical = lengths[min(len(lengths) - 1, int(len(lengths) * 0.8))]
        # Une colonne de texte aux valeurs parfois longues garde de la place.
        wanted = typical if numeric[index] else max(typical, lengths[-1] * 0.6)
        weights.append(max(55, min(wanted + 20, 220)))
        # Les valeurs courtes (nombres, dates, codes) ne passent jamais à la ligne.
        longest = max(values)
        floors.append(longest + 13 if longest <= 95 else 0)
    widths = [width * weight / sum(weights) for weight in weights]
    for _ in range(len(widths)):
        short = [index for index, w in enumerate(widths) if w < floors[index]]
        if not short:
            break
        for index in short:
            widths[index] = floors[index]
        flexible = [index for index in range(len(widths)) if widths[index] > floors[index]]
        spare = width - sum(widths)
        if not flexible or spare >= 0:
            break
        share = sum(widths[index] for index in flexible)
        for index in flexible:
            widths[index] += spare * widths[index] / share
    rule = IONIS_RULE if ionis else RULE
    table = _Table(
        rows,
        colWidths=widths,
        repeatRows=1,
        splitInRow=1,
        spaceBefore=12,
        spaceAfter=8,
        style=[
            ("LINEBELOW", (0, 0), (-1, 0), 1.1, IONIS_INK if ionis else INK),
            ("LINEBELOW", (0, 1), (-1, -1), 0.45, rule),
            ("VALIGN", (0, 0), (-1, 0), "BOTTOM"),
            ("VALIGN", (0, 1), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (0, -1), 0),
            ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, 0), 0),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
            ("TOPPADDING", (0, 1), (-1, -1), 6.5),
            ("BOTTOMPADDING", (0, 1), (-1, -1), 6.5),
        ],
    )
    if len(result.rows) <= TABLE_DISPLAY_ROWS:
        return [table]
    note = f"{TABLE_DISPLAY_ROWS} premières lignes sur {len(result.rows)}."
    return [table, _paragraph(note, styles["note"])]


@cache
def _mosaic() -> ImageReader:
    """Planche de vignettes en gris, très atténuée et fondue à gauche dans le bandeau."""
    directory = Path(__file__).with_name("thumbnails")
    tile_width, tile_height, gap = 480, 270, 6
    rows = -(-len(CHANNEL_VIDEO_IDS) // MOSAIC_COLUMNS)
    ink = (0x19, 0x19, 0x1B)
    sheet = PilImage.new("RGB", (MOSAIC_COLUMNS * tile_width, rows * tile_height), ink)
    for index, video_id in enumerate(CHANNEL_VIDEO_IDS):
        column, row = index % MOSAIC_COLUMNS, index // MOSAIC_COLUMNS
        with PilImage.open(directory / f"{video_id}.jpg") as source:
            thumbnail = source.convert("L").convert("RGB")
        # Rogner les bords : certaines vignettes ont un liseré blanc ou noir incrusté.
        inset_x, inset_y = thumbnail.width * 0.025, thumbnail.height * 0.025
        thumbnail = thumbnail.crop(
            (inset_x, inset_y, thumbnail.width - inset_x, thumbnail.height - inset_y)
        ).resize((tile_width - gap, tile_height - gap), PilImage.Resampling.LANCZOS)
        sheet.paste(thumbnail, (column * tile_width + gap // 2, row * tile_height + gap // 2))
    background = PilImage.new("RGB", sheet.size, ink)
    sheet = PilImage.blend(background, sheet, MOSAIC_OPACITY)
    fade = PilImage.new("L", sheet.size, 0)
    draw = ImageDraw.Draw(fade)
    reach = int(sheet.width * 0.5)
    for x in range(reach):
        draw.line([(x, 0), (x, sheet.height)], fill=int(255 * (1 - x / reach) ** 1.4))
    sheet = PilImage.composite(background, sheet, fade)
    buffer = BytesIO()
    sheet.save(buffer, format="JPEG", quality=88)
    buffer.seek(0)
    return ImageReader(buffer)


def _draw_ionis_masthead(canvas: Canvas) -> None:
    width, height = A4
    depth = IONIS_MASTHEAD_HEIGHT
    bottom = height - depth
    canvas.saveState()
    canvas.setFillColor(IONIS_INK)
    canvas.rect(0, bottom, width, depth, fill=1, stroke=0)

    mosaic = _mosaic()
    image_width, image_height = mosaic.getSize()
    mosaic_width = depth * image_width / image_height
    canvas.drawImage(mosaic, width - mosaic_width, bottom, mosaic_width, depth)

    top = height - 12.5 * mm
    canvas.setFillColor(IONIS_RED)
    canvas.roundRect(LEFT_MARGIN, top, 7 * mm, 4.9 * mm, 1.2 * mm, stroke=0, fill=1)
    play = canvas.beginPath()
    play.moveTo(LEFT_MARGIN + 2.7 * mm, top + 1.15 * mm)
    play.lineTo(LEFT_MARGIN + 4.9 * mm, top + 2.45 * mm)
    play.lineTo(LEFT_MARGIN + 2.7 * mm, top + 3.75 * mm)
    play.close()
    canvas.setFillColor(white)
    canvas.drawPath(play, stroke=0, fill=1)
    canvas.setFont(BOLD_FONT, 9.5)
    canvas.drawString(LEFT_MARGIN + 9.5 * mm, top + 1.3 * mm, "IONIS-STM")
    canvas.setFont(BOLD_FONT, 19)
    canvas.drawString(LEFT_MARGIN, bottom + 12.5 * mm, "Rapport d’analyse")
    canvas.setFillColor(HexColor("#a9a6a3"))
    canvas.setFont(MEDIUM_FONT, 7.5)
    canvas.drawString(LEFT_MARGIN, bottom + 6.5 * mm, "Chaîne YouTube")
    canvas.setFillColor(IONIS_RED)
    canvas.rect(0, bottom - 2, width, 2, stroke=0, fill=1)
    canvas.restoreState()


def _story(
    report: PreparedReport, width: float, height: float, *, ionis: bool, question: str | None
) -> list[Flowable]:
    styles = _styles(ionis)
    accent = IONIS_RED if ionis else TEAL
    number_color = "#c4161d" if ionis else "#167f7a"
    story: list[Flowable] = []
    if ionis:
        story.append(Spacer(1, IONIS_MASTHEAD_HEIGHT + 12 * mm - TOP_MARGIN))
    else:
        story.append(Spacer(1, 4 * mm))
    if question is None:
        story.append(_paragraph(report.title, styles["title"]))
    else:
        story.extend(
            [
                _paragraph("Votre demande initiale :", styles["label"]),
                _paragraph(question, styles["question"]),
            ]
        )
    story.append(
        _Callout(
            [
                _paragraph("Synthèse", styles["summary_label"]),
                _paragraph(report.summary, styles["summary"]),
            ],
            background=IONIS_TINT if ionis else TINT,
            accent=accent,
            padding=(15, 18),
            space_after=6,
        )
    )
    for index, section in enumerate(report.sections, start=1):
        divider = _SectionRule(
            width="100%",
            hAlign="LEFT",
            thickness=0.5,
            color=IONIS_RULE if ionis else RULE,
            spaceBefore=24,
            spaceAfter=14,
        )
        divider.keepWithNext = True
        section_text = _paragraph(section.text, styles["body"])
        section_text.keepWithNext = bool(section.chart)
        number_size = 11 if ionis else 13
        items: list[Flowable] = [
            divider,
            Paragraph(
                f'<font name="{BOLD_FONT}" color="{number_color}" size="{number_size}">'
                f"{index:02d}</font>&nbsp;&nbsp;&nbsp;{_plain_text(section.heading)}",
                styles["heading"],
            ),
            section_text,
        ]
        if section.chart:
            chart = section.chart
            image = Image(str(chart.path), width=width, height=height * 0.5, kind="proportional")
            image.hAlign = "LEFT"
            image.spaceBefore = 12
            image.spaceAfter = 6
            items.append(image)
            if chart.missing_rows:
                image.keepWithNext = True
                note = f"Lignes écartées faute de valeur sur un axe ({chart.missing_rows})."
                items.append(_paragraph(note, styles["note"]))
            story.append(_ChartSection(items, image, height))
        else:
            story.extend(items)
        if section.table is not None:
            story.extend(_table(section.table, width, styles, ionis=ionis))
    if report.audit.unsupported:
        warning: list[Flowable] = [
            _paragraph("Chiffres à vérifier", styles["warning_title"]),
            _paragraph(
                "Les valeurs suivantes n’ont pas de correspondance dans les résultats SQL "
                "de cette analyse.",
                styles["warning"],
            ),
        ]
        warning.extend(
            Paragraph(
                _plain_text(f"{issue.field} ({issue.literal})"),
                styles["warning_item"],
                bulletText="•",
            )
            for issue in report.audit.unsupported
        )
        story.extend(
            [
                Spacer(1, 22),
                _Callout(
                    warning,
                    background=WARNING_TINT,
                    accent=WARNING,
                    padding=(13, 16),
                    keep_together=len(report.audit.unsupported) <= 12,
                ),
            ]
        )
    return story


def _draw_header(canvas: Canvas, *, ionis: bool) -> None:
    if ionis:
        canvas.saveState()
        canvas.setFillColor(IONIS_PAGE)
        canvas.rect(0, 0, *A4, stroke=0, fill=1)
        canvas.restoreState()
    if ionis and canvas.getPageNumber() == 1:
        _draw_ionis_masthead(canvas)
        return
    width, height = A4
    right = width - RIGHT_MARGIN
    baseline = height - 14 * mm
    rule_y = height - 20 * mm
    accent = IONIS_RED if ionis else TEAL
    canvas.saveState()
    canvas.setFillColor(accent)
    if ionis:
        canvas.roundRect(LEFT_MARGIN, baseline - 1, 21, 14, 4, stroke=0, fill=1)
        play = canvas.beginPath()
        play.moveTo(LEFT_MARGIN + 8, baseline + 2)
        play.lineTo(LEFT_MARGIN + 14, baseline + 6)
        play.lineTo(LEFT_MARGIN + 8, baseline + 10)
        play.close()
        canvas.setFillColor(white)
        canvas.drawPath(play, stroke=0, fill=1)
    else:
        for index, bar_height in enumerate((5, 9, 14)):
            canvas.rect(LEFT_MARGIN + index * 6, baseline, 4, bar_height, stroke=0, fill=1)
    canvas.setFillColor(IONIS_INK if ionis else INK)
    canvas.setFont(BOLD_FONT, 11.5)
    brand_x = LEFT_MARGIN + 28
    brand = "IONIS-STM" if ionis else "Agent SQL"
    canvas.drawString(brand_x, baseline, brand)
    canvas.setFont(MEDIUM_FONT, 8)
    canvas.setFillColor(IONIS_MUTED if ionis else MUTED)
    if ionis:
        canvas.drawString(
            brand_x + pdfmetrics.stringWidth(brand, BOLD_FONT, 11.5) + 8, baseline, "Chaîne YouTube"
        )
    canvas.drawRightString(right, baseline, "Rapport d’analyse")
    canvas.setStrokeColor(IONIS_RULE if ionis else RULE)
    canvas.line(LEFT_MARGIN, rule_y, right, rule_y)
    canvas.setStrokeColor(accent)
    canvas.setLineWidth(2)
    canvas.line(LEFT_MARGIN, rule_y, LEFT_MARGIN + 21, rule_y)
    canvas.restoreState()


class _ReportCanvas(Canvas):
    def __init__(self, *args, source: str, ionis: bool, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._source = source
        self._ionis = ionis
        self._pages: list[dict[str, object]] = []

    def showPage(self) -> None:
        self._pages.append(vars(self).copy())
        self._startPage()

    def save(self) -> None:
        pages = self._pages
        for page in pages:
            vars(self).update(page)
            right_edge = A4[0] - RIGHT_MARGIN
            self.saveState()
            self.setStrokeColor(IONIS_RULE if self._ionis else RULE)
            self.setLineWidth(0.6)
            self.line(LEFT_MARGIN, 15 * mm, right_edge, 15 * mm)
            self.setFillColor(IONIS_MUTED if self._ionis else MUTED)
            self.setFont(BODY_FONT, 8)
            source_x = LEFT_MARGIN
            if self._ionis:
                self.setFillColor(IONIS_RED)
                self.circle(LEFT_MARGIN + mm, 9.5 * mm, 0.85 * mm, stroke=0, fill=1)
                self.setFillColor(IONIS_MUTED)
                source_x += 4 * mm
            source = self._source
            available = right_edge - source_x - 55
            while source and pdfmetrics.stringWidth(source, BODY_FONT, 8) > available:
                source = source[:-1]
            if source != self._source:
                source = source[:-1] + "…"
            self.drawString(source_x, 8.5 * mm, source)
            number = f"{self.getPageNumber()} / {len(pages)}"
            self.setFont(BOLD_FONT, 8)
            self.drawRightString(right_edge, 8.5 * mm, number)
            self.restoreState()
            super().showPage()
        super().save()


def _render_pdf(
    report: PreparedReport, source: str, theme: PdfTheme, question: str | None
) -> bytes:
    ionis = theme == "ionis"
    _register_fonts()
    buffer = BytesIO()
    document = BaseDocTemplate(
        buffer,
        pagesize=A4,
        title=report.title,
        leftMargin=LEFT_MARGIN,
        rightMargin=RIGHT_MARGIN,
        topMargin=TOP_MARGIN,
        bottomMargin=BOTTOM_MARGIN,
        lang="fr",
    )
    frame = Frame(
        LEFT_MARGIN,
        BOTTOM_MARGIN,
        document.width,
        document.height,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    document.addPageTemplates(
        PageTemplate(
            id="rapport", frames=[frame], onPage=lambda canvas, _: _draw_header(canvas, ionis=ionis)
        )
    )
    try:
        document.build(
            _story(report, document.width, document.height, ionis=ionis, question=question),
            canvasmaker=lambda *args, **kwargs: _ReportCanvas(
                *args, source=source, ionis=ionis, **kwargs
            ),
        )
    except LayoutError as error:
        raise PdfError(f"Impossible de mettre en page le rapport : {error}") from error
    return buffer.getvalue()


class PdfRenderer:
    def __init__(self, source: str = "Données Olist", *, theme: PdfTheme = "default") -> None:
        self.source = source
        self.theme = theme

    def write(self, report: PreparedReport, output: Path, *, question: str | None = None) -> Path:
        """Écrire le PDF complet, puis le publier à la destination demandée."""
        if output.suffix.lower() != ".pdf":
            raise PdfError("Le fichier de sortie doit avoir l'extension .pdf.")
        pdf = _render_pdf(report, self.source, self.theme, question)
        if not pdf.startswith(b"%PDF-"):
            raise PdfError("ReportLab n'a pas produit un document PDF valide.")
        output.parent.mkdir(parents=True, exist_ok=True)
        staged: Path | None = None
        try:
            with NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as stream:
                staged = Path(stream.name)
                stream.write(pdf)
            staged.replace(output)
        finally:
            if staged is not None:
                staged.unlink(missing_ok=True)
        return output
