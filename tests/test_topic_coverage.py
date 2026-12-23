"""Тесты покрытия тем и собственной хеш-таблицы."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from exam_generator.data_loader import load_question_bank  # noqa: E402
from exam_generator.genetic import GAConfig, generate_variants  # noqa: E402
from exam_generator.topic_coverage import (  # noqa: E402
    CoverageReport,
    TopicHashTable,
    check_topic_coverage,
)

DATA_FILE = PROJECT_ROOT / "data" / "questions.csv"


class TopicHashTableTests(unittest.TestCase):
    def test_add_get_and_update(self) -> None:
        table = TopicHashTable()
        self.assertEqual(len(table), 0)
        self.assertEqual(table.get("нет"), 0)
        self.assertEqual(table.get("нет", -1), -1)
        self.assertNotIn("нет", table)

        table.add("Базы данных")
        table.add("Базы данных")
        table.add("Базы данных", 3)
        table.add("Компьютерные сети", 2)

        self.assertEqual(table.get("Базы данных"), 5)
        self.assertEqual(table.get("Компьютерные сети"), 2)
        self.assertEqual(len(table), 2)
        self.assertIn("Базы данных", table)
        self.assertEqual(sorted(table.items()), [("Базы данных", 5), ("Компьютерные сети", 2)])

    def test_many_keys_cause_resize_and_keep_values(self) -> None:
        table = TopicHashTable(initial_capacity=4)
        keys = [f"Тема {index}" for index in range(200)]
        for index, key in enumerate(keys):
            table.add(key, index + 1)
            table.add(key, 10)
        self.assertEqual(len(table), 200)
        # После перехеширования мощность выросла: 200 / 0.75 > 256.
        self.assertGreaterEqual(len(table._buckets), 512)
        for index, key in enumerate(keys):
            self.assertEqual(table.get(key), index + 11)
        self.assertEqual(len(table.items()), 200)

    def test_non_string_key_is_not_contained(self) -> None:
        table = TopicHashTable()
        table.add("1")
        self.assertNotIn(1, table)

    def test_initial_capacity_rounded_to_power_of_two(self) -> None:
        self.assertEqual(len(TopicHashTable(initial_capacity=5)._buckets), 8)
        self.assertEqual(len(TopicHashTable(initial_capacity=1)._buckets), 1)


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)
        cls.result = generate_variants(cls.bank, GAConfig(seed=5))

    def test_generated_variants_cover_every_topic(self) -> None:
        report = check_topic_coverage(self.result.variants, self.bank, 2)
        self.assertIsInstance(report, CoverageReport)
        self.assertTrue(report.passed, report.problems)
        self.assertEqual(report.problems, ())
        self.assertEqual(report.expected_per_topic, 2)
        self.assertEqual(len(report.per_variant), 3)
        for counts in report.per_variant:
            self.assertEqual(set(counts), set(self.bank.topics))
            self.assertTrue(all(value == 2 for value in counts.values()))

    def test_missing_topic_is_reported(self) -> None:
        variant = list(self.result.variants[0])
        first_topic, second_topic = self.bank.topics[0], self.bank.topics[1]
        # Убираем один вопрос первой темы и добавляем вопрос второй темы.
        position = next(
            index
            for index, question_id in enumerate(variant)
            if self.bank.by_id[question_id].topic == first_topic
        )
        replacement = next(
            q.id for q in self.bank.by_topic[second_topic] if q.id not in variant
        )
        variant[position] = replacement

        report = check_topic_coverage([variant], self.bank, 2)
        self.assertFalse(report.passed)
        self.assertEqual(report.per_variant[0][first_topic], 1)
        self.assertEqual(report.per_variant[0][second_topic], 3)
        self.assertTrue(
            any(
                f"тема «{first_topic}»: 1 вопр. вместо 2" in problem
                for problem in report.problems
            ),
            report.problems,
        )

    def test_duplicate_inside_variant_is_reported(self) -> None:
        variant = list(self.result.variants[0])
        variant[1] = variant[0]
        report = check_topic_coverage([variant], self.bank, 2)
        self.assertFalse(report.passed)
        self.assertTrue(any("повторяется внутри варианта" in text for text in report.problems))

    def test_unknown_id_is_reported(self) -> None:
        variant = list(self.result.variants[0])
        variant[0] = 99999
        report = check_topic_coverage([variant], self.bank, 2)
        self.assertFalse(report.passed)
        self.assertTrue(any("нет в базе" in text for text in report.problems))

    def test_wrong_variant_length_is_reported(self) -> None:
        variant = list(self.result.variants[0])[:-1]
        report = check_topic_coverage([variant], self.bank, 2)
        self.assertFalse(report.passed)
        self.assertTrue(any("9 вопросов вместо 10" in text for text in report.problems))

    def test_invalid_expected_per_topic(self) -> None:
        with self.assertRaises(ValueError):
            check_topic_coverage(self.result.variants, self.bank, 0)

    def test_empty_variant_list_passes_vacuously(self) -> None:
        report = check_topic_coverage([], self.bank, 2)
        self.assertTrue(report.passed)
        self.assertEqual(report.per_variant, ())


if __name__ == "__main__":
    unittest.main()
