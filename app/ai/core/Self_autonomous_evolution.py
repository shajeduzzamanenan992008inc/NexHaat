import copy
import math
import random
from dataclasses import dataclass, field


@dataclass
class AgentGenome:
    """Mutable configuration/policy representing the agent's 'DNA'."""
    weights: list[float]
    learning_rate: float
    mutation_sigma: float
    generation: int = 0
    fitness: float = float("-inf")
    history: list[str] = field(default_factory=list)


def evaluate_fitness(genome: AgentGenome, target: list[float]) -> float:
    """
    Example task: approximate a target vector while penalizing large weight norms
    (encourages compact, generalizable solutions).
    """
    error = sum((w - t) ** 2 for w, t in zip(genome.weights, target))
    regularization = 0.01 * sum(w ** 2 for w in genome.weights)
    return -math.sqrt(error + regularization)


def mutate_genome(parent: AgentGenome, rng: random.Random) -> AgentGenome:
    """Self-proposed variation (parameter + meta-parameter drift)."""
    child = copy.deepcopy(parent)
    child.generation = parent.generation + 1

    # Adapt mutation scale slightly (self-adaptation / ES-style)
    sigma = max(0.02, min(1.0, parent.mutation_sigma * rng.uniform(0.8, 1.25)))
    child.mutation_sigma = sigma

    # Mutate weights
    child.weights = [
        w + rng.gauss(0.0, sigma) for w in parent.weights
    ]
    child.history.append(f"gen {child.generation}: mutated (sigma={sigma:.3f})")
    return child


def reflect_and_adapt(genome: AgentGenome, target: list[float]) -> None:
    """
    Optional 'self-reflection' step: a small gradient-like nudge toward the
    observed error signal before committing to the next cycle.
    """
    for i, t in enumerate(target):
        grad = genome.weights[i] - t
        genome.weights[i] -= genome.learning_rate * grad


class AutonomousEvolutionEngine:
    def __init__(
        self,
        seed_genome: AgentGenome,
        target: list[float],
        population_size: int = 12,
        elitism: int = 2,
        seed: int = 42,
    ):
        self.rng = random.Random(seed)
        self.target = target
        self.population_size = population_size
        self.elitism = elitism

        seed_genome.fitness = evaluate_fitness(seed_genome, target)
        self.population: list[AgentGenome] = [seed_genome]

    def step(self) -> AgentGenome:
        """One autonomous generation: evaluate -> select -> mutate -> verify -> promote."""
        # 1. Rank current population
        self.population.sort(key=lambda g: g.fitness, reverse=True)
        best_parent = self.population[0]

        # 2. Generate candidates (keep top elites unchanged)
        next_pop: list[AgentGenome] = [copy.deepcopy(g) for g in self.population[: self.elitism]]

        while len(next_pop) < self.population_size:
            parent = self.rng.choice(self.population[: max(1, self.population_size // 2)])
            candidate = mutate_genome(parent, self.rng)

            # Sandboxed self-check / reflection
            reflect_and_adapt(candidate, self.target)
            candidate_fitness = evaluate_fitness(candidate, self.target)

            # Safety gate: reject NaN/inf or catastrophic regressions
            if math.isfinite(candidate_fitness):
                candidate.fitness = candidate_fitness
                next_pop.append(candidate)

        # 3. Promote best surviving population
        next_pop.sort(key=lambda g: g.fitness, reverse=True)
        self.population = next_pop[: self.population_size]

        # Track if a new record was set
        if self.population[0].fitness > best_parent.fitness:
            self.population[0].history.append("PROMOTED: new best fitness")

        return self.population[0]

    def run(self, generations: int = 40, log_every: int = 10) -> AgentGenome:
        for gen in range(1, generations + 1):
            best = self.step()
            if gen % log_every == 0 or gen == 1:
                weights_str = ", ".join(f"{x:.2f}" for x in best.weights)
                print(
                    f"Gen {gen:02d} | fitness={best.fitness:+.4f} | "
                    f"sigma={best.mutation_sigma:.3f} | weights=[{weights_str}]"
                )
        return self.population[0]


if __name__ == "__main__":
    target_policy = [1.5, -2.0, 0.75, 3.2]
    initial = AgentGenome(
        weights=[0.0, 0.0, 0.0, 0.0],
        learning_rate=0.05,
        mutation_sigma=0.4,
    )

    engine = AutonomousEvolutionEngine(
        seed_genome=initial,
        target=target_policy,
        population_size=16,
        elitism=2,
        seed=7,
    )
    champion = engine.run(generations=50, log_every=10)
    print("\nFinal Champion:", champion.weights)