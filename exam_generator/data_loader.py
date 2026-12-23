"""Загрузка и проверка базы вопросов из CSV."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from .models import DIFFICULTY_MAX, DIFFICULTY_MIN, Question

REQUIRED_COLUMNS: tuple[str, ...] = ("ID", "тема", "сложность", "текст")


class DataValidationError(ValueError):
    """Ошибка чтения или проверки файла с вопросами."""


@dataclass(frozen=True)
class QuestionBank:
    """Проиндексированная база вопросов."""

    questions: tuple[Question, ...]
    by_id: Mapping[int, Question]
    topics: tuple[str, ...]
    by_topic: Mapping[str, tuple[Question, ...]]

    def __len__(self) -> int:
        return len(self.questions)

    @property
    def average_difficulty(self) -> float:
        if not self.questions:
            return 0.0
        return sum(q.difficulty for q in self.questions) / len(self.questions)


def load_question_bank(path: str | Path) -> QuestionBank:
    """Читает CSV (UTF-8) и возвращает проверенную базу вопросов.

    Ожидаемые столбцы: ``ID, тема, сложность, текст``.
    Сложность — целое число от 1 до 5. ID должны быть уникальными.
    """

    csv_path = Path(path)
    if not csv_path.exists():
        raise DataValidationError(f"Файл с вопросами не найден: {csv_path}")
    if not csv_path.is_file():
        raise DataValidationError(f"Указанный путь не является файлом: {csv_path}")

    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames is None:
                raise DataValidationError("Файл с вопросами пуст.")

            reader.fieldnames = [name.strip() for name in reader.fieldnames]
            missing = [name for name in REQUIRED_COLUMNS if name not in reader.fieldnames]
            if missing:
                raise DataValidationError(
                    "В CSV отсутствуют обязательные столбцы: "
                    + ", ".join(missing)
                    + f". Ожидаются столбцы: {', '.join(REQUIRED_COLUMNS)}."
                )

            questions: list[Question] = []
            seen_ids: set[int] = set()

            for line_no, raw_row in enumerate(reader, start=2):
                if None in raw_row:
                    raise DataValidationError(
                        f"Строка {line_no}: в строке больше значений, чем столбцов."
                    )
                if all((raw_row.get(column) or "").strip() == "" for column in REQUIRED_COLUMNS):
                    continue

                raw_id = (raw_row.get("ID") or "").strip()
                topic = (raw_row.get("тема") or "").strip()
                raw_difficulty = (raw_row.get("сложность") or "").strip()
                text = (raw_row.get("текст") or "").strip()

                try:
                    question_id = int(raw_id)
                except ValueError as exc:
                    raise DataValidationError(
                        f"Строка {line_no}: ID «{raw_id}» не является целым числом."
                    ) from exc

                if question_id <= 0:
                    raise DataValidationError(
                        f"Строка {line_no}: ID должен быть положительным числом."
                    )
                if question_id in seen_ids:
                    raise DataValidationError(f"Строка {line_no}: ID {question_id} повторяется.")
                if not topic:
                    raise DataValidationError(f"Строка {line_no}: не указана тема.")
                try:
                    difficulty = int(raw_difficulty)
                except ValueError as exc:
                    raise DataValidationError(
                        f"Строка {line_no}: сложность «{raw_difficulty}» не является целым числом."
                    ) from exc
                if not DIFFICULTY_MIN <= difficulty <= DIFFICULTY_MAX:
                    raise DataValidationError(
                        f"Строка {line_no}: сложность должна быть от {DIFFICULTY_MIN} "
                        f"до {DIFFICULTY_MAX}."
                    )
                if not text:
                    raise DataValidationError(f"Строка {line_no}: не указан текст вопроса.")

                seen_ids.add(question_id)
                questions.append(
                    Question(id=question_id, topic=topic, difficulty=difficulty, text=text)
                )
    except UnicodeDecodeError as exc:
        raise DataValidationError("Файл с вопросами должен быть сохранён в кодировке UTF-8.") from exc
    except OSError as exc:
        raise DataValidationError(f"Не удалось открыть файл с вопросами: {exc}") from exc

    if not questions:
        raise DataValidationError("В файле нет ни одного вопроса.")

    by_topic_mutable: dict[str, list[Question]] = {}
    for question in questions:
        by_topic_mutable.setdefault(question.topic, []).append(question)

    return QuestionBank(
        questions=tuple(questions),
        by_id=MappingProxyType({q.id: q for q in questions}),
        topics=tuple(by_topic_mutable.keys()),
        by_topic=MappingProxyType({topic: tuple(items) for topic, items in by_topic_mutable.items()}),
    )
