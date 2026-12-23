"""Проверка покрытия тем с помощью собственной хеш-таблицы."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .data_loader import QuestionBank


@dataclass(frozen=True)
class CoverageReport:
    """Результат проверки покрытия тем во всех вариантах."""

    expected_per_topic: int
    per_variant: tuple[dict[str, int], ...]
    passed: bool
    problems: tuple[str, ...]


class TopicHashTable:
    """Хеш-таблица «тема → количество вопросов».

    Реализована отдельно, чтобы модуль проверки не зависел от встроенного dict:
    корзины (bucket) хранят цепочки пар ``[ключ, значение]``. При заполнении
    более чем на 75 % таблица перехешируется с удвоением размера.
    """

    def __init__(self, initial_capacity: int = 8) -> None:
        capacity = 1
        while capacity < initial_capacity:
            capacity *= 2
        self._buckets: list[list[list]] = [[] for _ in range(capacity)]
        self._size = 0

    def _bucket_index(self, key: str) -> int:
        return hash(key) & (len(self._buckets) - 1)

    def _resize(self) -> None:
        old_buckets = self._buckets
        self._buckets = [[] for _ in range(len(old_buckets) * 2)]
        self._size = 0
        for bucket in old_buckets:
            for key, value in bucket:
                self.add(key, value)

    def add(self, key: str, value: int = 1) -> None:
        """Увеличивает значение ключа на ``value`` (по умолчанию на 1)."""

        bucket = self._buckets[self._bucket_index(key)]
        for entry in bucket:
            if entry[0] == key:
                entry[1] += value
                return
        bucket.append([key, value])
        self._size += 1
        if self._size > 0.75 * len(self._buckets):
            self._resize()

    def get(self, key: str, default: int = 0) -> int:
        for entry in self._buckets[self._bucket_index(key)]:
            if entry[0] == key:
                return entry[1]
        return default

    def __contains__(self, key: object) -> bool:
        if not isinstance(key, str):
            return False
        return any(entry[0] == key for entry in self._buckets[self._bucket_index(key)])

    def __len__(self) -> int:
        return self._size

    def items(self) -> list[tuple[str, int]]:
        return [(key, value) for bucket in self._buckets for key, value in bucket]


def check_topic_coverage(
    variants: Sequence[Sequence[int]],
    bank: QuestionBank,
    expected_per_topic: int,
) -> CoverageReport:
    """Проверяет, что в каждом варианте ровно ``expected_per_topic`` вопросов каждой темы."""

    if expected_per_topic < 1:
        raise ValueError("Ожидаемое число вопросов на тему должно быть положительным.")

    topics = bank.topics
    expected_total = len(topics) * expected_per_topic
    problems: list[str] = []
    per_variant: list[dict[str, int]] = []

    for variant_index, variant in enumerate(variants, start=1):
        table = TopicHashTable()
        if len(variant) != expected_total:
            problems.append(
                f"Вариант {variant_index}: {len(variant)} вопросов вместо {expected_total}."
            )

        seen_ids: set[int] = set()
        for question_id in variant:
            question = bank.by_id.get(question_id)
            if question is None:
                problems.append(
                    f"Вариант {variant_index}: вопроса с ID {question_id} нет в базе."
                )
                continue
            if question_id in seen_ids:
                problems.append(
                    f"Вариант {variant_index}: вопрос с ID {question_id} повторяется внутри варианта."
                )
            seen_ids.add(question_id)
            table.add(question.topic)

        counts = {topic: table.get(topic) for topic in topics}
        for topic in topics:
            if counts[topic] != expected_per_topic:
                problems.append(
                    f"Вариант {variant_index}, тема «{topic}»: "
                    f"{counts[topic]} вопр. вместо {expected_per_topic}."
                )
        per_variant.append(counts)

    return CoverageReport(
        expected_per_topic=expected_per_topic,
        per_variant=tuple(per_variant),
        passed=not problems,
        problems=tuple(problems),
    )
