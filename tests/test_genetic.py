"""Тесты генетического алгоритма и вычисления fitness."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from exam_generator.data_loader import load_question_bank  # noqa: E402
from exam_generator.genetic import (  # noqa: E402
    GAConfig,
    GeneticOptimizer,
    count_total_overlap,
    evaluate_fitness,
    generate_variants,
)
from exam_generator.topic_coverage import check_topic_coverage  # noqa: E402

DATA_FILE = PROJECT_ROOT / "data" / "questions.csv"


def _split(individual: Sequence[int], per_variant: int = 10) -> list[list[int]]:
    return [list(individual[i : i + per_variant]) for i in range(0, len(individual), per_variant)]


class FitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)

    def _manual_fitness(
        self, variants: Sequence[Sequence[int]], target: float, penalty: float
    ) -> tuple[float, float, int, tuple[float, ...]]:
        means: list[float] = []
        difficulty_term = 0.0
        for variant in variants:
            mean = sum(self.bank.by_id[qid].difficulty for qid in variant) / len(variant)
            means.append(mean)
            difficulty_term += (mean - target) ** 2
        overlap = 0
        for i in range(len(variants)):
            for j in range(i + 1, len(variants)):
                overlap += len(set(variants[i]) & set(variants[j]))
        return difficulty_term, penalty * overlap, overlap, tuple(means)

    def test_overlap_example_matches_formula(self) -> None:
        variants = [[1, 2, 3], [2, 3, 4]]
        for target, penalty in ((3.0, 1.0), (2.5, 2.5), (3.0, 0.0)):
            with self.subTest(target=target, penalty=penalty):
                breakdown = evaluate_fitness(variants, self.bank, target, penalty)
                diff_term, overlap_term, overlap, means = self._manual_fitness(
                    variants, target, penalty
                )
                self.assertEqual(overlap, 2)
                self.assertEqual(breakdown.total_overlap, 2)
                self.assertEqual(breakdown.total_overlap, count_total_overlap(variants))
                self.assertEqual(breakdown.variant_means, means)
                self.assertAlmostEqual(breakdown.difficulty_term, diff_term, places=12)
                self.assertAlmostEqual(breakdown.overlap_penalty_term, overlap_term, places=12)
                self.assertAlmostEqual(breakdown.total, diff_term + overlap_term, places=12)

    def test_penalty_linear_in_overlap(self) -> None:
        variants = [[1, 2, 3, 4], [3, 4, 5, 6]]
        first = evaluate_fitness(variants, self.bank, 3.0, 1.0)
        second = evaluate_fitness(variants, self.bank, 3.0, 3.0)
        self.assertEqual(first.total_overlap, 2)
        self.assertAlmostEqual(first.overlap_penalty_term, 2.0)
        self.assertAlmostEqual(second.overlap_penalty_term, 6.0)
        self.assertAlmostEqual(second.total - first.total, 4.0)

    def test_zero_fitness_for_balanced_disjoint_variants(self) -> None:
        # Для каждой темы: (1,5), (2,4) и (3,3) дают среднюю 3.0 на тему.
        # Все 30 вопросов различны, поэтому пересечений нет.
        pairs = ((1, 5), (2, 4), (3, 3))
        variants: list[list[int]] = [[], [], []]
        for topic in self.bank.topics:
            by_level: dict[int, list[int]] = {}
            for question in self.bank.by_topic[topic]:
                by_level.setdefault(question.difficulty, []).append(question.id)
            for variant_index, (first_level, second_level) in enumerate(pairs):
                variants[variant_index].append(by_level[first_level].pop(0))
                variants[variant_index].append(by_level[second_level].pop(0))

        breakdown = evaluate_fitness(variants, self.bank, 3.0, 1.0)
        self.assertEqual(breakdown.variant_means, (3.0, 3.0, 3.0))
        self.assertEqual(breakdown.difficulty_term, 0.0)
        self.assertEqual(breakdown.total_overlap, 0)
        self.assertEqual(breakdown.overlap_penalty_term, 0.0)
        self.assertEqual(breakdown.total, 0.0)
        self.assertTrue(check_topic_coverage(variants, self.bank, 2).passed)

    def test_generated_solution_has_zero_fitness(self) -> None:
        result = generate_variants(self.bank, GAConfig(seed=5))
        breakdown = evaluate_fitness(result.variants, self.bank, 3.0, 1.0)
        self.assertAlmostEqual(breakdown.difficulty_term, 0.0, places=12)
        self.assertEqual(breakdown.total_overlap, 0)
        self.assertAlmostEqual(breakdown.total, 0.0, places=12)
        self.assertAlmostEqual(result.best_fitness, 0.0, places=12)
        self.assertEqual(breakdown, result.breakdown)
        for mean in breakdown.variant_means:
            self.assertAlmostEqual(mean, 3.0, places=12)

    def test_unknown_question_id_raises(self) -> None:
        with self.assertRaises(KeyError):
            evaluate_fitness([[1, 2, 99999]], self.bank, 3.0, 1.0)

    def test_empty_input_raises(self) -> None:
        with self.assertRaises(ValueError):
            evaluate_fitness([], self.bank, 3.0, 1.0)
        with self.assertRaises(ValueError):
            evaluate_fitness([[]], self.bank, 3.0, 1.0)

    def test_count_total_overlap(self) -> None:
        self.assertEqual(count_total_overlap([[1, 2, 3]]), 0)
        self.assertEqual(count_total_overlap([[1, 2, 3], [2, 3, 4]]), 2)
        self.assertEqual(count_total_overlap([[1, 2], [2, 3], [1, 3]]), 3)
        self.assertEqual(count_total_overlap([[1, 2], [3, 4], [5, 6]]), 0)


class ConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)

    def test_defaults(self) -> None:
        config = GAConfig()
        self.assertEqual(config.variant_count, 3)
        self.assertEqual(config.questions_per_variant, 10)
        self.assertEqual(config.target_difficulty, 3.0)
        self.assertEqual(config.population_size, 100)
        self.assertEqual(config.generations, 400)
        self.assertEqual(config.crossover_rate, 0.85)
        self.assertEqual(config.mutation_rate, 0.03)
        self.assertEqual(config.overlap_penalty, 1.0)
        self.assertEqual(config.tournament_size, 3)
        self.assertEqual(config.elite_count, 2)
        self.assertIsNone(config.seed)
        config.validate(self.bank)

    def test_validate_accepts_3_to_5_variants(self) -> None:
        for count in (3, 4, 5):
            GAConfig(variant_count=count).validate(self.bank)

    def test_validate_rejects_invalid_parameters(self) -> None:
        cases = [
            ({"variant_count": 2}, "от 3 до 5"),
            ({"variant_count": 6}, "от 3 до 5"),
            ({"questions_per_variant": 7}, "делиться"),
            ({"questions_per_variant": 0}, "положительным"),
            ({"target_difficulty": 0.9}, "от 1 до 5"),
            ({"target_difficulty": 5.1}, "от 1 до 5"),
            ({"target_difficulty": float("nan")}, "от 1 до 5"),
            ({"population_size": 1}, "не менее 2"),
            ({"generations": 0}, "не меньше 1"),
            ({"crossover_rate": -0.01}, "кроссовера"),
            ({"crossover_rate": 1.01}, "кроссовера"),
            ({"mutation_rate": -0.01}, "мутации"),
            ({"mutation_rate": 1.01}, "мутации"),
            ({"overlap_penalty": -0.1}, "отрицательным"),
            ({"tournament_size": 1}, "турнира"),
            ({"tournament_size": 101}, "превышать"),
            ({"elite_count": 100}, "элитных"),
            ({"seed": "123"}, "Seed"),
        ]
        for overrides, pattern in cases:
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(ValueError, pattern):
                    GAConfig(**overrides).validate(self.bank)

    def test_generate_variants_validates_config(self) -> None:
        with self.assertRaises(ValueError):
            generate_variants(self.bank, GAConfig(variant_count=6))


class OperatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)

    def _assert_valid_individual(self, individual: Sequence[int], variant_count: int) -> None:
        self.assertEqual(len(individual), variant_count * 10)
        report = check_topic_coverage(_split(individual), self.bank, 2)
        self.assertTrue(report.passed, report.problems)
        for variant in _split(individual):
            self.assertEqual(len(set(variant)), 10, "в варианте не должно быть повторов")

    def test_random_individual_structure(self) -> None:
        optimizer = GeneticOptimizer(self.bank, GAConfig(variant_count=4, seed=3))
        for _ in range(10):
            individual = optimizer._random_individual()
            self._assert_valid_individual(individual, 4)
            self.assertTrue(all(isinstance(gene, int) for gene in individual))

    def test_crossover_produces_two_valid_offspring(self) -> None:
        optimizer = GeneticOptimizer(self.bank, GAConfig(variant_count=5, seed=8))
        for _ in range(15):
            first = optimizer._random_individual()
            second = optimizer._random_individual()
            child_a, child_b = optimizer._crossover(first, second)
            self._assert_valid_individual(child_a, 5)
            self._assert_valid_individual(child_b, 5)
            # Каждый ген потомка унаследован от одного из родителей,
            # если только он не был заменён при восстановлении уникальности.
            for index in range(len(first)):
                allowed = {first[index], second[index]}
                pool = {q.id for q in self.bank.by_topic[self.bank.by_id[first[index]].topic]}
                for child in (child_a, child_b):
                    gene = child[index]
                    same_topic = self.bank.by_id[gene].topic == self.bank.by_id[first[index]].topic
                    if gene not in allowed:
                        self.assertTrue(same_topic)
                        self.assertIn(gene, pool)

    def test_crossover_keeps_positions_grouped_by_variant_and_topic(self) -> None:
        optimizer = GeneticOptimizer(self.bank, GAConfig(variant_count=3, seed=4))
        first = optimizer._random_individual()
        second = optimizer._random_individual()
        child_a, child_b = optimizer._crossover(first, second)
        topics = [self.bank.by_id[gene].topic for gene in first]
        for child in (child_a, child_b):
            self.assertEqual([self.bank.by_id[gene].topic for gene in child], topics)

    def test_mutation_rate_zero_is_noop(self) -> None:
        optimizer = GeneticOptimizer(self.bank, GAConfig(variant_count=4, mutation_rate=0.0, seed=6))
        individual = optimizer._random_individual()
        self.assertEqual(optimizer._mutate(individual), individual)

    def test_mutation_rate_one_replaces_every_gene_same_topic(self) -> None:
        optimizer = GeneticOptimizer(self.bank, GAConfig(variant_count=4, mutation_rate=1.0, seed=6))
        individual = optimizer._random_individual()
        mutated = optimizer._mutate(individual)
        self._assert_valid_individual(mutated, 4)
        for old, new in zip(individual, mutated):
            self.assertNotEqual(old, new)
            self.assertEqual(self.bank.by_id[old].topic, self.bank.by_id[new].topic)

    def test_fast_fitness_matches_evaluate_fitness(self) -> None:
        optimizer = GeneticOptimizer(
            self.bank,
            GAConfig(variant_count=5, target_difficulty=2.8, overlap_penalty=1.7, seed=9),
        )
        for _ in range(10):
            individual = optimizer._random_individual()
            variants = _split(individual)
            breakdown = evaluate_fitness(variants, self.bank, 2.8, 1.7)
            self.assertAlmostEqual(optimizer._fitness(individual), breakdown.total, places=12)


class AlgorithmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)

    def test_default_goal_reached_for_3_4_5_variants(self) -> None:
        for count in (3, 4, 5):
            with self.subTest(variant_count=count):
                result = generate_variants(self.bank, GAConfig(variant_count=count, seed=7))
                self.assertEqual(len(result.variants), count)
                self.assertAlmostEqual(result.best_fitness, 0.0, places=12)
                self.assertEqual(result.breakdown.total_overlap, 0)
                self.assertAlmostEqual(result.breakdown.difficulty_term, 0.0, places=12)
                for variant in result.variants:
                    self.assertEqual(len(variant), 10)
                    self.assertEqual(len(set(variant)), 10)
                    mean = sum(self.bank.by_id[qid].difficulty for qid in variant) / 10
                    self.assertAlmostEqual(mean, 3.0, places=12)
                report = check_topic_coverage(result.variants, self.bank, 2)
                self.assertTrue(report.passed, report.problems)
                self.assertGreaterEqual(result.generations_run, 1)
                self.assertLessEqual(result.generations_run, 400)
                self.assertEqual(len(result.history), result.generations_run)
                self.assertAlmostEqual(result.history[-1], result.best_fitness, places=12)
                for earlier, later in zip(result.history, result.history[1:]):
                    self.assertLessEqual(later, earlier, "лучший fitness не должен расти")
                self.assertGreaterEqual(result.elapsed_seconds, 0.0)

    def test_many_seeds_converge_to_zero(self) -> None:
        for seed in range(1, 6):
            with self.subTest(seed=seed):
                result = generate_variants(self.bank, GAConfig(seed=seed))
                self.assertAlmostEqual(result.best_fitness, 0.0, places=12)

    def test_same_seed_gives_same_solution(self) -> None:
        config = GAConfig(variant_count=4, seed=11)
        first = generate_variants(self.bank, config)
        second = generate_variants(self.bank, config)
        self.assertEqual(first.variants, second.variants)
        self.assertEqual(first.generations_run, second.generations_run)
        self.assertAlmostEqual(first.best_fitness, second.best_fitness)

    def test_different_seeds_give_different_solutions(self) -> None:
        first = generate_variants(self.bank, GAConfig(variant_count=4, seed=1))
        second = generate_variants(self.bank, GAConfig(variant_count=4, seed=2))
        self.assertNotEqual(first.variants, second.variants)

    def test_generation_limit_and_unattainable_target(self) -> None:
        config = GAConfig(
            variant_count=5, target_difficulty=4.5, generations=60, seed=42
        )
        result = generate_variants(self.bank, config)
        self.assertEqual(result.generations_run, 60)
        self.assertEqual(len(result.history), 60)
        self.assertGreater(result.best_fitness, 0.0)
        breakdown = evaluate_fitness(result.variants, self.bank, 4.5, 1.0)
        self.assertEqual(breakdown, result.breakdown)
        self.assertAlmostEqual(breakdown.total, result.best_fitness, places=12)
        self.assertAlmostEqual(
            breakdown.total,
            breakdown.difficulty_term + breakdown.overlap_penalty_term,
            places=12,
        )
        self.assertTrue(check_topic_coverage(result.variants, self.bank, 2).passed)

    def test_penalty_controls_overlap_minimisation(self) -> None:
        # При нулевом штрафе алгоритм всё равно стремится к нулевой сложности,
        # а при большом штрафе пересечения гарантированно отсутствуют.
        result = generate_variants(
            self.bank, GAConfig(variant_count=3, overlap_penalty=50.0, seed=13)
        )
        self.assertEqual(result.breakdown.total_overlap, 0)
        self.assertAlmostEqual(result.best_fitness, 0.0, places=12)

    def test_result_config_is_stored(self) -> None:
        config = GAConfig(variant_count=3, generations=5, seed=1)
        result = generate_variants(self.bank, config)
        self.assertEqual(result.config, config)
        self.assertEqual(result.generations_run, 5)
        self.assertEqual(len(result.variants), 3)


if __name__ == "__main__":
    unittest.main()
