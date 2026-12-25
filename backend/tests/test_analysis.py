from dataclasses import replace
from math import sqrt
import pytest

from backend.app.analytics.analysis import (
    METRIC_DIRECTIONS,
    MetricDirection,
    MetricStatistics,
    analyze_benchmarks,
    compute_metric_statistics,
)
from backend.app.analytics.benchmarks import (
    BenchmarkSuiteResult,
    ScenarioBenchmarkResult,
    _summarize_trials,
)
from backend.app.analytics.experiment import (
    AllocationStrategy,
    TrialResult,
)
from backend.app.analytics.metrics import SimulationMetrics
from backend.app.simulation.state import SimulationSnapshot


def _make_trial(
    scenario_name: str,
    strategy: AllocationStrategy,
    *,
    completion_rate: float | None = 1.0,
    priority_weighted_completion_rate: float | None = 1.0,
    mean_response_time_started: float | None = 2.0,
    mean_response_time_censored: float | None = 2.0,
    total_energy_spent: float = 10.0,
    energy_per_completed_task: float | None = 10.0,
    agent_fairness_jain: float | None = 1.0,
    messages_delivered: int | None = None,
    packet_loss_count: int | None = None,
) -> TrialResult:
    metrics = SimulationMetrics(
        started_task_count=1,
        unstarted_task_count=0,
        mean_response_time_started=mean_response_time_started,
        mean_response_time_censored=mean_response_time_censored,
        total_task_count=1,
        completed_task_count=1,
        completion_rate=completion_rate,
        priority_weighted_completion_rate=priority_weighted_completion_rate,
        priority_weighted_on_time_completion_rate=None,
        tasks_without_deadline=1,
        total_energy_spent=total_energy_spent,
        energy_per_completed_task=energy_per_completed_task,
        agent_fairness_jain=agent_fairness_jain,
        allocated_task_count=1,
        current_allocation_rate=1.0,
        messages_delivered=messages_delivered,
        packet_loss_count=packet_loss_count,
    )
    return TrialResult(
        scenario_name=scenario_name,
        strategy=strategy,
        world_seed=1,
        network_seed=1,
        ticks_executed=5,
        all_tasks_terminal=True,
        reached_max_ticks=False,
        final_snapshot=SimulationSnapshot(tick=5, is_running=False, agents=(), tasks=()),
        metrics=metrics,
    )


def _make_suite(
    scenarios: tuple[ScenarioBenchmarkResult, ...],
    trial_count: int = 2,
) -> BenchmarkSuiteResult:
    strategies = (
        AllocationStrategy.CENTRALIZED,
        AllocationStrategy.DECENTRALIZED,
        AllocationStrategy.MESSAGE_DRIVEN,
    )
    total = sum(len(s.trials) for sc in scenarios for s in sc.summaries)
    return BenchmarkSuiteResult(
        trial_count=trial_count,
        strategies=strategies,
        scenarios=scenarios,
        total_trials=total,
    )


class TestComputeMetricStatistics:
    def test_normal_sample_statistics_and_std_dev(self) -> None:
        stats = compute_metric_statistics(
            [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0],
            MetricDirection.HIGHER_IS_BETTER,
        )
        assert stats.valid_count == 8
        assert stats.mean == pytest.approx(5.0)
        assert stats.minimum == pytest.approx(2.0)
        assert stats.maximum == pytest.approx(9.0)
        # Sample variance (n-1=7): 32 / 7
        assert stats.std_dev == pytest.approx(sqrt(32.0 / 7.0))
        assert stats.direction is MetricDirection.HIGHER_IS_BETTER

    def test_ignores_none_observations(self) -> None:
        stats = compute_metric_statistics(
            [2.0, None, 6.0, None],
            MetricDirection.LOWER_IS_BETTER,
        )
        assert stats.valid_count == 2
        assert stats.mean == pytest.approx(4.0)
        assert stats.std_dev == pytest.approx(sqrt(8.0))
        assert stats.minimum == pytest.approx(2.0)
        assert stats.maximum == pytest.approx(6.0)

    def test_single_observation_has_none_std_dev(self) -> None:
        stats = compute_metric_statistics([4.5], MetricDirection.LOWER_IS_BETTER)
        assert stats.valid_count == 1
        assert stats.mean == pytest.approx(4.5)
        assert stats.std_dev is None
        assert stats.minimum == pytest.approx(4.5)
        assert stats.maximum == pytest.approx(4.5)

    def test_empty_and_all_none_return_all_none(self) -> None:
        for values in ([], [None, None]):
            stats = compute_metric_statistics(values, MetricDirection.HIGHER_IS_BETTER)
            assert stats.valid_count == 0
            assert stats.mean is None
            assert stats.std_dev is None
            assert stats.minimum is None
            assert stats.maximum is None

    def test_rejects_booleans_and_non_finite_values(self) -> None:
        for bad_value in (True, False, float("nan"), float("inf")):
            with pytest.raises(ValueError, match="finite numbers"):
                compute_metric_statistics(
                    [1.0, bad_value],  # type: ignore[list-item]
                    MetricDirection.HIGHER_IS_BETTER,
                )


