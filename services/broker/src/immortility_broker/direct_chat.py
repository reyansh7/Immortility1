"""Tool-free chat goes straight to the admitted provider. Hermes stays the tool runtime."""

import json
from typing import Any, AsyncIterator

import httpx

from .config import Settings
from .contracts import BrokerError
from .context_compiler import compiled_system
from .ledger import (
    estimate_input_tokens,
    fit_prompt,
    local_input_reservation,
    prompt_byte_components,
)
from .providers import LOCAL_CONTEXT_TOKENS, ModelOffer, compatible_request


def chat_plan(
    offer: ModelOffer, content: str, history: list[dict[str, str]]
) -> tuple[list[dict[str, Any]], int]:
    local = offer.provider == "local"
    original_limit = (LOCAL_CONTEXT_TOKENS - 500 - 256) * 8 // 3 if local else 12000
    messages = fit_prompt(
        [
            {
                "role": "system",
                "content": compiled_system(offer.provider, offer.model_id, content),
            },
            *history,
            {"role": "user", "content": content},
        ],
        [],
        original_limit,
    )
    components = prompt_byte_components({"messages": messages})
    estimate = local_input_reservation(components) if local else estimate_input_tokens(components)
    return messages, max(1200, estimate)


class DirectChat:
    def __init__(self, settings: Settings, offer: ModelOffer):
        self.settings = settings
        self.offer = offer
        self.usage: dict[str, Any] | None = None
        self.stopped = False
        self.spawn_ms = 0.0
        self.ready_ms = 0.0

    async def stop(self) -> None:
        self.stopped = True

    async def run(
        self, content: str, history: list[dict[str, str]], role: str | None = None
    ) -> AsyncIterator[str]:
        del role
        messages, _ = chat_plan(self.offer, content, history)
        payload = {
            "messages": messages,
            "stream": True,
            "max_tokens": 500,
            "stream_options": {"include_usage": True},
        }
        completed = truncated = False
        # The local model is loopback only; a proxy variable must never carry its prompts.
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, read=40.0), trust_env=self.offer.provider != "local"
        ) as client:
            request = compatible_request(client, self.settings, self.offer, payload)
            response = await client.send(request, stream=True)
            try:
                if response.status_code != 200:
                    code = "quota_exhausted" if response.status_code == 429 else "provider_rejected"
                    message = (
                        "Free quota exhausted. Retry later; no paid fallback attempted."
                        if response.status_code == 429
                        else "Provider rejected the request. No paid fallback attempted."
                    )
                    raise BrokerError(code, message, 503)
                async for line in response.aiter_lines():
                    if self.stopped:
                        break
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        completed = True
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    usage = chunk.get("usage")
                    if isinstance(usage, dict):
                        self.usage = usage
                    if chunk.get("error"):
                        raise BrokerError(
                            "provider_stream_failed",
                            "Provider interrupted the response. No fallback attempted.",
                            503,
                        )
                    for choice in chunk.get("choices") or []:
                        if not isinstance(choice, dict):
                            continue
                        truncated = truncated or choice.get("finish_reason") == "length"
                        delta = choice.get("delta") or {}
                        text = delta.get("content")
                        if isinstance(text, str) and text:
                            yield text
            finally:
                await response.aclose()
        if self.stopped:
            return
        if not completed:
            raise BrokerError(
                "provider_stream_failed",
                "Provider completion marker was missing. The reply may be incomplete.",
                503,
            )
        if truncated:
            raise BrokerError(
                "output_limit",
                "The reply reached its length limit and is incomplete. Ask for the rest.",
                503,
            )
