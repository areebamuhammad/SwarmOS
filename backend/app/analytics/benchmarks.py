from collections.abc import Sequence
from dataclasses import dataclass, replace

from backend.app.analytics.experiment import (
    AgentSpec,
    AllocationStrategy,
    ExperimentRunner,
    ExperimentScenario,
    NetworkSpec,
    TaskSpec,
    TrialResult,
)
from backend.app.coordination.task import TaskPriority, TaskType
from backend.app.simulation.engine import SimulationConfig
from backend.app.simulation.world import TerrainType


DEFAULT_STRATEGIES: tuple[AllocationStrategy, ...] = (
    AllocationStrategy.CENTRALIZED,
    AllocationStrategy.DECENTRALIZED,
    AllocationStrategy.MESSAGE_DRIVEN,
)


def _validate_positive_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _validate_strategies(
    strategies: Sequence[AllocationStrategy],
) -> tuple[AllocationStrategy, ...]:
    if not isinstance(strategies, Sequence) or isinstance(
        strategies, (str, bytes)
    ):
        raise TypeError("strategies must be a sequence of AllocationStrategy.")
    if not strategies:
        raise ValueError("strategies must not be empty.")

    seen: set[AllocationStrategy] = set()
    validated: list[AllocationStrategy] = []
    for strategy in strategies:
        if not isinstance(strategy, AllocationStrategy):
            raise ValueError(f"Invalid allocation strategy: {strategy!r}.")
        if strategy in seen:
            raise ValueError(
                f"Duplicate allocation strategy: '{strategy.value}'."
            )
        seen.add(strategy)
        validated.append(strategy)
    return tuple(validated)


def compute_communication_reliability(
    messages_delivered: int | None,
    packet_loss_count: int | None,
) -> float | None:
    """Return delivered / (delivered + packet_loss_count), or None if undefined."""
    if messages_delivered is None or packet_loss_count is None:
        return None
    total = messages_delivered + packet_loss_count
    if total == 0:
        return None
    return messages_delivered / total


@dataclass(frozen=True, slots=True)
class MetricAggregate:
    """Mean and valid (non-None) sample count for an aggregated metric."""

    mean: float | None
    valid_count: int


def aggregate_metric(
    values: Sequence[float | int | None],
) -> MetricAggregate:
    """Compute the mean over non-None observations and record sample count."""
    valid = [v for v in values if v is not None]
    if not valid:
        return MetricAggregate(mean=None, valid_count=0)
    return MetricAggregate(
        mean=sum(valid) / len(valid),
        valid_count=len(valid),
    )


@dataclass(frozen=True, slots=True)
class StrategySummary:
    """Aggregated metrics and individual trials for one scenario and strategy.

    Note: ``terminal_trials`` counts trials where all tasks reached a terminal
    status (completed, failed, or cancelled); it does not imply every task was
    completed successfully. ``communication_reliability`` is computed per trial
    as ``delivered / (delivered + packet_loss_count)`` and then averaged across
    valid (non-None) trials.
    """

    scenario_name: str
    strategy: AllocationStrategy
    trial_count: int
    terminal_trials: int
    max_ticks_trials: int
    completion_rate: MetricAggregate
    priority_weighted_completion_rate: MetricAggregate
    mean_response_time_started: MetricAggregate
    mean_response_time_censored: MetricAggregate
    total_energy_spent: MetricAggregate
    energy_per_completed_task: MetricAggregate
    agent_fairness_jain: MetricAggregate
    messages_delivered: MetricAggregate
    packet_loss_count: MetricAggregate
    communication_reliability: MetricAggregate
    trials: tuple[TrialResult, ...]


@dataclass(frozen=True, slots=True)
class ScenarioBenchmarkResult:
    """Benchmark results across all evaluated strategies for one scenario."""

    scenario_name: str
    base_world_seed: int
    base_network_seed: int
    trial_count: int
    strategies: tuple[AllocationStrategy, ...]
    summaries: tuple[StrategySummary, ...]

    def get_summary(self, strategy: AllocationStrategy) -> StrategySummary:
        """Return the StrategySummary for the requested strategy."""
        for summary in self.summaries:
            if summary.strategy == strategy:
                return summary
        raise KeyError(f"Strategy '{strategy}' not present in scenario results.")


