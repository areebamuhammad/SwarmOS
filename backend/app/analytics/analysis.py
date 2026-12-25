from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from math import isfinite, sqrt

from backend.app.analytics.benchmarks import (
    BenchmarkSuiteResult,
    ScenarioBenchmarkResult,
    StrategySummary,
    compute_communication_reliability,
)
from backend.app.analytics.experiment import AllocationStrategy, TrialResult


class MetricDirection(str, Enum):
    """Indicates whether higher or lower values are preferred for a metric."""

    HIGHER_IS_BETTER = "higher_is_better"
    LOWER_IS_BETTER = "lower_is_better"


METRIC_DIRECTIONS: dict[str, MetricDirection] = {
    "completion_rate": MetricDirection.HIGHER_IS_BETTER,
    "priority_weighted_completion_rate": MetricDirection.HIGHER_IS_BETTER,
    "mean_response_time_started": MetricDirection.LOWER_IS_BETTER,
    "mean_response_time_censored": MetricDirection.LOWER_IS_BETTER,
    "total_energy_spent": MetricDirection.LOWER_IS_BETTER,
    "energy_per_completed_task": MetricDirection.LOWER_IS_BETTER,
    "agent_fairness_jain": MetricDirection.HIGHER_IS_BETTER,
    "communication_reliability": MetricDirection.HIGHER_IS_BETTER,
}

ANALYZED_METRIC_NAMES: tuple[str, ...] = tuple(METRIC_DIRECTIONS.keys())

DEFAULT_LIMITATIONS: tuple[str, ...] = (
    "Five trials per scenario and strategy are exploratory and insufficient "
    "for strong statistical conclusions or significance testing.",
    "No statistical significance tests, composite scores, or overall winners "
    "are computed.",
    "Communication reliability is only defined for strategies that use "
    "MessageBus; missing values for non-message-driven strategies are "
    "preserved as None and are not comparable across strategies.",
    "The MESSAGE_DRIVEN strategy reflects message-passing rounds over "
    "CommunicationNetwork and MessageBus, not full decentralized consensus.",
)


def _validate_non_negative_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer.")
    return value


def _validate_positive_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _validate_optional_non_negative_int(value: int | None, name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer or None.")
    return value


def _validate_optional_finite_float(
    value: float | None,
    name: str,
) -> float | None:
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
    ):
        raise ValueError(f"{name} must be a finite number or None.")
    return float(value)


@dataclass(frozen=True, slots=True)
class MetricStatistics:
    """Descriptive statistics over valid (non-None) observations."""

    mean: float | None
    std_dev: float | None
    minimum: float | None
    maximum: float | None
    valid_count: int
    direction: MetricDirection

    def __post_init__(self) -> None:
        _validate_non_negative_int(self.valid_count, "valid_count")
        if not isinstance(self.direction, MetricDirection):
            raise TypeError("direction must be a MetricDirection instance.")

        for name in ("mean", "std_dev", "minimum", "maximum"):
            object.__setattr__(
                self,
                name,
                _validate_optional_finite_float(getattr(self, name), name),
            )

        if self.valid_count == 0:
            if any(
                getattr(self, name) is not None
                for name in ("mean", "std_dev", "minimum", "maximum")
            ):
                raise ValueError(
                    "All numeric statistics must be None when valid_count is 0."
                )
        else:
            if any(
                getattr(self, name) is None
                for name in ("mean", "minimum", "maximum")
            ):
                raise ValueError(
                    "mean, minimum, and maximum must be set when valid_count > 0."
                )
            if self.valid_count == 1 and self.std_dev is not None:
                raise ValueError(
                    "std_dev must be None when valid_count is 1."
                )
            if self.valid_count >= 2 and (
                self.std_dev is None or self.std_dev < 0.0
            ):
                raise ValueError(
                    "std_dev must be a non-negative finite number when "
                    "valid_count >= 2."
                )
            if self.minimum > self.maximum:  # type: ignore[operator]
                raise ValueError("minimum must be less than or equal to maximum.")
            if not (self.minimum <= self.mean <= self.maximum):  # type: ignore[operator]
                raise ValueError("mean must be between minimum and maximum.")