class TestAnalyzeBenchmarks:
    def test_multiple_scenarios_all_strategies_and_tied_leaders(self) -> None:
        strategies = (
            AllocationStrategy.CENTRALIZED,
            AllocationStrategy.DECENTRALIZED,
            AllocationStrategy.MESSAGE_DRIVEN,
        )

        # Scenario 1: tie on completion_rate between centralized and decentralized
        s1_summaries = (
            _summarize_trials(
                "s1",
                AllocationStrategy.CENTRALIZED,
                [
                    _make_trial("s1", AllocationStrategy.CENTRALIZED, completion_rate=1.0, total_energy_spent=8.0),
                    _make_trial("s1", AllocationStrategy.CENTRALIZED, completion_rate=1.0, total_energy_spent=12.0),
                ],
            ),
            _summarize_trials(
                "s1",
                AllocationStrategy.DECENTRALIZED,
                [
                    _make_trial("s1", AllocationStrategy.DECENTRALIZED, completion_rate=1.0, total_energy_spent=14.0),
                    _make_trial("s1", AllocationStrategy.DECENTRALIZED, completion_rate=1.0, total_energy_spent=16.0),
                ],
            ),
            _summarize_trials(
                "s1",
                AllocationStrategy.MESSAGE_DRIVEN,
                [
                    _make_trial(
                        "s1",
                        AllocationStrategy.MESSAGE_DRIVEN,
                        completion_rate=0.5,
                        total_energy_spent=20.0,
                        messages_delivered=3,
                        packet_loss_count=1,
                    ),
                    _make_trial(
                        "s1",
                        AllocationStrategy.MESSAGE_DRIVEN,
                        completion_rate=0.5,
                        total_energy_spent=20.0,
                        messages_delivered=4,
                        packet_loss_count=0,
                    ),
                ],
            ),
        )
        s1 = ScenarioBenchmarkResult(
            scenario_name="s1",
            base_world_seed=1,
            base_network_seed=1,
            trial_count=2,
            strategies=strategies,
            summaries=s1_summaries,
        )

        suite = _make_suite((s1,), trial_count=2)
        analysis = analyze_benchmarks(suite)

        assert analysis.trial_count == 2
        assert analysis.total_trials == 6
        assert dict(analysis.metric_directions) == METRIC_DIRECTIONS
        assert any("exploratory" in note.lower() for note in analysis.limitations)

        s1_analysis = analysis.scenarios[0]
        assert s1_analysis.scenario_name == "s1"

        # Tied leaders for completion_rate (1.0 vs 1.0 vs 0.5)
        assert s1_analysis.get_leaders("completion_rate") == (
            AllocationStrategy.CENTRALIZED,
            AllocationStrategy.DECENTRALIZED,
        )
        # Lower is better for total_energy_spent (10.0 vs 15.0 vs 20.0)
        assert s1_analysis.get_leaders("total_energy_spent") == (
            AllocationStrategy.CENTRALIZED,
        )

        # Communication reliability preserved as None for non-bus strategies
        c_comp = s1_analysis.get_comparison(AllocationStrategy.CENTRALIZED)
        d_comp = s1_analysis.get_comparison(AllocationStrategy.DECENTRALIZED)
        m_comp = s1_analysis.get_comparison(AllocationStrategy.MESSAGE_DRIVEN)

        assert c_comp.communication_reliability.valid_count == 0
        assert c_comp.communication_reliability.mean is None
        assert d_comp.communication_reliability.valid_count == 0
        assert d_comp.communication_reliability.mean is None

        # MESSAGE_DRIVEN: (0.75 + 1.0) / 2 = 0.875
        assert m_comp.communication_reliability.valid_count == 2
        assert m_comp.communication_reliability.mean == pytest.approx(0.875)

        # Input suite remains unchanged
        assert suite.scenarios[0].scenario_name == "s1"
        assert suite.total_trials == 6

    def test_rejects_invalid_input_and_malformed_structures(self) -> None:
        with pytest.raises(TypeError, match="BenchmarkSuiteResult"):
            analyze_benchmarks("not-a-result")  # type: ignore[arg-type]

        with pytest.raises(ValueError, match="valid_count is 0"):
            MetricStatistics(
                mean=1.0,
                std_dev=None,
                minimum=1.0,
                maximum=1.0,
                valid_count=0,
                direction=MetricDirection.HIGHER_IS_BETTER,
            )

        with pytest.raises(ValueError, match="valid_count is 1"):
            MetricStatistics(
                mean=1.0,
                std_dev=0.0,
                minimum=1.0,
                maximum=1.0,
                valid_count=1,
                direction=MetricDirection.HIGHER_IS_BETTER,
            )

        with pytest.raises(ValueError, match="mean must be between"):
            MetricStatistics(
                mean=5.0,
                std_dev=1.0,
                minimum=1.0,
                maximum=3.0,
                valid_count=2,
                direction=MetricDirection.HIGHER_IS_BETTER,
            )

    def test_validates_metric_ranges_and_non_negative_constraints(self) -> None:
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            compute_metric_statistics(
                [1.2],
                MetricDirection.HIGHER_IS_BETTER,
                metric_name="completion_rate",
            )
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            compute_metric_statistics(
                [-0.1],
                MetricDirection.HIGHER_IS_BETTER,
                metric_name="agent_fairness_jain",
            )
        with pytest.raises(ValueError, match="non-negative"):
            compute_metric_statistics(
                [-1.0],
                MetricDirection.LOWER_IS_BETTER,
                metric_name="total_energy_spent",
            )
        with pytest.raises(ValueError, match="non-negative"):
            compute_metric_statistics(
                [-0.5],
                MetricDirection.LOWER_IS_BETTER,
                metric_name="mean_response_time_started",
            )
        with pytest.raises(ValueError, match="Unknown metric_name"):
            compute_metric_statistics(
                [1.0],
                MetricDirection.HIGHER_IS_BETTER,
                metric_name="unknown_metric",
            )

    def test_validates_suite_structure_consistency(self) -> None:
        strategies = (
            AllocationStrategy.CENTRALIZED,
            AllocationStrategy.DECENTRALIZED,
            AllocationStrategy.MESSAGE_DRIVEN,
        )
        base_summaries = tuple(
            _summarize_trials("s1", strat, [_make_trial("s1", strat)])
            for strat in strategies
        )
        s1 = ScenarioBenchmarkResult(
            scenario_name="s1",
            base_world_seed=1,
            base_network_seed=1,
            trial_count=1,
            strategies=strategies,
            summaries=base_summaries,
        )
        valid_suite = _make_suite((s1,), trial_count=1)

        # Duplicate suite strategy
        with pytest.raises(ValueError, match="Duplicate strategy"):
            analyze_benchmarks(
                replace(
                    valid_suite,
                    strategies=(
                        AllocationStrategy.CENTRALIZED,
                        AllocationStrategy.CENTRALIZED,
                    ),
                )
            )

        # Duplicate scenario names
        with pytest.raises(ValueError, match="Duplicate scenario_name"):
            analyze_benchmarks(replace(valid_suite, scenarios=(s1, s1), total_trials=6))

        # Missing summary for expected strategy
        with pytest.raises(ValueError, match="summaries do not match"):
            analyze_benchmarks(
                replace(
                    valid_suite,
                    scenarios=(replace(s1, summaries=base_summaries[:2]),),
                    total_trials=2,
                )
            )

        # Incorrect summary trial_count
        bad_summary = replace(base_summaries[0], trial_count=99)
        with pytest.raises(ValueError, match="Summary trial_count"):
            analyze_benchmarks(
                replace(
                    valid_suite,
                    scenarios=(replace(s1, summaries=(bad_summary, *base_summaries[1:])),),
                )
            )

        # Incorrect suite total_trials
        with pytest.raises(ValueError, match="total_trials"):
            analyze_benchmarks(replace(valid_suite, total_trials=999))

        # Mismatched trial identity
        bad_trial = replace(base_summaries[0].trials[0], scenario_name="other")
        bad_trial_summary = replace(base_summaries[0], trials=(bad_trial,))
        with pytest.raises(ValueError, match="Trial scenario_name"):
            analyze_benchmarks(
                replace(
                    valid_suite,
                    scenarios=(replace(s1, summaries=(bad_trial_summary, *base_summaries[1:])),),
                )
            )

        # Negative / boolean counts
        with pytest.raises(ValueError, match="positive integer"):
            analyze_benchmarks(replace(valid_suite, trial_count=-1))
        with pytest.raises(ValueError, match="positive integer"):
            analyze_benchmarks(replace(valid_suite, trial_count=0))
        with pytest.raises(ValueError, match="non-negative integer"):
            analyze_benchmarks(replace(valid_suite, total_trials=True))  # type: ignore[arg-type]

        # Empty scenarios
        with pytest.raises(ValueError, match="must not be empty"):
            analyze_benchmarks(replace(valid_suite, scenarios=(), total_trials=0))

        # Malformed non-string scenario name (must not raise TypeError from hashing)
        with pytest.raises(ValueError, match="non-empty string"):
            analyze_benchmarks(
                replace(
                    valid_suite,
                    scenarios=(replace(s1, scenario_name=["unhashable"]),),  # type: ignore[arg-type]
                )
            )

        # Summary trial_count matches len(trials) but not suite trial_count
        two_trial_summary = _summarize_trials(
            "s1",
            AllocationStrategy.CENTRALIZED,
            [
                _make_trial("s1", AllocationStrategy.CENTRALIZED),
                _make_trial("s1", AllocationStrategy.CENTRALIZED),
            ],
        )
        with pytest.raises(ValueError, match="expected trial_count"):
            analyze_benchmarks(
                replace(
                    valid_suite,
                    scenarios=(replace(s1, summaries=(two_trial_summary, *base_summaries[1:])),),
                    total_trials=4,
                )
            )

        # Reordered summaries still output in suite strategy order
        reordered = replace(s1, summaries=tuple(reversed(base_summaries)))
        ordered_analysis = analyze_benchmarks(replace(valid_suite, scenarios=(reordered,)))
        assert tuple(c.strategy for c in ordered_analysis.scenarios[0].comparisons) == strategies

        # Invalid communication counters: negative, boolean, float
        for bad_counter in (-1, True, 1.5):
            bad_trial = _make_trial(
                "s1",
                AllocationStrategy.MESSAGE_DRIVEN,
                messages_delivered=bad_counter,  # type: ignore[arg-type]
                packet_loss_count=0,
            )
            bad_comm_summary = _summarize_trials(
                "s1",
                AllocationStrategy.MESSAGE_DRIVEN,
                [bad_trial],
            )
            with pytest.raises(ValueError, match="messages_delivered"):
                analyze_benchmarks(
                    replace(
                        valid_suite,
                        scenarios=(replace(s1, summaries=(*base_summaries[:2], bad_comm_summary)),),
                    )
                )

            bad_loss_trial = _make_trial(
                "s1",
                AllocationStrategy.MESSAGE_DRIVEN,
                messages_delivered=0,
                packet_loss_count=bad_counter,  # type: ignore[arg-type]
            )
            bad_loss_summary = _summarize_trials(
                "s1",
                AllocationStrategy.MESSAGE_DRIVEN,
                [bad_loss_trial],
            )
            with pytest.raises(ValueError, match="packet_loss_count"):
                analyze_benchmarks(
                    replace(
                        valid_suite,
                        scenarios=(replace(s1, summaries=(*base_summaries[:2], bad_loss_summary)),),
                    )
                )