@dataclass(frozen=True, slots=True)
class BenchmarkSuiteResult:
    """Immutable result container for a multi-scenario benchmark run."""

    trial_count: int
    strategies: tuple[AllocationStrategy, ...]
    scenarios: tuple[ScenarioBenchmarkResult, ...]
    total_trials: int


def _summarize_trials(
    scenario_name: str,
    strategy: AllocationStrategy,
    trials: list[TrialResult],
) -> StrategySummary:
    reliabilities = [
        compute_communication_reliability(
            trial.metrics.messages_delivered,
            trial.metrics.packet_loss_count,
        )
        for trial in trials
    ]

    return StrategySummary(
        scenario_name=scenario_name,
        strategy=strategy,
        trial_count=len(trials),
        terminal_trials=sum(1 for t in trials if t.all_tasks_terminal),
        max_ticks_trials=sum(1 for t in trials if t.reached_max_ticks),
        completion_rate=aggregate_metric(
            [t.metrics.completion_rate for t in trials]
        ),
        priority_weighted_completion_rate=aggregate_metric(
            [t.metrics.priority_weighted_completion_rate for t in trials]
        ),
        mean_response_time_started=aggregate_metric(
            [t.metrics.mean_response_time_started for t in trials]
        ),
        mean_response_time_censored=aggregate_metric(
            [t.metrics.mean_response_time_censored for t in trials]
        ),
        total_energy_spent=aggregate_metric(
            [t.metrics.total_energy_spent for t in trials]
        ),
        energy_per_completed_task=aggregate_metric(
            [t.metrics.energy_per_completed_task for t in trials]
        ),
        agent_fairness_jain=aggregate_metric(
            [t.metrics.agent_fairness_jain for t in trials]
        ),
        messages_delivered=aggregate_metric(
            [t.metrics.messages_delivered for t in trials]
        ),
        packet_loss_count=aggregate_metric(
            [t.metrics.packet_loss_count for t in trials]
        ),
        communication_reliability=aggregate_metric(reliabilities),
        trials=tuple(trials),
    )


def _derive_trial_scenario(
    base: ExperimentScenario,
    trial_index: int,
) -> ExperimentScenario:
    """Return a copy of base with deterministic seeds offset by trial_index."""
    return replace(
        base,
        world_seed=base.world_seed + trial_index,
        network_seed=base.network_seed + trial_index,
    )


def _default_agents() -> tuple[AgentSpec, ...]:
    return (
        AgentSpec(agent_id="drone_1", role="drone", position=(0, 0)),
        AgentSpec(agent_id="robot_1", role="rescue_robot", position=(0, 1)),
        AgentSpec(agent_id="supply_1", role="supply_unit", position=(0, 2)),
    )


def _default_sim_config() -> SimulationConfig:
    return SimulationConfig(
        movement_battery_cost=1.0,
        working_battery_cost=0.5,
        search_work_ticks=2,
        rescue_work_ticks=3,
        supply_delivery_work_ticks=2,
    )


def _balanced_tasks() -> tuple[TaskSpec, ...]:
    return (
        TaskSpec(
            task_id="search_1",
            task_type=TaskType.SEARCH,
            location=(4, 0),
            priority=TaskPriority.HIGH,
            deadline_tick=25,
        ),
        TaskSpec(
            task_id="rescue_1",
            task_type=TaskType.RESCUE,
            location=(4, 3),
            priority=TaskPriority.CRITICAL,
            deadline_tick=30,
        ),
        TaskSpec(
            task_id="supply_1",
            task_type=TaskType.SUPPLY_DELIVERY,
            location=(3, 5),
            priority=TaskPriority.MEDIUM,
            deadline_tick=30,
        ),
    )


