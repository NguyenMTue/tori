"""A stand-in for the Claude Messages API that streams scripted replies."""

import asyncio
import json
from typing import Any

import anthropic
import httpx2

from tori import assistant_ai

Block = str | tuple[str, dict[str, Any]]


def sse(blocks: list[Block]) -> str:
    payload: list[dict[str, Any]] = [
        {
            "type": "message_start",
            "message": {
                "id": "msg_mock",
                "type": "message",
                "role": "assistant",
                "model": assistant_ai.MODEL,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 2000, "output_tokens": 1},
            },
        }
    ]
    uses_tools = False
    for index, block in enumerate(blocks):
        start: dict[str, Any]
        if isinstance(block, str):
            start = {"type": "text", "text": ""}
            deltas = [
                {"type": "text_delta", "text": block[pos : pos + 7]}
                for pos in range(0, len(block), 7)
            ]
        else:
            uses_tools = True
            start = {
                "type": "tool_use",
                "id": f"toolu_{index}",
                "name": block[0],
                "input": {},
            }
            deltas = [
                {"type": "input_json_delta", "partial_json": json.dumps(block[1])}
            ]
        payload.append(
            {"type": "content_block_start", "index": index, "content_block": start}
        )
        payload.extend(
            {"type": "content_block_delta", "index": index, "delta": delta}
            for delta in deltas
        )
        payload.append({"type": "content_block_stop", "index": index})
    payload.extend(
        [
            {
                "type": "message_delta",
                "delta": {
                    "stop_reason": "tool_use" if uses_tools else "end_turn",
                    "stop_sequence": None,
                },
                "usage": {"output_tokens": 100},
            },
            {"type": "message_stop"},
        ]
    )
    return "".join(
        f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in payload
    )


class Server:
    def __init__(
        self, script: list[list[Block]], *, delay: float = 0, status: int = 200
    ) -> None:
        self.script, self.delay, self.status = script, delay, status
        self.requests: list[dict[str, Any]] = []

    async def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        await asyncio.sleep(self.delay)
        if self.status != 200:
            return httpx2.Response(
                self.status,
                json={
                    "type": "error",
                    "error": {"type": "overloaded_error", "message": "mock"},
                },
            )
        blocks = self.script[min(len(self.requests), len(self.script)) - 1]
        return httpx2.Response(
            200, headers={"content-type": "text/event-stream"}, text=sse(blocks)
        )

    def connect(self, key: str) -> anthropic.AsyncAnthropic:
        return anthropic.AsyncAnthropic(
            api_key=key,
            max_retries=0,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle)),
        )


def events_of(body: str) -> list[tuple[str, Any]]:
    parsed = []
    for event in body.split("\n\n"):
        lines = event.splitlines()
        if len(lines) >= 2 and lines[0].startswith("event: "):
            parsed.append((lines[0][7:], json.loads(lines[1][6:])))
    return parsed