@dataclass(frozen=True, slots=True)
class StrategyComparison:
    """Per-strategy metric statistics within a single scenario."""

    strategy: AllocationStrategy
    completion_rate: MetricStatistics
    priority_weighted_completion_rate: MetricStatistics
    mean_response_time_started: MetricStatistics
    mean_response_time_censored: MetricStatistics
    total_energy_spent: MetricStatistics
    energy_per_completed_task: MetricStatistics
    agent_fairness_jain: MetricStatistics
    communication_reliability: MetricStatistics

    def __post_init__(self) -> None:
        if not isinstance(self.strategy, AllocationStrategy):
            raise TypeError("strategy must be an AllocationStrategy instance.")
        for metric_name in ANALYZED_METRIC_NAMES:
            value = getattr(self, metric_name)
            if not isinstance(value, MetricStatistics):
                raise TypeError(
                    f"{metric_name} must be a MetricStatistics instance."
                )


@dataclass(frozen=True, slots=True)
class ScenarioAnalysis:
    """Analysis of all evaluated strategies for a single scenario."""

    scenario_name: str
    comparisons: tuple[StrategyComparison, ...]
    metric_leaders: tuple[tuple[str, tuple[AllocationStrategy, ...]], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.scenario_name, str) or not self.scenario_name.strip():
            raise ValueError("scenario_name must be a non-empty string.")
        if not isinstance(self.comparisons, tuple):
            raise TypeError("comparisons must be a tuple.")
        if not isinstance(self.metric_leaders, tuple):
            raise TypeError("metric_leaders must be a tuple.")

    def get_comparison(self, strategy: AllocationStrategy) -> StrategyComparison:
        """Return the StrategyComparison for the requested strategy."""
        for comparison in self.comparisons:
            if comparison.strategy == strategy:
                return comparison
        raise KeyError(f"Strategy '{strategy}' not present in scenario analysis.")

    def get_leaders(self, metric_name: str) -> tuple[AllocationStrategy, ...]:
        """Return the tied leader strategies for a metric name."""
        for name, leaders in self.metric_leaders:
            if name == metric_name:
                return leaders
        raise KeyError(f"Metric '{metric_name}' not present in scenario analysis.")


@dataclass(frozen=True, slots=True)
class BenchmarkAnalysis:
    """Pure statistical analysis derived from a BenchmarkSuiteResult."""

    trial_count: int
    strategies: tuple[AllocationStrategy, ...]
    total_trials: int
    scenarios: tuple[ScenarioAnalysis, ...]
    metric_directions: tuple[tuple[str, MetricDirection], ...]
    limitations: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_non_negative_int(self.trial_count, "trial_count")
        _validate_non_negative_int(self.total_trials, "total_trials")
        if not isinstance(self.strategies, tuple):
            raise TypeError("strategies must be a tuple.")
        if not isinstance(self.scenarios, tuple):
            raise TypeError("scenarios must be a tuple.")
        if not isinstance(self.metric_directions, tuple):
            raise TypeError("metric_directions must be a tuple.")
        if not isinstance(self.limitations, tuple):
            raise TypeError("limitations must be a tuple.")


_RATE_METRICS: frozenset[str] = frozenset({
    "completion_rate",
    "priority_weighted_completion_rate",
    "agent_fairness_jain",
    "communication_reliability",
})

_NON_NEGATIVE_METRICS: frozenset[str] = frozenset({
    "mean_response_time_started",
    "mean_response_time_censored",
    "total_energy_spent",
    "energy_per_completed_task",
})


def _validate_metric_value(value: float, metric_name: str | None) -> None:
    if metric_name in _RATE_METRICS and not (0.0 <= value <= 1.0):
        raise ValueError(
            f"{metric_name} values must be between 0.0 and 1.0."
        )
    if metric_name in _NON_NEGATIVE_METRICS and value < 0.0:
        raise ValueError(
            f"{metric_name} values must be non-negative."
        )


