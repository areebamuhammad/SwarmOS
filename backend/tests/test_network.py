import pytest

from backend.app.communication.network import (
    CommunicationNetwork,
    NetworkLink,
)


@pytest.fixture
def network():
    network = CommunicationNetwork()

    network.add_agent("drone_01")
    network.add_agent("drone_02")
    network.add_agent("robot_01")

    return network


def test_network_registers_agents(network):
    assert network.agents == {
        "drone_01",
        "drone_02",
        "robot_01",
    }


def test_network_returns_copy_of_agents(network):
    agents = network.agents
    agents.add("unknown_agent")

    assert "unknown_agent" not in network.agents


def test_network_adds_communication_link(network):
    link = network.add_link("drone_01", "robot_01")

    assert isinstance(link, NetworkLink)
    assert network.has_connection("drone_01", "robot_01")


def test_network_connection_is_bidirectional(network):
    network.add_link("drone_01", "robot_01")

    assert network.has_connection("drone_01", "robot_01")
    assert network.has_connection("robot_01", "drone_01")


def test_network_rejects_unknown_agent(network):
    with pytest.raises(ValueError):
        network.add_link("drone_01", "unknown_agent")


def test_network_rejects_empty_agent_id(network):
    with pytest.raises(ValueError):
        network.add_agent("   ")


def test_network_rejects_self_connection(network):
    with pytest.raises(ValueError):
        network.add_link("drone_01", "drone_01")


@pytest.mark.parametrize("latency", [-1, float("inf"), float("nan")])
def test_network_rejects_invalid_latency(network, latency):
    with pytest.raises(ValueError):
        network.add_link(
            "drone_01",
            "robot_01",
            latency=latency,
        )


@pytest.mark.parametrize(
    "reliability",
    [-0.1, 1.1, float("inf"), float("nan")],
)
def test_network_rejects_invalid_reliability(network, reliability):
    with pytest.raises(ValueError):
        network.add_link(
            "drone_01",
            "robot_01",
            reliability=reliability,
        )


def test_network_stores_latency_and_reliability(network):
    link = network.add_link(
        "drone_01",
        "robot_01",
        latency=2.5,
        reliability=0.8,
    )

    assert link.latency == 2.5
    assert link.reliability == 0.8


def test_network_finds_neighbors(network):
    network.add_link("drone_01", "drone_02")
    network.add_link("drone_01", "robot_01")

    assert network.get_neighbors("drone_01") == {
        "drone_02",
        "robot_01",
    }


def test_network_does_not_return_inactive_neighbors(network):
    network.add_link("drone_01", "robot_01")
    network.set_link_status("drone_01", "robot_01", False)

    assert network.get_neighbors("drone_01") == set()


def test_network_simulates_communication_blackout(network):
    network.add_link("drone_01", "robot_01")

    network.set_link_status("drone_01", "robot_01", False)

    assert not network.has_connection("drone_01", "robot_01")


def test_network_restores_communication(network):
    network.add_link("drone_01", "robot_01")
    network.set_link_status("drone_01", "robot_01", False)
    network.set_link_status("drone_01", "robot_01", True)

    assert network.has_connection("drone_01", "robot_01")


def test_network_rejects_status_change_for_missing_link(network):
    with pytest.raises(ValueError):
        network.set_link_status("drone_01", "robot_01", False)


def test_network_removes_link(network):
    network.add_link("drone_01", "robot_01")
    network.remove_link("drone_01", "robot_01")

    assert not network.has_connection("drone_01", "robot_01")


def test_network_rejects_removing_missing_link(network):
    with pytest.raises(ValueError):
        network.remove_link("drone_01", "robot_01")


def test_network_returns_existing_link(network):
    original = network.add_link("drone_01", "robot_01")

    retrieved = network.get_link("robot_01", "drone_01")

    assert retrieved is original


def test_network_exposes_links_as_tuple(network):
    network.add_link("drone_01", "robot_01")

    assert isinstance(network.links, tuple)
    assert len(network.links) == 1


def test_network_rejects_unknown_agent_neighbor_lookup(network):
    with pytest.raises(ValueError):
        network.get_neighbors("unknown_agent")