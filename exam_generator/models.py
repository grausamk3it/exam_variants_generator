"""Базовые модели предметной области."""

from __future__ import annotations

from dataclasses import dataclass

DIFFICULTY_LEVELS: tuple[int, ...] = (1, 2, 3, 4, 5)
DIFFICULTY_MIN = DIFFICULTY_LEVELS[0]
DIFFICULTY_MAX = DIFFICULTY_LEVELS[-1]


@dataclass(frozen=True)
class Question:
    """Один вопрос экзаменационной базы."""

    id: int
    topic: str
    difficulty: int
    text: str