def compute_metric_statistics(
    values: Sequence[float | int | None],
    direction: MetricDirection,
    *,
    metric_name: str | None = None,
) -> MetricStatistics:
    """Compute mean, sample std_dev (n-1), min, max, and valid_count.

    Ignores ``None`` values. Rejects booleans and non-finite numeric values.
    """
    if not isinstance(direction, MetricDirection):
        raise TypeError("direction must be a MetricDirection instance.")
    if metric_name is not None and metric_name not in METRIC_DIRECTIONS:
        raise ValueError(f"Unknown metric_name: '{metric_name}'.")
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        raise TypeError("values must be a sequence of numbers or None.")

    valid: list[float] = []
    for item in values:
        if item is None:
            continue
        if (
            isinstance(item, bool)
            or not isinstance(item, (int, float))
            or not isfinite(item)
        ):
            raise ValueError(
                "All non-None observations must be finite numbers."
            )
        float_value = float(item)
        _validate_metric_value(float_value, metric_name)
        valid.append(float_value)

    count = len(valid)
    if count == 0:
        return MetricStatistics(
            mean=None,
            std_dev=None,
            minimum=None,
            maximum=None,
            valid_count=0,
            direction=direction,
        )

    mean_value = sum(valid) / count
    std_dev: float | None
    if count == 1:
        std_dev = None
    else:
        variance = sum((x - mean_value) ** 2 for x in valid) / (count - 1)
        std_dev = sqrt(variance)

    return MetricStatistics(
        mean=mean_value,
        std_dev=std_dev,
        minimum=min(valid),
        maximum=max(valid),
        valid_count=count,
        direction=direction,
    )


def _validate_strategy_tuple(
    strategies: object,
    name: str,
) -> tuple[AllocationStrategy, ...]:
    if not isinstance(strategies, tuple):
        raise TypeError(f"{name} must be a tuple.")
    if not strategies:
        raise ValueError(f"{name} must not be empty.")
    seen: set[AllocationStrategy] = set()
    for strategy in strategies:
        if not isinstance(strategy, AllocationStrategy):
            raise TypeError(
                f"All entries in {name} must be AllocationStrategy instances."
            )
        if strategy in seen:
            raise ValueError(
                f"Duplicate strategy in {name}: '{strategy.value}'."
            )
        seen.add(strategy)
    return strategies


