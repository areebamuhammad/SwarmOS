import pytest

from backend.app.analytics.benchmarks import (
    BenchmarkRunner,
    DEFAULT_STRATEGIES,
    _summarize_trials,
    aggregate_metric,
    build_default_scenarios,
    compute_communication_reliability,
)
from backend.app.analytics.experiment import (
    AgentSpec,
    AllocationStrategy,
    ExperimentScenario,
    NetworkSpec,
    TaskSpec,
    TrialResult,
)
from backend.app.analytics.metrics import SimulationMetrics
from backend.app.coordination.scoring import TASK_ROLE_REQUIREMENTS
from backend.app.coordination.task import TaskPriority, TaskStatus, TaskType
from backend.app.simulation.engine import SimulationConfig
from backend.app.simulation.state import SimulationSnapshot, TaskSnapshot


def _tiny_scenario(
    name: str = "tiny",
    reliability: float = 1.0,
) -> ExperimentScenario:
    return ExperimentScenario(
        name=name,
        world_width=5,
        world_height=5,
        world_seed=10,
        network_seed=20,
        max_ticks=20,
        agents=(
            AgentSpec("d1", "drone", (0, 0)),
            AgentSpec("r1", "rescue_robot", (0, 1)),
            AgentSpec("s1", "supply_unit", (0, 2)),
        ),
        tasks=(
            TaskSpec("t1", TaskType.SEARCH, (2, 0), TaskPriority.HIGH, deadline_tick=15),
        ),
        network=NetworkSpec(latency=1.0, reliability=reliability),
        simulation_config=SimulationConfig(
            search_work_ticks=1,
            rescue_work_ticks=1,
            supply_delivery_work_ticks=1,
        ),
    )


class TestDefaultScenarios:
    def test_returns_five_unique_valid_scenarios(self) -> None:
        scenarios = build_default_scenarios()
        assert len(scenarios) == 5

        names = [s.name for s in scenarios]
        assert len(set(names)) == 5
        assert set(names) == {
            "baseline",
            "high_task_load",
            "difficult_terrain",
            "unreliable_network",
            "combined_stress",
        }

    def test_every_scenario_has_compatible_roles_for_all_tasks(self) -> None:
        for scenario in build_default_scenarios():
            roles = {a.role for a in scenario.agents}
            assert roles == {"drone", "rescue_robot", "supply_unit"}
            for task in scenario.tasks:
                required_role = TASK_ROLE_REQUIREMENTS[task.task_type]
                assert required_role in roles


class TestAggregationHelpers:
    def test_aggregate_metric_excludes_none_and_tracks_valid_count(self) -> None:
        agg = aggregate_metric([1.0, None, 3.0, None, 5.0])
        assert agg.mean == pytest.approx(3.0)
        assert agg.valid_count == 3

    def test_aggregate_metric_all_none_returns_none(self) -> None:
        agg = aggregate_metric([None, None])
        assert agg.mean is None
        assert agg.valid_count == 0

    def test_communication_reliability_normal_and_zero_denominator(self) -> None:
        assert compute_communication_reliability(3, 1) == pytest.approx(0.75)
        assert compute_communication_reliability(0, 0) is None
        assert compute_communication_reliability(None, 2) is None
        assert compute_communication_reliability(2, None) is None


