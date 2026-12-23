"""Тесты экспорта вариантов в Word (.docx) и PDF."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from exam_generator.data_loader import load_question_bank  # noqa: E402
from exam_generator.exporters import (  # noqa: E402
    export_variants_docx,
    export_variants_pdf,
)
from exam_generator.genetic import GAConfig, generate_variants  # noqa: E402

try:
    import docx  # noqa: F401
except ImportError:  # pragma: no cover
    docx = None

try:
    import reportlab  # noqa: F401
except ImportError:  # pragma: no cover
    reportlab = None

DATA_FILE = PROJECT_ROOT / "data" / "questions.csv"


class ExportTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)
        cls.result = generate_variants(cls.bank, GAConfig(seed=5))
        cls.variants = [list(variant) for variant in cls.result.variants]
        cls.three = generate_variants(cls.bank, GAConfig(seed=7))
        cls.five = generate_variants(cls.bank, GAConfig(variant_count=5, seed=7))

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()


@unittest.skipIf(docx is None, "не установлен python-docx")
class DocxExportTests(ExportTestBase):
    def _paragraph_texts(self, path: Path) -> list[str]:
        return [paragraph.text for paragraph in docx.Document(str(path)).paragraphs]

    def test_docx_is_created_and_readable(self) -> None:
        path = export_variants_docx(self.variants, self.bank, self.tmp / "variants.docx")
        self.assertEqual(path, self.tmp / "variants.docx")
        self.assertTrue(path.is_file())
        self.assertGreater(path.stat().st_size, 5000)
        self.assertTrue(path.read_bytes().startswith(b"PK"))  # zip-контейнер Office Open XML

    def test_docx_content_matches_variants(self) -> None:
        path = export_variants_docx(self.variants, self.bank, self.tmp / "variants.docx")
        texts = self._paragraph_texts(path)
        non_empty = [text for text in texts if text.strip()]

        self.assertEqual(non_empty[0], "Экзаменационные варианты")
        self.assertEqual(non_empty[1], "Вариантов: 3 · Вопросов в каждом варианте: 10")

        for number, variant in enumerate(self.variants, start=1):
            self.assertEqual(non_empty.count(f"Вариант {number}"), 1)
            for position, question_id in enumerate(variant, start=1):
                question = self.bank.by_id[question_id]
                self.assertIn(f"{position}. {question.text}", non_empty)
                self.assertIn(
                    f"Тема: {question.topic}  ·  Сложность: {question.difficulty} из 5",
                    non_empty,
                )

        # Заголовок + подзаголовок + 3 × (заголовок варианта + 10 вопросов + 10 подписей).
        self.assertEqual(len(non_empty), 2 + 3 * (1 + 10 + 10))

    def test_docx_has_page_break_before_each_next_variant(self) -> None:
        for result, expected_breaks in ((self.three, 2), (self.five, 4)):
            with self.subTest(variants=len(result.variants)):
                path = export_variants_docx(
                    result.variants, self.bank, self.tmp / f"breaks_{expected_breaks}.docx"
                )
                xml = docx.Document(str(path)).element.xml
                self.assertEqual(xml.count('w:type="page"'), expected_breaks)

    def test_docx_custom_title_and_subtitle(self) -> None:
        path = export_variants_docx(
            self.variants[:1],
            self.bank,
            self.tmp / "custom.docx",
            title="Пробный экзамен & <тест>",
            subtitle="Особый вариант",
        )
        texts = [text for text in self._paragraph_texts(path) if text.strip()]
        self.assertEqual(texts[0], "Пробный экзамен & <тест>")
        self.assertEqual(texts[1], "Особый вариант")
        self.assertEqual(texts[2], "Вариант 1")
        self.assertEqual(len(texts), 2 + 1 + 10 + 10)

    def test_docx_suffix_is_normalised(self) -> None:
        path_without_suffix = export_variants_docx(
            self.variants, self.bank, self.tmp / "no_suffix"
        )
        self.assertEqual(path_without_suffix.name, "no_suffix.docx")
        self.assertTrue(path_without_suffix.is_file())

        path_with_other_suffix = export_variants_docx(
            self.variants, self.bank, self.tmp / "other.txt"
        )
        self.assertEqual(path_with_other_suffix.name, "other.docx")
        self.assertTrue(path_with_other_suffix.is_file())

    def test_docx_creates_missing_directory(self) -> None:
        path = export_variants_docx(
            self.variants, self.bank, self.tmp / "nested" / "dir" / "file.docx"
        )
        self.assertTrue(path.is_file())

    def test_docx_rejects_invalid_variants(self) -> None:
        with self.assertRaisesRegex(ValueError, "Нет вариантов"):
            export_variants_docx([], self.bank, self.tmp / "empty.docx")
        with self.assertRaisesRegex(ValueError, "пуст"):
            export_variants_docx([[1, 2], []], self.bank, self.tmp / "empty_variant.docx")
        with self.assertRaisesRegex(ValueError, "неизвестным ID 99999"):
            export_variants_docx([[1, 99999]], self.bank, self.tmp / "bad_id.docx")
        self.assertFalse((self.tmp / "bad_id.docx").exists())


@unittest.skipIf(reportlab is None, "не установлен reportlab")
class PdfExportTests(ExportTestBase):
    def test_pdf_is_created_and_readable(self) -> None:
        path = export_variants_pdf(self.variants, self.bank, self.tmp / "variants.pdf")
        self.assertEqual(path, self.tmp / "variants.pdf")
        self.assertTrue(path.is_file())
        self.assertGreater(path.stat().st_size, 5000)
        data = path.read_bytes()
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))

    def test_pdf_has_one_page_per_variant(self) -> None:
        for result, expected_pages in ((self.three, 3), (self.five, 5)):
            with self.subTest(variants=len(result.variants)):
                path = export_variants_pdf(
                    result.variants, self.bank, self.tmp / f"pages_{expected_pages}.pdf"
                )
                data = path.read_bytes()
                pages = re.findall(rb"/Type\s*/Page\b", data)
                self.assertEqual(len(pages), expected_pages)
                self.assertTrue(
                    b"/Count " + str(expected_pages).encode() in data,
                    "в каталоге страниц PDF неверное число страниц",
                )

    def test_pdf_cyrillic_font_is_embedded(self) -> None:
        path = export_variants_pdf(self.variants, self.bank, self.tmp / "fonts.pdf")
        data = path.read_bytes()
        # ReportLab встраивает TTF-шрифт с кириллицей (DejaVu Sans или Arial)
        # как TrueType-поток FontFile2.
        self.assertTrue(b"/FontFile2" in data, "PDF должен содержать встроенный TrueType-шрифт")
        self.assertTrue(
            any(name in data for name in (b"DejaVuSans", b"Arial", b"ExamVariantSans")),
            "в PDF должен использоваться шрифт с поддержкой кириллицы",
        )

    def test_pdf_custom_title_and_single_variant(self) -> None:
        path = export_variants_pdf(
            self.variants[:1],
            self.bank,
            self.tmp / "single.pdf",
            title="Пробный экзамен & <тест>",
            subtitle="Особый вариант",
        )
        data = path.read_bytes()
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", data)), 1)
        self.assertTrue(b"/Title" in data)

    def test_pdf_suffix_is_normalised(self) -> None:
        path_without_suffix = export_variants_pdf(self.variants, self.bank, self.tmp / "no_suffix")
        self.assertEqual(path_without_suffix.name, "no_suffix.pdf")
        self.assertTrue(path_without_suffix.is_file())

        path_with_other_suffix = export_variants_pdf(
            self.variants, self.bank, self.tmp / "other.docx"
        )
        self.assertEqual(path_with_other_suffix.name, "other.pdf")
        self.assertTrue(path_with_other_suffix.is_file())

    def test_pdf_creates_missing_directory(self) -> None:
        path = export_variants_pdf(
            self.variants, self.bank, self.tmp / "nested" / "dir" / "file.pdf"
        )
        self.assertTrue(path.is_file())

    def test_pdf_rejects_invalid_variants(self) -> None:
        with self.assertRaisesRegex(ValueError, "Нет вариантов"):
            export_variants_pdf([], self.bank, self.tmp / "empty.pdf")
        with self.assertRaisesRegex(ValueError, "пуст"):
            export_variants_pdf([[1, 2], []], self.bank, self.tmp / "empty_variant.pdf")
        with self.assertRaisesRegex(ValueError, "неизвестным ID 99999"):
            export_variants_pdf([[1, 99999]], self.bank, self.tmp / "bad_id.pdf")
        self.assertFalse((self.tmp / "bad_id.pdf").exists())


if __name__ == "__main__":
    unittest.main()