def _compare_strategy(
    summary: StrategySummary,
    expected_scenario_name: str,
    expected_trial_count: int,
) -> StrategyComparison:
    if not isinstance(summary, StrategySummary):
        raise TypeError("Expected a StrategySummary instance.")
    if not isinstance(summary.strategy, AllocationStrategy):
        raise TypeError("summary.strategy must be an AllocationStrategy instance.")
    if summary.scenario_name != expected_scenario_name:
        raise ValueError(
            f"Summary scenario_name '{summary.scenario_name}' does not match "
            f"parent scenario '{expected_scenario_name}'."
        )
    _validate_non_negative_int(summary.trial_count, "summary.trial_count")
    if not isinstance(summary.trials, tuple):
        raise TypeError("StrategySummary.trials must be a tuple.")
    if summary.trial_count != len(summary.trials):
        raise ValueError(
            f"Summary trial_count ({summary.trial_count}) does not match "
            f"len(summary.trials) ({len(summary.trials)})."
        )
    if summary.trial_count != expected_trial_count:
        raise ValueError(
            f"Summary trial_count ({summary.trial_count}) does not match "
            f"expected trial_count ({expected_trial_count})."
        )

    trials = summary.trials
    comm_reliabilities: list[float | None] = []
    for trial in trials:
        if not isinstance(trial, TrialResult):
            raise TypeError("All entries in summary.trials must be TrialResult instances.")
        if trial.scenario_name != summary.scenario_name:
            raise ValueError(
                f"Trial scenario_name '{trial.scenario_name}' does not match "
                f"summary scenario_name '{summary.scenario_name}'."
            )
        if trial.strategy != summary.strategy:
            raise ValueError(
                f"Trial strategy '{trial.strategy}' does not match "
                f"summary strategy '{summary.strategy}'."
            )
        delivered = _validate_optional_non_negative_int(
            trial.metrics.messages_delivered,
            "messages_delivered",
        )
        packet_loss = _validate_optional_non_negative_int(
            trial.metrics.packet_loss_count,
            "packet_loss_count",
        )
        comm_reliabilities.append(
            compute_communication_reliability(delivered, packet_loss)
        )

    return StrategyComparison(
        strategy=summary.strategy,
        completion_rate=compute_metric_statistics(
            [t.metrics.completion_rate for t in trials],
            METRIC_DIRECTIONS["completion_rate"],
            metric_name="completion_rate",
        ),
        priority_weighted_completion_rate=compute_metric_statistics(
            [t.metrics.priority_weighted_completion_rate for t in trials],
            METRIC_DIRECTIONS["priority_weighted_completion_rate"],
            metric_name="priority_weighted_completion_rate",
        ),
        mean_response_time_started=compute_metric_statistics(
            [t.metrics.mean_response_time_started for t in trials],
            METRIC_DIRECTIONS["mean_response_time_started"],
            metric_name="mean_response_time_started",
        ),
        mean_response_time_censored=compute_metric_statistics(
            [t.metrics.mean_response_time_censored for t in trials],
            METRIC_DIRECTIONS["mean_response_time_censored"],
            metric_name="mean_response_time_censored",
        ),
        total_energy_spent=compute_metric_statistics(
            [t.metrics.total_energy_spent for t in trials],
            METRIC_DIRECTIONS["total_energy_spent"],
            metric_name="total_energy_spent",
        ),
        energy_per_completed_task=compute_metric_statistics(
            [t.metrics.energy_per_completed_task for t in trials],
            METRIC_DIRECTIONS["energy_per_completed_task"],
            metric_name="energy_per_completed_task",
        ),
        agent_fairness_jain=compute_metric_statistics(
            [t.metrics.agent_fairness_jain for t in trials],
            METRIC_DIRECTIONS["agent_fairness_jain"],
            metric_name="agent_fairness_jain",
        ),
        communication_reliability=compute_metric_statistics(
            comm_reliabilities,
            METRIC_DIRECTIONS["communication_reliability"],
            metric_name="communication_reliability",
        ),
    )


def _compute_metric_leaders(
    comparisons: tuple[StrategyComparison, ...],
) -> tuple[tuple[str, tuple[AllocationStrategy, ...]], ...]:
    leaders_by_metric: list[tuple[str, tuple[AllocationStrategy, ...]]] = []

    for metric_name, direction in METRIC_DIRECTIONS.items():
        candidates: list[tuple[AllocationStrategy, float]] = []
        for comp in comparisons:
            stats: MetricStatistics = getattr(comp, metric_name)
            if stats.mean is not None:
                candidates.append((comp.strategy, stats.mean))

        if not candidates:
            leaders_by_metric.append((metric_name, ()))
            continue

        if direction is MetricDirection.HIGHER_IS_BETTER:
            best_value = max(value for _, value in candidates)
        else:
            best_value = min(value for _, value in candidates)

        tied_leaders = tuple(
            strategy
            for strategy, value in candidates
            if value == best_value
        )
        leaders_by_metric.append((metric_name, tied_leaders))

    return tuple(leaders_by_metric)