class TestBenchmarkRunner:
    def test_rejects_invalid_trial_count_and_strategies(self) -> None:
        runner = BenchmarkRunner()
        scenario = _tiny_scenario()

        for bad_count in (0, -1, True, False, 2.5):
            with pytest.raises(ValueError, match="trial_count"):
                runner.run_scenario(
                    scenario,
                    trial_count=bad_count,  # type: ignore[arg-type]
                )

        with pytest.raises(ValueError, match="Duplicate allocation strategy"):
            runner.run_scenario(
                scenario,
                trial_count=1,
                strategies=(
                    AllocationStrategy.CENTRALIZED,
                    AllocationStrategy.CENTRALIZED,
                ),
            )

        with pytest.raises(ValueError, match="Invalid allocation strategy"):
            runner.run_scenario(
                scenario,
                trial_count=1,
                strategies=("invalid",),  # type: ignore[arg-type]
            )

    def test_default_suite_executes_75_trials(self) -> None:
        result = BenchmarkRunner().run_suite()
        assert len(result.scenarios) == 5
        assert result.trial_count == 5
        assert result.strategies == DEFAULT_STRATEGIES
        assert result.total_trials == 75
        assert (
            sum(
                len(summary.trials)
                for scenario in result.scenarios
                for summary in scenario.summaries
            )
            == 75
        )

    def test_same_seeds_produce_identical_results_and_preserve_scenario(
        self,
    ) -> None:
        scenario = _tiny_scenario()
        snapshot_before = (
            scenario.name,
            scenario.world_seed,
            scenario.network_seed,
            scenario.agents,
            scenario.tasks,
            scenario.terrain,
        )

        runner = BenchmarkRunner()
        first = runner.run_scenario(scenario, trial_count=2)
        second = runner.run_scenario(scenario, trial_count=2)

        assert (
            scenario.name,
            scenario.world_seed,
            scenario.network_seed,
            scenario.agents,
            scenario.tasks,
            scenario.terrain,
        ) == snapshot_before

        for strategy in DEFAULT_STRATEGIES:
            s1 = first.get_summary(strategy)
            s2 = second.get_summary(strategy)
            assert s1 == s2

    def test_strategies_receive_identical_seeds_and_comm_metrics_stay_none(
        self,
    ) -> None:
        result = BenchmarkRunner().run_scenario(_tiny_scenario(), trial_count=3)

        c_summary = result.get_summary(AllocationStrategy.CENTRALIZED)
        d_summary = result.get_summary(AllocationStrategy.DECENTRALIZED)
        m_summary = result.get_summary(AllocationStrategy.MESSAGE_DRIVEN)

        expected_world_seeds = [10, 11, 12]
        expected_network_seeds = [20, 21, 22]

        for summary in (c_summary, d_summary, m_summary):
            assert [t.world_seed for t in summary.trials] == expected_world_seeds
            assert [t.network_seed for t in summary.trials] == expected_network_seeds

        for non_bus in (c_summary, d_summary):
            assert non_bus.messages_delivered.mean is None
            assert non_bus.messages_delivered.valid_count == 0
            assert non_bus.packet_loss_count.mean is None
            assert non_bus.packet_loss_count.valid_count == 0
            assert non_bus.communication_reliability.mean is None
            assert non_bus.communication_reliability.valid_count == 0

        assert m_summary.messages_delivered.mean is not None
        assert m_summary.messages_delivered.valid_count == 3
        assert m_summary.packet_loss_count.valid_count == 3
        assert m_summary.communication_reliability.valid_count == 3

    def test_terminal_trials_counts_failed_and_cancelled_terminal_tasks(
        self,
    ) -> None:
        failed_and_cancelled_snapshot = SimulationSnapshot(
            tick=5,
            is_running=False,
            agents=(),
            tasks=(
                TaskSnapshot(
                    task_id="t_failed",
                    task_type=TaskType.SEARCH.value,
                    priority=TaskPriority.HIGH.value,
                    status=TaskStatus.FAILED.value,
                    location=(0, 0),
                    assigned_agent_id=None,
                    created_tick=0,
                    deadline_tick=None,
                    assigned_tick=None,
                    started_tick=None,
                    completed_tick=None,
                    failed_tick=5,
                    cancelled_tick=None,
                    energy_spent=0.0,
                ),
                TaskSnapshot(
                    task_id="t_cancelled",
                    task_type=TaskType.RESCUE.value,
                    priority=TaskPriority.MEDIUM.value,
                    status=TaskStatus.CANCELLED.value,
                    location=(1, 1),
                    assigned_agent_id=None,
                    created_tick=0,
                    deadline_tick=None,
                    assigned_tick=None,
                    started_tick=None,
                    completed_tick=None,
                    failed_tick=None,
                    cancelled_tick=5,
                    energy_spent=0.0,
                ),
            ),
        )
        metrics = SimulationMetrics(
            started_task_count=0,
            unstarted_task_count=2,
            mean_response_time_started=None,
            mean_response_time_censored=5.0,
            total_task_count=2,
            completed_task_count=0,
            completion_rate=0.0,
            priority_weighted_completion_rate=0.0,
            priority_weighted_on_time_completion_rate=None,
            tasks_without_deadline=2,
            total_energy_spent=0.0,
            energy_per_completed_task=None,
            agent_fairness_jain=None,
            allocated_task_count=0,
            current_allocation_rate=0.0,
        )
        trial = TrialResult(
            scenario_name="terminal-failed-and-cancelled",
            strategy=AllocationStrategy.CENTRALIZED,
            world_seed=1,
            network_seed=1,
            ticks_executed=5,
            all_tasks_terminal=True,
            reached_max_ticks=False,
            final_snapshot=failed_and_cancelled_snapshot,
            metrics=metrics,
        )
        summary = _summarize_trials(
            "terminal-failed-and-cancelled",
            AllocationStrategy.CENTRALIZED,
            [trial],
        )
        assert summary.terminal_trials == 1
        assert summary.completion_rate.mean == 0.0

    def test_validate_strategies_accepts_general_sequence_and_rejects_str(
        self,
    ) -> None:
        from collections.abc import Sequence

        class StrategySequence(Sequence):
            def __init__(self, items: tuple[AllocationStrategy, ...]) -> None:
                self._items = items

            def __getitem__(self, index):
                return self._items[index]

            def __len__(self) -> int:
                return len(self._items)

        runner = BenchmarkRunner()
        scenario = _tiny_scenario()

        result = runner.run_scenario(
            scenario,
            trial_count=1,
            strategies=StrategySequence((AllocationStrategy.CENTRALIZED,)),
        )
        assert result.strategies == (AllocationStrategy.CENTRALIZED,)

        with pytest.raises(TypeError, match="strategies must be a sequence"):
            runner.run_scenario(
                scenario,
                trial_count=1,
                strategies="centralized",  # type: ignore[arg-type]
            )
