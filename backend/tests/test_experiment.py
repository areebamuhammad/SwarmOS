import pytest

from backend.app.analytics.experiment import (
    AgentSpec,
    AllocationStrategy,
    ExperimentRunner,
    ExperimentScenario,
    NetworkSpec,
    TaskSpec,
)
from backend.app.coordination.task import TaskPriority, TaskType
from backend.app.simulation.engine import SimulationConfig
from backend.app.simulation.world import TerrainType


def _simple_scenario(
    max_ticks: int = 30,
    network: NetworkSpec | None = None,
) -> ExperimentScenario:
    return ExperimentScenario(
        name="simple-rescue",
        world_width=6,
        world_height=6,
        world_seed=7,
        network_seed=11,
        max_ticks=max_ticks,
        agents=(
            AgentSpec(agent_id="a1", role="rescue_robot", position=(0, 0)),
            AgentSpec(agent_id="a2", role="drone", position=(0, 1)),
        ),
        tasks=(
            TaskSpec(
                task_id="t1",
                task_type=TaskType.RESCUE,
                location=(2, 0),
                priority=TaskPriority.HIGH,
                deadline_tick=25,
            ),
        ),
        network=network if network is not None else NetworkSpec(),
        simulation_config=SimulationConfig(
            search_work_ticks=2,
            rescue_work_ticks=2,
            supply_delivery_work_ticks=2,
        ),
    )


class TestScenarioValidation:
    def test_rejects_non_string_agent_role(self) -> None:
        with pytest.raises(ValueError, match="Invalid agent role"):
            AgentSpec("a1", 123, (0, 0))  # type: ignore[arg-type]

    def test_rejects_non_tuple_scenario_containers(self) -> None:
        with pytest.raises(TypeError, match="agents must be a tuple"):
            ExperimentScenario(
                name="bad-agents",
                agents=[AgentSpec("a1", "drone", (0, 0))],  # type: ignore[arg-type]
            )
        with pytest.raises(TypeError, match="tasks must be a tuple"):
            ExperimentScenario(
                name="bad-tasks",
                tasks=[TaskSpec("t1", TaskType.SEARCH, (0, 0))],  # type: ignore[arg-type]
            )
        with pytest.raises(TypeError, match="terrain must be a tuple"):
            ExperimentScenario(
                name="bad-terrain",
                terrain=[(0, 0, TerrainType.ROAD)],  # type: ignore[arg-type]
            )

    def test_rejects_duplicate_agent_ids(self) -> None:
        with pytest.raises(ValueError, match="Duplicate agent_id"):
            ExperimentScenario(
                name="dup-agents",
                agents=(
                    AgentSpec("a1", "drone", (0, 0)),
                    AgentSpec("a1", "rescue_robot", (1, 0)),
                ),
            )

    def test_rejects_duplicate_starting_positions(self) -> None:
        with pytest.raises(ValueError, match="Duplicate starting position"):
            ExperimentScenario(
                name="dup-pos",
                agents=(
                    AgentSpec("a1", "drone", (1, 1)),
                    AgentSpec("a2", "rescue_robot", (1, 1)),
                ),
            )

    def test_rejects_out_of_bounds_task(self) -> None:
        with pytest.raises(ValueError, match="outside the world"):
            ExperimentScenario(
                name="oob-task",
                world_width=4,
                world_height=4,
                tasks=(
                    TaskSpec("t1", TaskType.SEARCH, (4, 0)),
                ),
            )

    def test_rejects_invalid_terrain_coordinate(self) -> None:
        with pytest.raises(ValueError, match="outside the world"):
            ExperimentScenario(
                name="oob-terrain",
                world_width=4,
                world_height=4,
                terrain=((0, 4, TerrainType.BUILDING),),
            )

    def test_rejects_invalid_network_reliability(self) -> None:
        with pytest.raises(ValueError, match="reliability"):
            NetworkSpec(reliability=1.5)

    def test_rejects_duplicate_strategies(self) -> None:
        runner = ExperimentRunner()
        scenario = _simple_scenario()
        with pytest.raises(ValueError, match="Duplicate allocation strategy"):
            runner.run_scenario(
                scenario,
                strategies=(
                    AllocationStrategy.CENTRALIZED,
                    AllocationStrategy.CENTRALIZED,
                ),
            )

    def test_rejects_invalid_strategy(self) -> None:
        runner = ExperimentRunner()
        scenario = _simple_scenario()
        with pytest.raises(ValueError, match="Invalid allocation strategy"):
            runner.run_scenario(
                scenario,
                strategies=("not_a_strategy",),  # type: ignore[arg-type]
            )


