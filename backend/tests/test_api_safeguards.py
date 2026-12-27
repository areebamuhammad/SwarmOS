import json

from fastapi.testclient import TestClient

from backend.app.api.middleware import (
    MAX_BODY_BYTES,
    POST_RATE_LIMIT,
    PublicApiSafeguardsMiddleware,
    extract_client_ip,
)
from backend.app.main import create_app


def _make_client_with_clock(clock_box: list[float]) -> TestClient:
    app = create_app()
    app.user_middleware = [
        m for m in app.user_middleware if m.cls is not PublicApiSafeguardsMiddleware
    ]
    app.add_middleware(
        PublicApiSafeguardsMiddleware,
        clock=lambda: clock_box[0],
    )
    app.middleware_stack = app.build_middleware_stack()
    return TestClient(app)


def test_agent_creation_enforces_max_agents_cap() -> None:
    with TestClient(create_app()) as client:
        for i in range(20):
            resp = client.post(
                "/simulation/agents",
                json={
                    "agent_id": f"AG-{i:02d}",
                    "role": "drone",
                    "x": i % 20,
                    "y": i // 20,
                },
            )
            assert resp.status_code == 201

        overflow = client.post(
            "/simulation/agents",
            json={
                "agent_id": "AG-20",
                "role": "drone",
                "x": 5,
                "y": 5,
            },
        )
        assert overflow.status_code == 409
        assert "Maximum agent limit" in overflow.json()["detail"]

        state = client.get("/simulation/state").json()
        assert len(state["agents"]) == 20


def test_post_rate_limit_enforced_and_get_polling_unaffected() -> None:
    clock = [100.0]
    with _make_client_with_clock(clock) as client:
        for _ in range(POST_RATE_LIMIT):
            resp = client.post("/simulation/step")
            assert resp.status_code == 200

        blocked = client.post("/simulation/step")
        assert blocked.status_code == 429
        assert int(blocked.headers["retry-after"]) >= 1

        # GET polling remains unaffected.
        for _ in range(5):
            assert client.get("/simulation/state").status_code == 200
            assert client.get("/simulation/metrics").status_code == 200

        # Window expiry restores access.
        clock[0] += 61.0
        assert client.post("/simulation/step").status_code == 200


def test_reset_counts_toward_post_limit_and_has_independent_cooldown() -> None:
    clock = [100.0]
    with _make_client_with_clock(clock) as client:
        # First reset works immediately.
        first = client.post("/simulation/reset")
        assert first.status_code == 200

        # Second reset blocked by cooldown without changing state.
        client.post("/simulation/step")
        second = client.post("/simulation/reset")
        assert second.status_code == 429
        assert int(second.headers["retry-after"]) >= 1
        assert client.get("/simulation/state").json()["tick"] == 1

        # First reset, step, and second reset already consumed 3 of the 30 POST slots.
        for _ in range(POST_RATE_LIMIT - 3):
            assert client.post("/simulation/step").status_code == 200

        # General POST limit now blocks even after reset cooldown expires.
        clock[0] += 31.0
        blocked_reset = client.post("/simulation/reset")
        assert blocked_reset.status_code == 429
        assert int(blocked_reset.headers["retry-after"]) >= 1


def test_spoofed_forwarding_headers_cannot_bypass_limiter() -> None:
    clock = [100.0]
    with _make_client_with_clock(clock) as client:
        for i in range(POST_RATE_LIMIT):
            resp = client.post(
                "/simulation/step",
                headers={
                    "True-Client-IP": f"203.0.113.{i + 1}",
                    "CF-Connecting-IP": f"198.51.100.{i + 1}",
                    "X-Forwarded-For": f"192.0.2.{i + 1}, 10.0.0.1",
                },
            )
            assert resp.status_code == 200

        bypass = client.post(
            "/simulation/step",
            headers={
                "True-Client-IP": "203.0.113.250",
                "CF-Connecting-IP": "198.51.100.250",
                "X-Forwarded-For": "192.0.2.250, 10.0.0.1",
            },
        )
        assert bypass.status_code == 429


def test_extract_client_ip_ignores_untrusted_forwarding_headers() -> None:
    assert (
        extract_client_ip(
            {
                "headers": [
                    (b"true-client-ip", b"203.0.113.10"),
                    (b"cf-connecting-ip", b"198.51.100.20"),
                    (b"x-forwarded-for", b"192.0.2.30, 10.0.0.1"),
                ],
                "client": ("10.0.0.5", 1234),
            }
        )
        == "10.0.0.5"
    )
    assert extract_client_ip({"headers": [], "client": None}) == "unknown"


def test_request_body_limit_and_content_length_edge_cases() -> None:
    with TestClient(create_app()) as client:
        # Malformed Content-Length.
        bad = client.post(
            "/simulation/agents",
            content=b"{}",
            headers={"Content-Type": "application/json", "Content-Length": "abc"},
        )
        assert bad.status_code == 400

        # Negative Content-Length.
        neg = client.post(
            "/simulation/agents",
            content=b"{}",
            headers={"Content-Type": "application/json", "Content-Length": "-5"},
        )
        assert neg.status_code == 400

        # Oversized body with Content-Length.
        oversized = json.dumps({"agent_id": "A" * (MAX_BODY_BYTES + 100)}).encode("utf-8")
        resp = client.post(
            "/simulation/agents",
            content=oversized,
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 413

        # Oversized chunked/streaming body without Content-Length.
        def chunked_gen():
            chunk = b"x" * 4096
            for _ in range(6):
                yield chunk

        chunked = client.post(
            "/simulation/agents",
            content=chunked_gen(),
            headers={"Content-Type": "application/json"},
        )
        assert chunked.status_code == 413


def test_security_headers_present_without_duplicates() -> None:
    with TestClient(create_app()) as client:
        for path in ("/health", "/simulation/state"):
            resp = client.get(path)
            assert resp.status_code == 200
            assert resp.headers.get_list("x-content-type-options") == ["nosniff"]
            assert resp.headers.get_list("x-frame-options") == ["DENY"]
            assert resp.headers.get_list("referrer-policy") == ["no-referrer"]


def test_api_docs_enabled_in_development_mode(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "development")
    with TestClient(create_app()) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/redoc").status_code == 200
        assert client.get("/openapi.json").status_code == 200


def test_api_docs_disabled_in_production_mode(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    with TestClient(create_app()) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_metrics_endpoint_returns_generic_500_without_leaking_exception(monkeypatch) -> None:
    def _boom(_snapshot, **_kwargs):
        raise ValueError("secret internal failure detail")

    monkeypatch.setattr("backend.app.api.simulation.compute_metrics", _boom)
    with TestClient(create_app()) as client:
        resp = client.get("/simulation/metrics")
        assert resp.status_code == 500
        detail = resp.json()["detail"]
        assert detail == "Failed to compute simulation metrics."
        assert "secret internal failure detail" not in detail
