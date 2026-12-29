from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace

import httpx
import pytest
from fastapi.sse import ServerSentEvent
from fastapi.testclient import TestClient
from starlette.requests import Request

from tori import assistant_ai
from tori.main import app


def test_limits_chat_before_admission() -> None:
    def unexpected() -> None:
        raise AssertionError("chat admission must not see an oversized body")

    app.dependency_overrides[assistant_ai.start_turn] = unexpected
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/chat/stream",
                content=b" " * (32 * 1024 + 1),
                headers={"origin": "http://localhost:5173"},
            )
        assert response.status_code == 413
    finally:
        del app.dependency_overrides[assistant_ai.start_turn]


@pytest.fixture
def synthetic_chat(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[object]]:
    answered: list[object] = []

    async def answer(turn: object) -> AsyncIterator[ServerSentEvent]:
        answered.append(turn)
        yield ServerSentEvent(event="text", data="Synthetic answer.")
        yield ServerSentEvent(event="done", data={"mode": "model"})

    def synthetic(request: Request, data: assistant_ai.ChatMessage) -> SimpleNamespace:
        return SimpleNamespace(request=request)

    monkeypatch.setattr(assistant_ai, "conversation", answer)
    app.dependency_overrides[assistant_ai.start_turn] = synthetic
    try:
        yield answered
    finally:
        del app.dependency_overrides[assistant_ai.start_turn]


@pytest.mark.parametrize("runtime", [None, "on"])
def test_runtime_unavailable_keeps_chat(
    monkeypatch: pytest.MonkeyPatch, synthetic_chat: list[object], runtime: str | None
) -> None:
    attempted: list[httpx.Request] = []

    def unavailable(request: httpx.Request) -> httpx.Response:
        attempted.append(request)
        return httpx.Response(503)

    client_factory = httpx.AsyncClient
    monkeypatch.setattr(
        assistant_ai.httpx,
        "AsyncClient",
        lambda **kwargs: client_factory(
            transport=httpx.MockTransport(unavailable), **kwargs
        ),
    )
    if runtime is None:
        monkeypatch.delenv("TORI_CHAT_RUNTIME", raising=False)
    else:
        monkeypatch.setenv("TORI_CHAT_RUNTIME", runtime)
    with TestClient(app) as client:
        response = client.post(
            "/api/chat/stream",
            json={"message": "Synthetic question.", "locale": "en"},
            headers={"origin": "http://localhost:5173"},
        )
    assert 'event: text\ndata: "Synthetic answer."' in response.text.replace(
        "\r\n", "\n"
    )
    assert response.status_code == 200
    assert len(synthetic_chat) == 1
    assert len(attempted) == (runtime == "on")
    assert all(b"Synthetic question" not in request.content for request in attempted)


@pytest.mark.parametrize("by_visitor", [True, False])
def test_runtime_admission_rejects_full_slots(
    monkeypatch: pytest.MonkeyPatch, synthetic_chat: list[object], by_visitor: bool
) -> None:
    monkeypatch.setenv("TORI_CHAT_RUNTIME", "on")
    occupied = {
        str(index): assistant_ai.RuntimeRun(
            "testclient" if by_visitor else f"192.0.2.{index}"
        )
        for index in range(1 if by_visitor else assistant_ai.RUNTIME_SLOTS)
    }
    monkeypatch.setattr(assistant_ai, "runtime_runs", occupied)
    with TestClient(app) as client:
        response = client.post(
            "/api/chat/stream",
            json={"message": "Synthetic question.", "locale": "en"},
            headers={"origin": "http://localhost:5173"},
        )
    assert '"code":"too_many"' in response.text.replace(" ", "")
    assert "event: done" in response.text
    assert not synthetic_chat


def test_runtime_interruption_continues_the_same_turn(
    monkeypatch: pytest.MonkeyPatch, synthetic_chat: list[object]
) -> None:
    monkeypatch.setenv("TORI_CHAT_RUNTIME", "on")

    class Interrupted(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            (run,) = assistant_ai.runtime_runs.values()
            await run.ready.wait()
            yield b'data: {"type":"CUSTOM","name":"text","value":{"number":1}}\n\n'
            raise httpx.ReadError("synthetic interruption")

    client_factory = httpx.AsyncClient
    monkeypatch.setattr(
        assistant_ai.httpx,
        "AsyncClient",
        lambda **kwargs: client_factory(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, stream=Interrupted())
            ),
            **kwargs,
        ),
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/chat/stream",
            json={"message": "Synthetic question.", "locale": "en"},
            headers={"origin": "http://localhost:5173"},
        )
    assert response.status_code == 200
    assert response.text.count('"Synthetic answer."') == 1
    assert "event: done" in response.text
    assert len(synthetic_chat) == 1
    assert not assistant_ai.runtime_runs