def _high_load_tasks(max_x: int = 7, max_y: int = 7) -> tuple[TaskSpec, ...]:
    return (
        TaskSpec("search_1", TaskType.SEARCH, (3, 0), TaskPriority.HIGH, deadline_tick=25),
        TaskSpec("search_2", TaskType.SEARCH, (5, 1), TaskPriority.MEDIUM, deadline_tick=40),
        TaskSpec("search_3", TaskType.SEARCH, (max_x, 0), TaskPriority.LOW, deadline_tick=55),
        TaskSpec("rescue_1", TaskType.RESCUE, (3, 3), TaskPriority.CRITICAL, deadline_tick=30),
        TaskSpec("rescue_2", TaskType.RESCUE, (5, 4), TaskPriority.HIGH, deadline_tick=45),
        TaskSpec("rescue_3", TaskType.RESCUE, (max_x, 5), TaskPriority.MEDIUM, deadline_tick=60),
        TaskSpec("supply_1", TaskType.SUPPLY_DELIVERY, (2, 5), TaskPriority.HIGH, deadline_tick=30),
        TaskSpec("supply_2", TaskType.SUPPLY_DELIVERY, (4, 6), TaskPriority.MEDIUM, deadline_tick=45),
        TaskSpec("supply_3", TaskType.SUPPLY_DELIVERY, (max_x - 1, max_y), TaskPriority.LOW, deadline_tick=60),
    )


def _constrained_terrain() -> tuple[tuple[int, int, TerrainType], ...]:
    """Obstacles, buildings, and water that force detours while staying solvable."""
    return (
        (2, 1, TerrainType.BUILDING),
        (2, 2, TerrainType.BUILDING),
        (2, 3, TerrainType.OBSTACLE),
        (4, 2, TerrainType.WATER),
        (4, 3, TerrainType.WATER),
        (6, 4, TerrainType.OBSTACLE),
        (6, 5, TerrainType.BUILDING),
    )


def build_default_scenarios() -> tuple[ExperimentScenario, ...]:
    """Return the five deterministic SwarmOS benchmark scenarios."""
    agents = _default_agents()
    sim_config = _default_sim_config()

    baseline = ExperimentScenario(
        name="baseline",
        world_width=8,
        world_height=8,
        world_seed=100,
        network_seed=1000,
        max_ticks=40,
        agents=agents,
        tasks=_balanced_tasks(),
        terrain=(),
        network=NetworkSpec(latency=1.0, reliability=1.0),
        simulation_config=sim_config,
    )

    high_task_load = ExperimentScenario(
        name="high_task_load",
        world_width=8,
        world_height=8,
        world_seed=200,
        network_seed=2000,
        max_ticks=60,
        agents=agents,
        tasks=_high_load_tasks(max_x=7, max_y=7),
        terrain=(),
        network=NetworkSpec(latency=1.0, reliability=1.0),
        simulation_config=sim_config,
    )

    difficult_terrain = ExperimentScenario(
        name="difficult_terrain",
        world_width=10,
        world_height=10,
        world_seed=300,
        network_seed=3000,
        max_ticks=60,
        agents=agents,
        tasks=(
            TaskSpec("search_1", TaskType.SEARCH, (6, 1), TaskPriority.HIGH, deadline_tick=35),
            TaskSpec("rescue_1", TaskType.RESCUE, (5, 4), TaskPriority.CRITICAL, deadline_tick=40),
            TaskSpec("supply_1", TaskType.SUPPLY_DELIVERY, (7, 6), TaskPriority.MEDIUM, deadline_tick=45),
        ),
        terrain=_constrained_terrain(),
        network=NetworkSpec(latency=1.0, reliability=1.0),
        simulation_config=sim_config,
    )

    unreliable_network = ExperimentScenario(
        name="unreliable_network",
        world_width=8,
        world_height=8,
        world_seed=400,
        network_seed=4000,
        max_ticks=60,
        agents=agents,
        tasks=_balanced_tasks(),
        terrain=(),
        network=NetworkSpec(latency=2.0, reliability=0.6),
        simulation_config=sim_config,
    )

    combined_stress = ExperimentScenario(
        name="combined_stress",
        world_width=10,
        world_height=10,
        world_seed=500,
        network_seed=5000,
        max_ticks=80,
        agents=agents,
        tasks=(
            TaskSpec("search_1", TaskType.SEARCH, (3, 0), TaskPriority.HIGH, deadline_tick=35),
            TaskSpec("search_2", TaskType.SEARCH, (6, 1), TaskPriority.MEDIUM, deadline_tick=55),
            TaskSpec("search_3", TaskType.SEARCH, (8, 2), TaskPriority.LOW, deadline_tick=75),
            TaskSpec("rescue_1", TaskType.RESCUE, (5, 4), TaskPriority.CRITICAL, deadline_tick=45),
            TaskSpec("rescue_2", TaskType.RESCUE, (7, 4), TaskPriority.HIGH, deadline_tick=60),
            TaskSpec("rescue_3", TaskType.RESCUE, (8, 7), TaskPriority.MEDIUM, deadline_tick=75),
            TaskSpec("supply_1", TaskType.SUPPLY_DELIVERY, (3, 5), TaskPriority.HIGH, deadline_tick=45),
            TaskSpec("supply_2", TaskType.SUPPLY_DELIVERY, (7, 6), TaskPriority.MEDIUM, deadline_tick=60),
            TaskSpec("supply_3", TaskType.SUPPLY_DELIVERY, (8, 8), TaskPriority.LOW, deadline_tick=75),
        ),
        terrain=_constrained_terrain(),
        network=NetworkSpec(latency=2.0, reliability=0.6),
        simulation_config=sim_config,
    )

    return (
        baseline,
        high_task_load,
        difficult_terrain,
        unreliable_network,
        combined_stress,
    )


