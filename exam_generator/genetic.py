"""Генетический алгоритм формирования сбалансированных вариантов.

Хромосома — кортеж целых ID вопросов длины ``variant_count * questions_per_variant``.
Гены сгруппированы по вариантам и темам, поэтому любая допустимая хромосома
автоматически содержит заданное число вопросов каждой темы в каждом варианте.

Fitness = Σ_v (средняя сложность варианта v − целевая сложность)²
          + λ × Σ_{i<j} |вопросы варианта i ∩ вопросы варианта j|.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Sequence

from .data_loader import QuestionBank
from .models import DIFFICULTY_MAX, DIFFICULTY_MIN

_ZERO_TOLERANCE = 1e-12


@dataclass(frozen=True)
class GAConfig:
    """Параметры генетического алгоритма."""

    variant_count: int = 3
    questions_per_variant: int = 10
    target_difficulty: float = 3.0
    population_size: int = 100
    generations: int = 400
    crossover_rate: float = 0.85
    mutation_rate: float = 0.03
    overlap_penalty: float = 1.0
    tournament_size: int = 3
    elite_count: int = 2
    seed: int | None = None

    def validate(self, bank: QuestionBank) -> None:
        """Проверяет параметры с учётом структуры базы вопросов."""

        if not 3 <= self.variant_count <= 5:
            raise ValueError("Число вариантов должно быть от 3 до 5.")
        if self.questions_per_variant < 1:
            raise ValueError("Количество вопросов в варианте должно быть положительным.")
        topic_count = len(bank.topics)
        if self.questions_per_variant % topic_count != 0:
            raise ValueError(
                "Количество вопросов в варианте должно делиться на число тем "
                f"({self.questions_per_variant} не делится на {topic_count})."
            )
        slots = self.questions_per_variant // topic_count
        for topic in bank.topics:
            available = len(bank.by_topic[topic])
            if available < slots:
                raise ValueError(
                    f"В теме «{topic}» недостаточно вопросов: нужно не менее {slots}, "
                    f"в базе {available}."
                )
        if not DIFFICULTY_MIN <= self.target_difficulty <= DIFFICULTY_MAX:
            raise ValueError(
                f"Целевая сложность должна быть от {DIFFICULTY_MIN} до {DIFFICULTY_MAX}."
            )
        if self.population_size < 2:
            raise ValueError("Размер популяции должен быть не менее 2.")
        if self.generations < 1:
            raise ValueError("Число поколений должно быть не меньше 1.")
        if not 0.0 <= self.crossover_rate <= 1.0:
            raise ValueError("Вероятность кроссовера должна быть от 0 до 1.")
        if not 0.0 <= self.mutation_rate <= 1.0:
            raise ValueError("Вероятность мутации должна быть от 0 до 1.")
        if self.overlap_penalty < 0:
            raise ValueError("Штраф за пересечения не может быть отрицательным.")
        if self.tournament_size < 2:
            raise ValueError("Размер турнира должен быть не менее 2.")
        if self.tournament_size > self.population_size:
            raise ValueError("Размер турнира не может превышать размер популяции.")
        if not 0 <= self.elite_count < self.population_size:
            raise ValueError("Число элитных особей должно быть от 0 до размера популяции − 1.")
        if self.seed is not None and not isinstance(self.seed, int):
            raise ValueError("Seed должен быть целым числом или пустым значением.")


@dataclass(frozen=True)
class FitnessBreakdown:
    """Разложение fitness на слагаемые (удобно для интерфейса и отчётов)."""

    difficulty_term: float
    overlap_penalty_term: float
    total: float
    total_overlap: int
    variant_means: tuple[float, ...]


@dataclass(frozen=True)
class GAResult:
    """Результат работы генетического алгоритма."""

    variants: tuple[tuple[int, ...], ...]
    best_fitness: float
    breakdown: FitnessBreakdown
    history: tuple[float, ...]
    generations_run: int
    elapsed_seconds: float
    config: GAConfig


def count_total_overlap(variants: Sequence[Sequence[int]]) -> int:
    """Суммарное число общих вопросов по всем неупорядоченным парам вариантов."""

    sets = [set(variant) for variant in variants]
    total = 0
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            total += len(sets[i] & sets[j])
    return total


def evaluate_fitness(
    variants: Sequence[Sequence[int]],
    bank: QuestionBank,
    target_difficulty: float,
    overlap_penalty: float,
) -> FitnessBreakdown:
    """Вычисляет fitness для готового набора вариантов.

    Используется генетическим алгоритмом и интерфейсом после ручной корректировки.
    """

    if not variants:
        raise ValueError("Список вариантов пуст.")
    if any(len(variant) == 0 for variant in variants):
        raise ValueError("Вариант не может быть пустым.")

    means: list[float] = []
    difficulty_term = 0.0
    for variant in variants:
        total = 0.0
        for question_id in variant:
            if question_id not in bank.by_id:
                raise KeyError(f"Вопроса с ID {question_id} нет в базе.")
            total += bank.by_id[question_id].difficulty
        mean = total / len(variant)
        means.append(mean)
        difficulty_term += (mean - target_difficulty) ** 2

    total_overlap = count_total_overlap(variants)
    overlap_term = overlap_penalty * total_overlap
    return FitnessBreakdown(
        difficulty_term=difficulty_term,
        overlap_penalty_term=overlap_term,
        total=difficulty_term + overlap_term,
        total_overlap=total_overlap,
        variant_means=tuple(means),
    )


class GeneticOptimizer:
    """Генетический алгоритм с целочисленным кодированием ID вопросов."""

    def __init__(self, bank: QuestionBank, config: GAConfig) -> None:
        config.validate(bank)
        self.bank = bank
        self.config = config
        self._rng = random.Random(config.seed)

        self._topic_count = len(bank.topics)
        self._slots = config.questions_per_variant // self._topic_count
        self._variant_count = config.variant_count
        self._genes_per_variant = config.questions_per_variant
        self._gene_count = self._variant_count * self._genes_per_variant

        self._pools: tuple[tuple[int, ...], ...] = tuple(
            tuple(question.id for question in bank.by_topic[topic]) for topic in bank.topics
        )
        self._difficulty: dict[int, int] = {q.id: q.difficulty for q in bank.questions}

        # _groups[v][t] — позиции генов варианта v, относящиеся к теме t.
        self._groups: tuple[tuple[tuple[int, ...], ...], ...] = tuple(
            tuple(
                tuple(
                    range(
                        variant * self._genes_per_variant + topic_index * self._slots,
                        variant * self._genes_per_variant + (topic_index + 1) * self._slots,
                    )
                )
                for topic_index in range(self._topic_count)
            )
            for variant in range(self._variant_count)
        )

    # ------------------------------------------------------------------ #
    #                       Генетические операторы                       #
    # ------------------------------------------------------------------ #

    def _random_individual(self) -> tuple[int, ...]:
        genes = [0] * self._gene_count
        for variant_groups in self._groups:
            for topic_index, positions in enumerate(variant_groups):
                chosen = self._rng.sample(self._pools[topic_index], self._slots)
                for position, question_id in zip(positions, chosen):
                    genes[position] = question_id
        return tuple(genes)

    def _repair(self, genes: list[int]) -> tuple[int, ...]:
        """Убирает повторы внутри одной группы «вариант + тема» после кроссовера."""

        for variant_groups in self._groups:
            for topic_index, positions in enumerate(variant_groups):
                used: set[int] = set()
                for position in positions:
                    question_id = genes[position]
                    if question_id not in used:
                        used.add(question_id)
                        continue
                    available = [qid for qid in self._pools[topic_index] if qid not in used]
                    if not available:  # возможно только при нехватке вопросов в теме
                        raise RuntimeError("Недостаточно вопросов в теме для восстановления особи.")
                    replacement = self._rng.choice(available)
                    genes[position] = replacement
                    used.add(replacement)
        return tuple(genes)

    def _crossover(
        self, first: tuple[int, ...], second: tuple[int, ...]
    ) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """Многоточечный кроссовер: гены делятся на сегменты 3+ точками разреза."""

        length = len(first)
        max_points = max(2, min(6, length // 5))
        points_count = self._rng.randint(2, max_points)
        points = sorted(self._rng.sample(range(1, length), points_count))
        bounds = [0, *points, length]

        child_a: list[int] = []
        child_b: list[int] = []
        start_with_first = self._rng.random() < 0.5
        for segment_index, (left, right) in enumerate(zip(bounds, bounds[1:])):
            take_first = (segment_index % 2 == 0) == start_with_first
            source_a, source_b = (first, second) if take_first else (second, first)
            child_a.extend(source_a[left:right])
            child_b.extend(source_b[left:right])

        return self._repair(child_a), self._repair(child_b)

    def _mutate(self, individual: tuple[int, ...]) -> tuple[int, ...]:
        """Мутация заменой: ген получает другой ID вопроса той же темы."""

        genes = list(individual)
        rate = self.config.mutation_rate
        for variant_groups in self._groups:
            for topic_index, positions in enumerate(variant_groups):
                used = {genes[position] for position in positions}
                for position in positions:
                    if self._rng.random() >= rate:
                        continue
                    old_id = genes[position]
                    candidates = [qid for qid in self._pools[topic_index] if qid not in used]
                    if not candidates:
                        continue
                    new_id = self._rng.choice(candidates)
                    used.remove(old_id)
                    used.add(new_id)
                    genes[position] = new_id
        return tuple(genes)

    def _fitness(self, individual: tuple[int, ...]) -> float:
        means_and_sets: list[tuple[float, set[int]]] = []
        difficulty_term = 0.0
        for variant in range(self._variant_count):
            start = variant * self._genes_per_variant
            segment = individual[start : start + self._genes_per_variant]
            mean = sum(self._difficulty[qid] for qid in segment) / self._genes_per_variant
            difficulty_term += (mean - self.config.target_difficulty) ** 2
            means_and_sets.append((mean, set(segment)))

        overlap = 0
        for i in range(self._variant_count):
            for j in range(i + 1, self._variant_count):
                overlap += len(means_and_sets[i][1] & means_and_sets[j][1])
        return difficulty_term + self.config.overlap_penalty * overlap

    def _tournament(self, population: list[tuple[int, ...]], fitness: list[float]) -> tuple[int, ...]:
        contenders = self._rng.sample(range(len(population)), self.config.tournament_size)
        winner = min(contenders, key=lambda index: fitness[index])
        return population[winner]

    # ------------------------------------------------------------------ #
    #                              Запуск                                #
    # ------------------------------------------------------------------ #

    def run(self) -> GAResult:
        """Выполняет эволюцию и возвращает лучшее найденное решение."""

        config = self.config
        started = time.perf_counter()
        cache: dict[tuple[int, ...], float] = {}

        def score(individual: tuple[int, ...]) -> float:
            if individual not in cache:
                cache[individual] = self._fitness(individual)
            return cache[individual]

        population = [self._random_individual() for _ in range(config.population_size)]
        fitness = [score(individual) for individual in population]
        history: list[float] = []
        best_individual = population[0]
        best_fitness = fitness[0]

        for generation in range(1, config.generations + 1):
            order = sorted(range(config.population_size), key=lambda i: fitness[i])
            best_individual = population[order[0]]
            best_fitness = fitness[order[0]]
            history.append(best_fitness)

            if best_fitness <= _ZERO_TOLERANCE or generation == config.generations:
                break

            next_population = [population[i] for i in order[: config.elite_count]]
            next_fitness = [fitness[i] for i in order[: config.elite_count]]

            while len(next_population) < config.population_size:
                parent_a = self._tournament(population, fitness)
                parent_b = self._tournament(population, fitness)
                if self._rng.random() < config.crossover_rate:
                    child_a, child_b = self._crossover(parent_a, parent_b)
                else:
                    child_a, child_b = parent_a, parent_b

                child_a = self._mutate(child_a)
                next_population.append(child_a)
                next_fitness.append(score(child_a))

                if len(next_population) < config.population_size:
                    child_b = self._mutate(child_b)
                    next_population.append(child_b)
                    next_fitness.append(score(child_b))

            population, fitness = next_population, next_fitness

        variants = tuple(
            tuple(best_individual[start : start + self._genes_per_variant])
            for start in range(0, self._gene_count, self._genes_per_variant)
        )
        breakdown = evaluate_fitness(
            variants, self.bank, config.target_difficulty, config.overlap_penalty
        )
        return GAResult(
            variants=variants,
            best_fitness=breakdown.total,
            breakdown=breakdown,
            history=tuple(history),
            generations_run=len(history),
            elapsed_seconds=time.perf_counter() - started,
            config=config,
        )


def generate_variants(bank: QuestionBank, config: GAConfig) -> GAResult:
    """Удобная функция-обёртка для запуска алгоритма."""

    return GeneticOptimizer(bank, config).run()
