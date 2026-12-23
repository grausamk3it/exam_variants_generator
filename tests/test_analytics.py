"""Тесты аналитики: матрица пересечений, уникальность, распределение сложности."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from exam_generator.analytics import (  # noqa: E402
    difficulty_statistics,
    overlap_matrix,
    uniqueness_report,
)
from exam_generator.data_loader import load_question_bank  # noqa: E402
from exam_generator.genetic import GAConfig, generate_variants  # noqa: E402

DATA_FILE = PROJECT_ROOT / "data" / "questions.csv"


class OverlapMatrixTests(unittest.TestCase):
    def test_matrix_values(self) -> None:
        variants = [[1, 2, 3], [2, 3, 4], [5, 6, 7]]
        matrix = overlap_matrix(variants)
        self.assertEqual(
            matrix,
            [
                [3, 2, 0],
                [2, 3, 0],
                [0, 0, 3],
            ],
        )
        # Матрица симметрична, на диагонали — размер варианта.
        for i, row in enumerate(matrix):
            self.assertEqual(row[i], len(set(variants[i])))
            for j, value in enumerate(row):
                self.assertEqual(value, matrix[j][i])

    def test_empty_and_single(self) -> None:
        self.assertEqual(overlap_matrix([]), [])
        self.assertEqual(overlap_matrix([[1, 2], [1, 2]]), [[2, 2], [2, 2]])


class UniquenessReportTests(unittest.TestCase):
    def test_handcrafted_example(self) -> None:
        variants = [[1, 2, 3], [2, 3, 4], [4, 5, 6]]
        report = uniqueness_report(variants)

        self.assertEqual(report.total_slots, 9)
        self.assertEqual(report.distinct_used, 6)
        self.assertAlmostEqual(report.overall_uniqueness_percent, 100.0 * 6 / 9)
        self.assertAlmostEqual(report.total_overlap, 3)
        self.assertAlmostEqual(report.average_variant_uniqueness_percent, (100 / 3 + 0 + 200 / 3) / 3)

        first, second, third = report.rows
        self.assertEqual((first.number, first.total, first.unique_count), (1, 3, 1))
        self.assertAlmostEqual(first.uniqueness_percent, 100.0 / 3)
        self.assertEqual(first.max_overlap, 2)
        self.assertAlmostEqual(first.mean_jaccard_percent, 25.0)  # (50 % + 0 %) / 2

        self.assertEqual((second.number, second.unique_count), (2, 0))
        self.assertAlmostEqual(second.uniqueness_percent, 0.0)
        self.assertEqual(second.max_overlap, 2)
        self.assertAlmostEqual(second.mean_jaccard_percent, 35.0)  # (50 % + 20 %) / 2

        self.assertEqual((third.number, third.unique_count), (3, 2))
        self.assertAlmostEqual(third.uniqueness_percent, 200.0 / 3)
        self.assertEqual(third.max_overlap, 1)
        self.assertAlmostEqual(third.mean_jaccard_percent, 10.0)  # (0 % + 20 %) / 2

    def test_duplicate_inside_variant_is_counted_once(self) -> None:
        report = uniqueness_report([[1, 1, 2]])
        # Множество вопросов варианта: {1, 2}; второй вариант отсутствует.
        self.assertEqual(report.rows[0].total, 3)
        self.assertEqual(report.rows[0].unique_count, 2)
        self.assertEqual(report.distinct_used, 2)
        self.assertEqual(report.rows[0].max_overlap, 0)

    def test_empty(self) -> None:
        report = uniqueness_report([])
        self.assertEqual(report.rows, ())
        self.assertEqual(report.total_slots, 0)
        self.assertEqual(report.distinct_used, 0)
        self.assertEqual(report.overall_uniqueness_percent, 0.0)
        self.assertEqual(report.total_overlap, 0)

    def test_single_variant_is_fully_unique(self) -> None:
        report = uniqueness_report([[1, 2, 3]])
        self.assertEqual(report.rows[0].uniqueness_percent, 100.0)
        self.assertEqual(report.rows[0].max_overlap, 0)
        self.assertEqual(report.rows[0].mean_jaccard_percent, 0.0)
        self.assertEqual(report.overall_uniqueness_percent, 100.0)


class DifficultyStatisticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)

    def test_one_question_of_each_level(self) -> None:
        # В первой теме ID 1–3 имеют сложность 1, 4–7 — 2, 8–13 — 3, 14–17 — 4, 18–20 — 5.
        variant = [1, 4, 8, 14, 18]
        stats = difficulty_statistics([variant], self.bank, 2.5)
        self.assertEqual(len(stats), 1)
        item = stats[0]
        self.assertEqual(item.number, 1)
        self.assertAlmostEqual(item.average, 3.0)
        self.assertAlmostEqual(item.deviation, 0.5)
        self.assertEqual(item.minimum, 1)
        self.assertEqual(item.maximum, 5)
        self.assertEqual(item.counts, (1, 1, 1, 1, 1))

    def test_histogram_and_target(self) -> None:
        variant = [1, 2, 3, 4, 5, 8, 9, 10, 14, 18]
        # Сложности: 1,1,1,2,2, 3,3,3,4,5 → сумма 25, средняя 2.5.
        stats = difficulty_statistics([variant], self.bank, 3.0)
        item = stats[0]
        self.assertAlmostEqual(item.average, 2.5)
        self.assertAlmostEqual(item.deviation, -0.5)
        self.assertEqual(item.minimum, 1)
        self.assertEqual(item.maximum, 5)
        self.assertEqual(item.counts, (3, 2, 3, 1, 1))
        self.assertEqual(sum(item.counts), 10)

    def test_empty_variant_is_handled(self) -> None:
        item = difficulty_statistics([[]], self.bank, 3.0)[0]
        self.assertEqual(item.number, 1)
        self.assertEqual(item.average, 0.0)
        self.assertEqual(item.deviation, -3.0)
        self.assertEqual((item.minimum, item.maximum), (0, 0))
        self.assertEqual(item.counts, (0, 0, 0, 0, 0))

    def test_generated_variants_are_balanced(self) -> None:
        for count in (3, 4, 5):
            with self.subTest(variant_count=count):
                result = generate_variants(self.bank, GAConfig(variant_count=count, seed=7))
                stats = difficulty_statistics(result.variants, self.bank, 3.0)
                self.assertEqual([item.number for item in stats], list(range(1, count + 1)))
                for item in stats:
                    self.assertAlmostEqual(item.average, 3.0, places=12)
                    self.assertAlmostEqual(item.deviation, 0.0, places=12)
                    self.assertEqual(sum(item.counts), 10)
                    self.assertGreaterEqual(item.minimum, 1)
                    self.assertLessEqual(item.maximum, 5)
                report = uniqueness_report(result.variants)
                self.assertEqual(report.total_overlap, 0)
                self.assertEqual(report.distinct_used, count * 10)
                self.assertAlmostEqual(report.overall_uniqueness_percent, 100.0)
                self.assertAlmostEqual(report.average_variant_uniqueness_percent, 100.0)
                for row in report.rows:
                    self.assertEqual(row.unique_count, 10)
                    self.assertEqual(row.max_overlap, 0)
                    self.assertEqual(row.mean_jaccard_percent, 0.0)

    def test_manual_duplicate_lowers_uniqueness(self) -> None:
        result = generate_variants(self.bank, GAConfig(seed=5))
        variants = [list(variant) for variant in result.variants]
        variants[1][0] = variants[0][0]  # повтор вопроса между вариантами 1 и 2
        report = uniqueness_report(variants)
        self.assertEqual(report.total_overlap, 1)
        self.assertEqual(report.rows[0].unique_count, 9)
        self.assertEqual(report.rows[1].unique_count, 9)
        self.assertEqual(report.rows[2].unique_count, 10)
        self.assertEqual(report.rows[1].max_overlap, 1)
        self.assertAlmostEqual(report.distinct_used, 29)
        self.assertAlmostEqual(report.overall_uniqueness_percent, 2900.0 / 30)
        # Jaccard: вариант 2 с вариантом 1 → 1/19, с вариантом 3 → 0/19.
        self.assertAlmostEqual(report.rows[1].mean_jaccard_percent, (100.0 / 19) / 2)
        self.assertEqual(overlap_matrix(variants)[0][1], 1)


if __name__ == "__main__":
    unittest.main()
