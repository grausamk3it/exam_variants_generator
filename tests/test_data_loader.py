"""Тесты загрузки и валидации базы вопросов."""

from __future__ import annotations

import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from exam_generator.data_loader import (  # noqa: E402
    REQUIRED_COLUMNS,
    DataValidationError,
    load_question_bank,
)
from exam_generator.models import DIFFICULTY_LEVELS, Question  # noqa: E402

DATA_FILE = PROJECT_ROOT / "data" / "questions.csv"

HEADER = "ID,тема,сложность,текст\n"
VALID_ROWS = (
    "1,Тема A,1,Первый вопрос\n"
    "2,Тема A,5,Второй вопрос\n"
    "3,Тема B,3,Третий вопрос\n"
)


def _write_csv(directory: Path, content: str, *, encoding: str = "utf-8-sig", name: str = "q.csv") -> Path:
    path = directory / name
    path.write_text(content, encoding=encoding)
    return path


class RealBankTests(unittest.TestCase):
    """Проверки реальной базы ``data/questions.csv``."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)

    def test_bank_size_and_topic_structure(self) -> None:
        self.assertEqual(len(self.bank), 100)
        self.assertEqual(len(self.bank.topics), 5)
        self.assertEqual(len(set(self.bank.topics)), 5)
        for topic in self.bank.topics:
            self.assertEqual(len(self.bank.by_topic[topic]), 20, topic)

    def test_required_columns(self) -> None:
        self.assertEqual(REQUIRED_COLUMNS, ("ID", "тема", "сложность", "текст"))
        first_line = DATA_FILE.read_text(encoding="utf-8-sig").splitlines()[0]
        self.assertEqual(tuple(first_line.split(",")), REQUIRED_COLUMNS)

    def test_question_fields_valid(self) -> None:
        self.assertEqual(len(self.bank.by_id), 100)
        texts: set[str] = set()
        for question in self.bank.questions:
            self.assertIsInstance(question, Question)
            self.assertGreater(question.id, 0)
            self.assertIn(question.difficulty, DIFFICULTY_LEVELS)
            self.assertTrue(question.topic.strip())
            self.assertTrue(question.text.strip())
            self.assertNotIn(question.text, texts, "тексты вопросов не должны повторяться")
            texts.add(question.text)
        self.assertEqual([q.id for q in self.bank.questions], list(range(1, 101)))

    def test_difficulty_distribution_per_topic(self) -> None:
        # В каждой теме 20 вопросов со средней сложностью ровно 3.0.
        for topic in self.bank.topics:
            questions = self.bank.by_topic[topic]
            difficulties = [q.difficulty for q in questions]
            self.assertEqual(len(questions), 20)
            self.assertEqual(Counter(difficulties), Counter({1: 3, 2: 4, 3: 6, 4: 4, 5: 3}))
            self.assertAlmostEqual(sum(difficulties) / len(difficulties), 3.0)
        self.assertAlmostEqual(self.bank.average_difficulty, 3.0)

    def test_utf8_bom_is_accepted(self) -> None:
        raw = DATA_FILE.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(load_question_bank(DATA_FILE).topics[0], "Информация и системы счисления")


class ValidationTests(unittest.TestCase):
    """Проверки обработки ошибок при чтении CSV."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_valid_mini_file_with_bom_and_without(self) -> None:
        for encoding in ("utf-8-sig", "utf-8"):
            path = _write_csv(self.tmp, HEADER + VALID_ROWS, encoding=encoding, name=f"ok_{encoding}.csv")
            bank = load_question_bank(path)
            self.assertEqual(len(bank), 3)
            self.assertEqual(bank.topics, ("Тема A", "Тема B"))
            self.assertEqual(bank.by_id[2], Question(2, "Тема A", 5, "Второй вопрос"))
            self.assertAlmostEqual(bank.average_difficulty, 3.0)
            self.assertEqual(bank.by_topic["Тема A"], (bank.by_id[1], bank.by_id[2]))

    def test_extra_spaces_and_empty_lines_are_ignored(self) -> None:
        content = " ID , тема , сложность , текст \n" " 10 , Тема A , 2 , Вопрос \n\n , , , \n"
        bank = load_question_bank(_write_csv(self.tmp, content))
        self.assertEqual(bank.questions, (Question(10, "Тема A", 2, "Вопрос"),))

    def test_missing_file(self) -> None:
        with self.assertRaisesRegex(DataValidationError, "не найден"):
            load_question_bank(self.tmp / "nope.csv")

    def test_directory_instead_of_file(self) -> None:
        with self.assertRaisesRegex(DataValidationError, "не является файлом"):
            load_question_bank(self.tmp)

    def test_empty_file(self) -> None:
        with self.assertRaisesRegex(DataValidationError, "пуст"):
            load_question_bank(_write_csv(self.tmp, ""))

    def test_only_header(self) -> None:
        with self.assertRaisesRegex(DataValidationError, "ни одного вопроса"):
            load_question_bank(_write_csv(self.tmp, HEADER))

    def test_missing_required_column(self) -> None:
        path = _write_csv(self.tmp, "ID,тема,сложность\n1,Тема A,3\n")
        with self.assertRaisesRegex(DataValidationError, "отсутствуют обязательные столбцы: текст"):
            load_question_bank(path)

    def test_wrong_encoding(self) -> None:
        path = _write_csv(self.tmp, HEADER + VALID_ROWS, encoding="cp1251")
        with self.assertRaisesRegex(DataValidationError, "UTF-8"):
            load_question_bank(path)

    def test_duplicate_id(self) -> None:
        content = HEADER + "1,Тема A,1,Первый\n1,Тема B,2,Второй\n"
        with self.assertRaisesRegex(DataValidationError, "ID 1 повторяется"):
            load_question_bank(_write_csv(self.tmp, content))

    def test_invalid_id(self) -> None:
        for bad_id, pattern in (("abc", "не является целым"), ("0", "положительным"), ("-5", "положительным")):
            content = HEADER + f"{bad_id},Тема A,1,Вопрос\n"
            with self.subTest(bad_id=bad_id):
                with self.assertRaisesRegex(DataValidationError, pattern):
                    load_question_bank(_write_csv(self.tmp, content))

    def test_invalid_difficulty(self) -> None:
        for bad, pattern in (("3.5", "не является целым"), ("0", "от 1 до 5"), ("6", "от 1 до 5"), ("", "не является целым")):
            content = HEADER + f"1,Тема A,{bad},Вопрос\n"
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(DataValidationError, pattern):
                    load_question_bank(_write_csv(self.tmp, content))

    def test_empty_topic_or_text(self) -> None:
        with self.assertRaisesRegex(DataValidationError, "не указана тема"):
            load_question_bank(_write_csv(self.tmp, HEADER + "1, ,3,Вопрос\n"))
        with self.assertRaisesRegex(DataValidationError, "не указан текст"):
            load_question_bank(_write_csv(self.tmp, HEADER + "1,Тема A,3, \n"))

    def test_extra_values_in_row(self) -> None:
        with self.assertRaisesRegex(DataValidationError, "больше значений"):
            load_question_bank(_write_csv(self.tmp, HEADER + "1,Тема A,3,Вопрос,лишнее\n"))

    def test_error_mentions_line_number(self) -> None:
        content = HEADER + "1,Тема A,1,Первый\n2,Тема A,9,Второй\n"
        with self.assertRaisesRegex(DataValidationError, "Строка 3"):
            load_question_bank(_write_csv(self.tmp, content))


if __name__ == "__main__":
    unittest.main()
