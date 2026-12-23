"""Аналитика: матрица пересечений, уникальность и распределение сложности."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Sequence

from .data_loader import QuestionBank
from .models import DIFFICULTY_LEVELS


@dataclass(frozen=True)
class UniquenessRow:
    """Показатели уникальности одного варианта."""

    number: int
    total: int
    unique_count: int
    uniqueness_percent: float
    max_overlap: int
    mean_jaccard_percent: float


@dataclass(frozen=True)
class UniquenessReport:
    """Сводный анализ уникальности всего набора вариантов."""

    rows: tuple[UniquenessRow, ...]
    total_slots: int
    distinct_used: int
    overall_uniqueness_percent: float
    average_variant_uniqueness_percent: float
    total_overlap: int


@dataclass(frozen=True)
class VariantDifficulty:
    """Описание распределения сложности одного варианта."""

    number: int
    average: float
    deviation: float
    minimum: int
    maximum: int
    counts: tuple[int, ...]


def overlap_matrix(variants: Sequence[Sequence[int]]) -> list[list[int]]:
    """Матрица пересечений: элемент [i][j] — число общих вопросов вариантов i и j.

    На главной диагонали находится количество вопросов варианта (|V_i ∩ V_i|).
    """

    sets = [set(variant) for variant in variants]
    size = len(sets)
    return [
        [len(sets[i] & sets[j]) for j in range(size)]
        for i in range(size)
    ]


def uniqueness_report(variants: Sequence[Sequence[int]]) -> UniquenessReport:
    """Рассчитывает уникальность каждого варианта и набора в целом.

    * Уникальность варианта — доля его вопросов, которые не встречаются в других вариантах.
    * Уникальность набора — доля неповторяющихся позиций: ``число разных ID / всего мест``.
    * Средний Jaccard — среднее по парам значение ``|A ∩ B| / |A ∪ B|`` в процентах.
    """

    if not variants:
        return UniquenessReport((), 0, 0, 0.0, 0.0, 0)

    sets = [set(variant) for variant in variants]
    size = len(sets)
    frequency: Counter[int] = Counter()
    for variant_set in sets:
        frequency.update(variant_set)

    matrix = overlap_matrix(variants)
    total_overlap = sum(matrix[i][j] for i in range(size) for j in range(i + 1, size))

    rows: list[UniquenessRow] = []
    for i, variant_set in enumerate(sets):
        count = len(variant_set)
        unique_count = sum(1 for qid in variant_set if frequency[qid] == 1)
        uniqueness_percent = 100.0 * unique_count / count if count else 0.0
        max_overlap = max((matrix[i][j] for j in range(size) if j != i), default=0)

        jaccards: list[float] = []
        for j in range(size):
            if i == j:
                continue
            union = len(sets[i] | sets[j])
            if union:
                jaccards.append(100.0 * matrix[i][j] / union)
        mean_jaccard = sum(jaccards) / len(jaccards) if jaccards else 0.0

        rows.append(
            UniquenessRow(
                number=i + 1,
                total=len(variants[i]),
                unique_count=unique_count,
                uniqueness_percent=uniqueness_percent,
                max_overlap=max_overlap,
                mean_jaccard_percent=mean_jaccard,
            )
        )

    total_slots = sum(len(variant) for variant in variants)
    distinct_used = len(frequency)
    return UniquenessReport(
        rows=tuple(rows),
        total_slots=total_slots,
        distinct_used=distinct_used,
        overall_uniqueness_percent=100.0 * distinct_used / total_slots if total_slots else 0.0,
        average_variant_uniqueness_percent=(
            sum(row.uniqueness_percent for row in rows) / len(rows) if rows else 0.0
        ),
        total_overlap=total_overlap,
    )


def difficulty_statistics(
    variants: Sequence[Sequence[int]],
    bank: QuestionBank,
    target_difficulty: float,
) -> list[VariantDifficulty]:
    """Считает среднюю сложность, отклонение и гистограмму по каждому варианту."""

    result: list[VariantDifficulty] = []
    for number, variant in enumerate(variants, start=1):
        if not variant:
            result.append(
                VariantDifficulty(number, 0.0, -target_difficulty, 0, 0, (0,) * len(DIFFICULTY_LEVELS))
            )
            continue
        difficulties = [bank.by_id[question_id].difficulty for question_id in variant]
        average = sum(difficulties) / len(difficulties)
        counts = tuple(difficulties.count(level) for level in DIFFICULTY_LEVELS)
        result.append(
            VariantDifficulty(
                number=number,
                average=average,
                deviation=average - target_difficulty,
                minimum=min(difficulties),
                maximum=max(difficulties),
                counts=counts,
            )
        )
    return result