def _analyze_scenario(
    scenario_result: ScenarioBenchmarkResult,
    expected_strategies: tuple[AllocationStrategy, ...],
    expected_trial_count: int,
) -> tuple[ScenarioAnalysis, int]:
    if not isinstance(scenario_result, ScenarioBenchmarkResult):
        raise TypeError("Expected a ScenarioBenchmarkResult instance.")
    if (
        not isinstance(scenario_result.scenario_name, str)
        or not scenario_result.scenario_name.strip()
    ):
        raise ValueError("scenario_name must be a non-empty string.")
    _validate_non_negative_int(scenario_result.trial_count, "scenario.trial_count")
    if scenario_result.trial_count != expected_trial_count:
        raise ValueError(
            f"Scenario '{scenario_result.scenario_name}' trial_count "
            f"({scenario_result.trial_count}) does not match suite trial_count "
            f"({expected_trial_count})."
        )

    scenario_strategies = _validate_strategy_tuple(
        scenario_result.strategies,
        f"scenario '{scenario_result.scenario_name}' strategies",
    )
    if set(scenario_strategies) != set(expected_strategies):
        raise ValueError(
            f"Scenario '{scenario_result.scenario_name}' strategies do not match "
            "suite strategies."
        )

    if not isinstance(scenario_result.summaries, tuple):
        raise TypeError("ScenarioBenchmarkResult.summaries must be a tuple.")

    comparisons_by_strategy: dict[AllocationStrategy, StrategyComparison] = {}
    trial_total = 0
    for summary in scenario_result.summaries:
        comparison = _compare_strategy(
            summary,
            scenario_result.scenario_name,
            expected_trial_count,
        )
        if comparison.strategy in comparisons_by_strategy:
            raise ValueError(
                f"Duplicate summary for strategy '{comparison.strategy.value}' "
                f"in scenario '{scenario_result.scenario_name}'."
            )
        comparisons_by_strategy[comparison.strategy] = comparison
        trial_total += len(summary.trials)

    if set(comparisons_by_strategy) != set(expected_strategies):
        raise ValueError(
            f"Scenario '{scenario_result.scenario_name}' summaries do not match "
            "expected strategies."
        )

    comparisons = tuple(
        comparisons_by_strategy[strategy]
        for strategy in expected_strategies
    )
    metric_leaders = _compute_metric_leaders(comparisons)

    return (
        ScenarioAnalysis(
            scenario_name=scenario_result.scenario_name,
            comparisons=comparisons,
            metric_leaders=metric_leaders,
        ),
        trial_total,
    )


def analyze_benchmarks(result: BenchmarkSuiteResult) -> BenchmarkAnalysis:
    """Analyze an existing BenchmarkSuiteResult without running simulations."""
    if not isinstance(result, BenchmarkSuiteResult):
        raise TypeError("result must be a BenchmarkSuiteResult instance.")
    if not isinstance(result.scenarios, tuple):
        raise TypeError("result.scenarios must be a tuple.")

    if not result.scenarios:
        raise ValueError("result.scenarios must not be empty.")

    expected_strategies = _validate_strategy_tuple(
        result.strategies,
        "result.strategies",
    )
    _validate_positive_int(result.trial_count, "trial_count")
    _validate_non_negative_int(result.total_trials, "total_trials")

    seen_scenario_names: set[str] = set()
    scenario_analyses_list: list[ScenarioAnalysis] = []
    actual_total_trials = 0

    for scenario_result in result.scenarios:
        if not isinstance(scenario_result, ScenarioBenchmarkResult):
            raise TypeError(
                "All entries in result.scenarios must be ScenarioBenchmarkResult instances."
            )
        if (
            not isinstance(scenario_result.scenario_name, str)
            or not scenario_result.scenario_name.strip()
        ):
            raise ValueError("scenario_name must be a non-empty string.")
        if scenario_result.scenario_name in seen_scenario_names:
            raise ValueError(
                f"Duplicate scenario_name: '{scenario_result.scenario_name}'."
            )
        seen_scenario_names.add(scenario_result.scenario_name)

        analysis, scenario_trials = _analyze_scenario(
            scenario_result,
            expected_strategies,
            result.trial_count,
        )
        scenario_analyses_list.append(analysis)
        actual_total_trials += scenario_trials

    if result.total_trials != actual_total_trials:
        raise ValueError(
            f"total_trials ({result.total_trials}) does not match actual "
            f"trial count ({actual_total_trials})."
        )

    return BenchmarkAnalysis(
        trial_count=result.trial_count,
        strategies=expected_strategies,
        total_trials=result.total_trials,
        scenarios=tuple(scenario_analyses_list),
        metric_directions=tuple(METRIC_DIRECTIONS.items()),
        limitations=DEFAULT_LIMITATIONS,
    )