class BenchmarkRunner:
    """Runs multi-scenario, multi-trial benchmarks using ExperimentRunner.

    Note: The MESSAGE_DRIVEN strategy uses message-passing rounds over
    CommunicationNetwork and MessageBus; it does not claim full decentralized
    consensus.
    """

    def __init__(
        self,
        experiment_runner: ExperimentRunner | None = None,
    ) -> None:
        self._experiment_runner = (
            experiment_runner
            if experiment_runner is not None
            else ExperimentRunner()
        )

    def run_scenario(
        self,
        scenario: ExperimentScenario,
        *,
        trial_count: int = 5,
        strategies: Sequence[AllocationStrategy] = DEFAULT_STRATEGIES,
    ) -> ScenarioBenchmarkResult:
        """Evaluate one scenario across strategies and deterministic trials."""
        if not isinstance(scenario, ExperimentScenario):
            raise TypeError("scenario must be an ExperimentScenario instance.")
        _validate_positive_int(trial_count, "trial_count")
        validated_strategies = _validate_strategies(strategies)

        trials_by_strategy: dict[AllocationStrategy, list[TrialResult]] = {
            strategy: [] for strategy in validated_strategies
        }

        for trial_index in range(trial_count):
            trial_scenario = _derive_trial_scenario(scenario, trial_index)
            results = self._experiment_runner.run_scenario(
                trial_scenario,
                strategies=validated_strategies,
            )
            for result in results:
                trials_by_strategy[result.strategy].append(result)

        summaries = tuple(
            _summarize_trials(
                scenario.name,
                strategy,
                trials_by_strategy[strategy],
            )
            for strategy in validated_strategies
        )

        return ScenarioBenchmarkResult(
            scenario_name=scenario.name,
            base_world_seed=scenario.world_seed,
            base_network_seed=scenario.network_seed,
            trial_count=trial_count,
            strategies=validated_strategies,
            summaries=summaries,
        )

    def run_suite(
        self,
        scenarios: Sequence[ExperimentScenario] | None = None,
        *,
        trial_count: int = 5,
        strategies: Sequence[AllocationStrategy] = DEFAULT_STRATEGIES,
    ) -> BenchmarkSuiteResult:
        """Run a sequence of scenarios (defaults to the 5 built-in scenarios)."""
        _validate_positive_int(trial_count, "trial_count")
        validated_strategies = _validate_strategies(strategies)

        selected_scenarios = (
            build_default_scenarios()
            if scenarios is None
            else tuple(scenarios)
        )
        if not selected_scenarios:
            raise ValueError("scenarios must not be empty.")

        scenario_results = tuple(
            self.run_scenario(
                scenario,
                trial_count=trial_count,
                strategies=validated_strategies,
            )
            for scenario in selected_scenarios
        )

        total_trials = (
            len(scenario_results) * len(validated_strategies) * trial_count
        )

        return BenchmarkSuiteResult(
            trial_count=trial_count,
            strategies=validated_strategies,
            scenarios=scenario_results,
            total_trials=total_trials,
        )