class TestExperimentRunner:
    def test_empty_task_scenario_executes_zero_ticks(self) -> None:
        scenario = ExperimentScenario(
            name="empty-tasks",
            world_width=5,
            world_height=5,
            max_ticks=10,
            agents=(AgentSpec("a1", "drone", (0, 0)),),
            tasks=(),
        )
        result = ExperimentRunner().run_trial(
            scenario,
            AllocationStrategy.CENTRALIZED,
        )
        assert result.ticks_executed == 0
        assert result.all_tasks_terminal is True
        assert result.reached_max_ticks is False
        assert result.metrics.total_task_count == 0

    def test_both_terminal_flags_true_when_finishing_exactly_at_max_ticks(
        self,
    ) -> None:
        runner = ExperimentRunner()
        baseline = runner.run_trial(
            _simple_scenario(max_ticks=30),
            AllocationStrategy.CENTRALIZED,
        )
        assert baseline.all_tasks_terminal is True

        exact = runner.run_trial(
            _simple_scenario(max_ticks=baseline.ticks_executed),
            AllocationStrategy.CENTRALIZED,
        )
        assert exact.ticks_executed == baseline.ticks_executed
        assert exact.all_tasks_terminal is True
        assert exact.reached_max_ticks is True

    def test_max_ticks_limited_trial_sets_flags_independently(self) -> None:
        result = ExperimentRunner().run_trial(
            _simple_scenario(max_ticks=1),
            AllocationStrategy.CENTRALIZED,
        )
        assert result.ticks_executed == 1
        assert result.all_tasks_terminal is False
        assert result.reached_max_ticks is True

    def test_same_strategy_and_seeds_produce_identical_results(self) -> None:
        runner = ExperimentRunner()
        scenario = _simple_scenario()

        first = runner.run_trial(scenario, AllocationStrategy.MESSAGE_DRIVEN)
        second = runner.run_trial(scenario, AllocationStrategy.MESSAGE_DRIVEN)

        assert first.ticks_executed == second.ticks_executed
        assert first.all_tasks_terminal == second.all_tasks_terminal
        assert first.reached_max_ticks == second.reached_max_ticks
        assert first.final_snapshot == second.final_snapshot
        assert first.metrics == second.metrics

    def test_run_scenario_uses_identical_initial_conditions_and_comm_metrics(
        self,
    ) -> None:
        runner = ExperimentRunner()
        scenario = _simple_scenario(max_ticks=30)

        results = runner.run_scenario(scenario)
        assert [r.strategy for r in results] == [
            AllocationStrategy.CENTRALIZED,
            AllocationStrategy.DECENTRALIZED,
            AllocationStrategy.MESSAGE_DRIVEN,
        ]

        for result in results:
            assert result.scenario_name == scenario.name
            assert result.world_seed == scenario.world_seed
            assert result.network_seed == scenario.network_seed
            assert result.metrics.total_task_count == len(scenario.tasks)
            assert {a.agent_id for a in result.final_snapshot.agents} == {
                a.agent_id for a in scenario.agents
            }
            assert {t.task_id for t in result.final_snapshot.tasks} == {
                t.task_id for t in scenario.tasks
            }

        centralized, decentralized, message_driven = results
        for non_bus in (centralized, decentralized):
            assert non_bus.metrics.messages_delivered is None
            assert non_bus.metrics.packet_loss_count is None
            assert non_bus.metrics.messages_per_completed_task is None

        assert message_driven.metrics.messages_delivered is not None
        assert message_driven.metrics.packet_loss_count is not None

    def test_zero_reliability_records_packet_loss(self) -> None:
        scenario = _simple_scenario(
            max_ticks=10,
            network=NetworkSpec(latency=1.0, reliability=0.0),
        )
        result = ExperimentRunner().run_trial(
            scenario,
            AllocationStrategy.MESSAGE_DRIVEN,
        )
        assert result.metrics.packet_loss_count is not None
        assert result.metrics.packet_loss_count > 0
        assert result.all_tasks_terminal is False
        assert result.reached_max_ticks is True
