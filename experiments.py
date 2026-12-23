"""Эксперименты для пояснительной записки. Запуск из корня проекта: python experiments.py"""

import random
import statistics
import time
from pathlib import Path

from exam_generator.data_loader import load_question_bank
from exam_generator.genetic import GAConfig, GeneticOptimizer, generate_variants

SEEDS = range(10)
bank = load_question_bank(Path(__file__).resolve().parent / "data" / "questions.csv")


def series(label, **params):
    runs = [generate_variants(bank, GAConfig(seed=s, **params)) for s in SEEDS]
    print(
        f"{label:28} успех {sum(r.best_fitness < 1e-9 for r in runs):2}/10 "
        f"fitness {statistics.mean(r.best_fitness for r in runs):.3f} "
        f"поколений {statistics.mean(r.generations_run for r in runs):6.1f} "
        f"время {statistics.mean(r.elapsed_seconds for r in runs):.3f} с "
        f"пересечений {statistics.mean(r.breakdown.total_overlap for r in runs):.1f}"
    )


def baselines(count):
    one, search, ga = [], [], []
    for seed in SEEDS:
        config = GAConfig(variant_count=count, seed=seed)
        sampler = GeneticOptimizer(bank, config)
        result = GeneticOptimizer(bank, config).run()
        budget = 100 + 98 * (result.generations_run - 1)  # столько же особей, сколько у ГА
        values = [sampler._fitness(sampler._random_individual()) for _ in range(budget)]
        one.append(values[0])
        search.append(min(values))
        ga.append(result.best_fitness)
    for name, data in (("Случайный набор", one), ("Случайный поиск", search), ("ГА", ga)):
        print(f"{count} вар. {name:18} {statistics.mean(data):.3f} успех {sum(x < 1e-9 for x in data)}/10")


def speed():
    optimizer = GeneticOptimizer(bank, GAConfig(variant_count=5, seed=1))
    individuals = [optimizer._random_individual() for _ in range(20000)]

    def naive(genes):
        parts = [genes[i * 10:(i + 1) * 10] for i in range(5)]
        total = sum((sum(bank.by_id[q].difficulty for q in p) / 10 - 3) ** 2 for p in parts)
        for i in range(5):
            for j in range(i + 1, 5):
                for a in parts[i]:
                    for b in parts[j]:
                        total += a == b
        return total

    for name, function in (("Вложенные циклы", naive), ("Множества", optimizer._fitness)):
        times = []
        for _ in range(5):
            start = time.perf_counter()
            for genes in individuals:
                function(genes)
            times.append(time.perf_counter() - start)
        print(f"{name}: {min(times) * 1000:.1f} мс")


if __name__ == "__main__":
    for v in (3, 4, 5):
        series(f"вариантов {v}", variant_count=v)
    for m in (0.0, 0.01, 0.03, 0.1, 0.2):
        series(f"мутация {m}", variant_count=5, mutation_rate=m)
    for p in (20, 50, 100, 200):
        series(f"популяция {p}", variant_count=5, population_size=p)
    for c in (0.0, 0.5, 0.85, 1.0):
        series(f"кроссовер {c}", variant_count=5, crossover_rate=c)
    for lam in (0.0, 0.1, 1.0, 5.0):
        series(f"штраф {lam}", variant_count=5, overlap_penalty=lam)
    for t in (2.5, 3.0, 3.5, 4.0, 4.5):
        series(f"цель {t}", variant_count=5, target_difficulty=t)
    for v in (3, 5):
        baselines(v)
    speed()
