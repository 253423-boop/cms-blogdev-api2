import asyncio
import threading
from unittest.mock import MagicMock

import httpx
import pytest

from app.config import Settings
from app.main import create_app, lifespan
from app.services.generation_worker import GenerationWorker
from app.services.deployment_worker import DeploymentWorker


def test_lifespan_starts_and_stops_both_workers_cleanly(monkeypatch) -> None:
    gen_started = threading.Event()
    gen_stopped = threading.Event()
    dep_started = threading.Event()
    dep_stopped = threading.Event()

    def fake_gen_run_forever(self, stop_event=None) -> None:
        gen_started.set()
        if stop_event:
            stop_event.wait(timeout=5.0)
        gen_stopped.set()

    def fake_dep_run_forever(self, stop_event=None) -> None:
        dep_started.set()
        if stop_event:
            stop_event.wait(timeout=5.0)
        dep_stopped.set()

    monkeypatch.setattr(GenerationWorker, "run_forever", fake_gen_run_forever)
    monkeypatch.setattr(DeploymentWorker, "run_forever", fake_dep_run_forever)

    test_settings = Settings(
        database_url="sqlite://",
        service_token="test-service-token-that-is-at-least-32-chars",
        start_workers=True,
    )
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    async def scenario() -> None:
        app = create_app()
        async with lifespan(app):
            assert gen_started.wait(timeout=2.0) is True
            assert dep_started.wait(timeout=2.0) is True

            gen_thread = getattr(app.state, "generation_worker_thread", None)
            dep_thread = getattr(app.state, "deployment_worker_thread", None)
            assert gen_thread is not None and gen_thread.is_alive()
            assert dep_thread is not None and dep_thread.is_alive()

        assert gen_stopped.wait(timeout=2.0) is True
        assert dep_stopped.wait(timeout=2.0) is True
        assert gen_thread.is_alive() is False
        assert dep_thread.is_alive() is False

    asyncio.run(scenario())


def test_lifespan_disabled_does_not_start_workers(monkeypatch) -> None:
    test_settings = Settings(
        database_url="sqlite://",
        service_token="test-service-token-that-is-at-least-32-chars",
        start_workers=False,
    )
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    async def scenario() -> None:
        app = create_app()
        async with lifespan(app):
            assert getattr(app.state, "generation_worker_thread", None) is None
            assert getattr(app.state, "deployment_worker_thread", None) is None

    asyncio.run(scenario())


def test_lifespan_prevents_duplicate_workers(monkeypatch) -> None:
    gen_starts = 0
    dep_starts = 0
    gate = threading.Event()

    def fake_gen(self, stop_event=None):
        nonlocal gen_starts
        gen_starts += 1
        gate.wait(timeout=5.0)

    def fake_dep(self, stop_event=None):
        nonlocal dep_starts
        dep_starts += 1
        gate.wait(timeout=5.0)

    monkeypatch.setattr(GenerationWorker, "run_forever", fake_gen)
    monkeypatch.setattr(DeploymentWorker, "run_forever", fake_dep)

    test_settings = Settings(
        database_url="sqlite://",
        service_token="test-service-token-that-is-at-least-32-chars",
        start_workers=True,
    )
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    async def scenario() -> None:
        app = create_app()
        async with lifespan(app):
            assert gen_starts == 1
            assert dep_starts == 1
            gen_thread = app.state.generation_worker_thread
            dep_thread = app.state.deployment_worker_thread

            # Redundant second lifespan call on running app must not start new threads
            async with lifespan(app):
                assert gen_starts == 1
                assert dep_starts == 1
                assert app.state.generation_worker_thread is gen_thread
                assert app.state.deployment_worker_thread is dep_thread

            gate.set()

    asyncio.run(scenario())


def test_http_requests_respond_without_blocking_while_workers_run(monkeypatch) -> None:
    monkeypatch.setattr(GenerationWorker, "run_forever", lambda self, stop_event=None: stop_event.wait(timeout=5.0) if stop_event else None)
    monkeypatch.setattr(DeploymentWorker, "run_forever", lambda self, stop_event=None: stop_event.wait(timeout=5.0) if stop_event else None)

    test_settings = Settings(
        database_url="sqlite://",
        service_token="test-service-token-that-is-at-least-32-chars",
        start_workers=True,
    )
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    async def scenario() -> None:
        app = create_app()
        async with lifespan(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                response = await client.get("/health")
                assert response.status_code == 200
                assert response.json() == {"estado": "ok"}

    asyncio.run(scenario())


def test_worker_run_forever_catches_unhandled_error_without_crashing(monkeypatch) -> None:
    stop_event = threading.Event()
    attempts = 0

    def failing_run_once(self, session):
        nonlocal attempts
        attempts += 1
        if attempts >= 2:
            stop_event.set()
        raise RuntimeError("Transient database glitch")

    monkeypatch.setattr(GenerationWorker, "run_once", failing_run_once)

    worker = GenerationWorker(
        settings=Settings(
            database_url="sqlite://",
            service_token="test-service-token-that-is-at-least-32-chars",
            worker_poll_interval_seconds=1,
        )
    )
    # Should loop, log error, wait, and terminate cleanly when stop_event is set
    worker.run_forever(stop_event=stop_event)
    assert attempts >= 2
