"""Экспорт вариантов в документы Word (.docx) и PDF."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence
from xml.sax.saxutils import escape

from .data_loader import QuestionBank

DEFAULT_TITLE = "Экзаменационные варианты"
DEFAULT_SUBTITLE_PREFIX = "Вариантов"


def _prepare_path(path: str | Path, suffix: str) -> Path:
    result = Path(path)
    if result.suffix.lower() != suffix:
        result = result.with_suffix(suffix)
    result.parent.mkdir(parents=True, exist_ok=True)
    return result


def _validate(variants: Sequence[Sequence[int]], bank: QuestionBank) -> None:
    if not variants:
        raise ValueError("Нет вариантов для экспорта.")
    for number, variant in enumerate(variants, start=1):
        if not variant:
            raise ValueError(f"Вариант {number} пуст.")
        for question_id in variant:
            if question_id not in bank.by_id:
                raise ValueError(f"В варианте {number} есть вопрос с неизвестным ID {question_id}.")


def _default_subtitle(variants: Sequence[Sequence[int]]) -> str:
    sizes = {len(variant) for variant in variants}
    if len(sizes) == 1:
        return f"{DEFAULT_SUBTITLE_PREFIX}: {len(variants)} · Вопросов в каждом варианте: {sizes.pop()}"
    return f"{DEFAULT_SUBTITLE_PREFIX}: {len(variants)}"


# --------------------------------------------------------------------------- #
#                                  Word                                       #
# --------------------------------------------------------------------------- #

def export_variants_docx(
    variants: Sequence[Sequence[int]],
    bank: QuestionBank,
    path: str | Path,
    *,
    title: str = DEFAULT_TITLE,
    subtitle: str | None = None,
) -> Path:
    """Сохраняет все варианты в документ Word (каждый вариант — с новой страницы)."""

    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    _validate(variants, bank)
    target = _prepare_path(path, ".docx")
    subtitle_text = subtitle if subtitle is not None else _default_subtitle(variants)

    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.top_margin = Cm(1.8)
    section.bottom_margin = Cm(1.8)

    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Times New Roman")
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(0)

    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.paragraph_format.space_after = Pt(4)
    run = heading.add_run(title)
    run.bold = True
    run.font.name = "Times New Roman"
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(0x16, 0x32, 0x4F)

    if subtitle_text:
        subtitle_paragraph = document.add_paragraph()
        subtitle_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        subtitle_paragraph.paragraph_format.space_after = Pt(14)
        run = subtitle_paragraph.add_run(subtitle_text)
        run.font.name = "Times New Roman"
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(0x5B, 0x6B, 0x7C)

    for variant_index, variant in enumerate(variants, start=1):
        if variant_index > 1:
            document.add_page_break()

        variant_heading = document.add_paragraph()
        variant_heading.paragraph_format.space_after = Pt(8)
        variant_heading.paragraph_format.keep_with_next = True
        run = variant_heading.add_run(f"Вариант {variant_index}")
        run.bold = True
        run.font.name = "Times New Roman"
        run.font.size = Pt(14)
        run.font.color.rgb = RGBColor(0x1F, 0x5F, 0x8B)

        for question_index, question_id in enumerate(variant, start=1):
            question = bank.by_id[question_id]

            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(0.75)
            paragraph.paragraph_format.first_line_indent = Cm(-0.75)
            paragraph.paragraph_format.space_after = Pt(1)
            paragraph.paragraph_format.keep_with_next = True
            run = paragraph.add_run(f"{question_index}. ")
            run.bold = True
            paragraph.add_run(question.text)

            meta = document.add_paragraph()
            meta.paragraph_format.left_indent = Cm(0.75)
            meta.paragraph_format.space_after = Pt(7)
            run = meta.add_run(
                f"Тема: {question.topic}  ·  Сложность: {question.difficulty} из 5"
            )
            run.italic = True
            run.font.size = Pt(8.5)
            run.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    document.core_properties.title = title
    document.core_properties.author = "Генератор вариантов экзаменационных вопросов"
    document.save(str(target))
    return target


# --------------------------------------------------------------------------- #
#                                  PDF                                        #
# --------------------------------------------------------------------------- #

def _find_cyrillic_font_files() -> tuple[Path, Path]:
    """Ищет TTF-шрифты с кириллицей: сначала DejaVu Sans из matplotlib, затем Arial."""

    candidates: list[tuple[Path, Path]] = []
    try:
        import matplotlib

        fonts_dir = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        candidates.append((fonts_dir / "DejaVuSans.ttf", fonts_dir / "DejaVuSans-Bold.ttf"))
    except Exception:  # pragma: no cover - зависит от окружения
        pass
    candidates.extend(
        [
            (
                Path(r"C:\Windows\Fonts\arial.ttf"),
                Path(r"C:\Windows\Fonts\arialbd.ttf"),
            ),
            (
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            ),
            (
                Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
                Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
            ),
        ]
    )
    for regular, bold in candidates:
        if regular.is_file() and bold.is_file():
            return regular, bold
    raise RuntimeError(
        "Не найден TTF-шрифт с поддержкой кириллицы (DejaVu Sans или Arial) для экспорта в PDF."
    )


def _register_pdf_fonts() -> tuple[str, str]:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    regular_name = "ExamVariantSans"
    bold_name = "ExamVariantSans-Bold"
    registered = set(pdfmetrics.getRegisteredFontNames())
    if regular_name not in registered or bold_name not in registered:
        regular_file, bold_file = _find_cyrillic_font_files()
        pdfmetrics.registerFont(TTFont(regular_name, str(regular_file)))
        pdfmetrics.registerFont(TTFont(bold_name, str(bold_file)))
        pdfmetrics.registerFontFamily(
            regular_name,
            normal=regular_name,
            bold=bold_name,
            italic=regular_name,
            boldItalic=bold_name,
        )
    return regular_name, bold_name


def export_variants_pdf(
    variants: Sequence[Sequence[int]],
    bank: QuestionBank,
    path: str | Path,
    *,
    title: str = DEFAULT_TITLE,
    subtitle: str | None = None,
) -> Path:
    """Сохраняет все варианты в PDF (каждый вариант — с новой страницы)."""

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
    )

    _validate(variants, bank)
    target = _prepare_path(path, ".pdf")
    subtitle_text = subtitle if subtitle is not None else _default_subtitle(variants)
    regular_font, bold_font = _register_pdf_fonts()

    title_style = ParagraphStyle(
        "ExamTitle",
        fontName=bold_font,
        fontSize=18,
        leading=22,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#16324F"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "ExamSubtitle",
        fontName=regular_font,
        fontSize=10,
        leading=13,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#5B6B7C"),
        spaceAfter=10,
    )
    variant_style = ParagraphStyle(
        "ExamVariant",
        fontName=bold_font,
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#1F5F8B"),
        spaceAfter=6,
    )
    question_style = ParagraphStyle(
        "ExamQuestion",
        fontName=regular_font,
        fontSize=11,
        leading=15.5,
        leftIndent=18,
        firstLineIndent=-18,
        spaceAfter=1,
        keepWithNext=True,
    )
    meta_style = ParagraphStyle(
        "ExamMeta",
        fontName=regular_font,
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#64748B"),
        leftIndent=18,
        spaceAfter=8,
    )

    story: list = [
        Paragraph(escape(title), title_style),
        Paragraph(escape(subtitle_text), subtitle_style),
        Spacer(1, 4),
    ]

    for variant_index, variant in enumerate(variants, start=1):
        if variant_index > 1:
            story.append(PageBreak())
        story.append(Paragraph(f"Вариант {variant_index}", variant_style))
        story.append(
            HRFlowable(
                width="100%",
                thickness=0.8,
                color=colors.HexColor("#D7E1EB"),
                spaceBefore=0,
                spaceAfter=10,
            )
        )
        for question_index, question_id in enumerate(variant, start=1):
            question = bank.by_id[question_id]
            story.append(
                Paragraph(
                    f"<b>{question_index}.</b> {escape(question.text)}",
                    question_style,
                )
            )
            story.append(
                Paragraph(
                    f"Тема: {escape(question.topic)} &nbsp;·&nbsp; "
                    f"Сложность: {question.difficulty} из 5",
                    meta_style,
                )
            )

    def draw_footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont(regular_font, 8.5)
        canvas.setFillColor(colors.HexColor("#7A8A9A"))
        canvas.drawCentredString(A4[0] / 2, 1.0 * cm, f"Страница {doc.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        str(target),
        pagesize=A4,
        leftMargin=1.9 * cm,
        rightMargin=1.9 * cm,
        topMargin=1.7 * cm,
        bottomMargin=1.7 * cm,
        title=title,
        author="Генератор вариантов экзаменационных вопросов",
    )
    document.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return target
