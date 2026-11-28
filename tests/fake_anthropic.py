"""A scriptable stand-in for `anthropic.AsyncAnthropic` — for the chat tests.

It implements exactly the surface the chat engine uses:

    async with client.messages.stream(**kwargs) as stream:
        async for event in stream: ...          # content_block_delta / text_delta
        final = await stream.get_final_message()  # .content, .stop_reason, .usage
    stream.current_message_snapshot.usage          # after a Stop

Script it with a list of responses (one per API call, in order) or with a
callable `(call_kwargs, call_index) -> response`:

    fake = FakeAnthropic([
        reply(tool("search_parts", {"query": "BC547"})),
        reply(text("Leży w A/A1 [[part:126]].", chunks=3), usage=usage(input=900, output=40)),
    ])
    app.state.chat_client = fake.factory()      # api_key -> client

`fake.calls` holds a deep copy of every call's kwargs (model, system, tools,
messages, thinking…); `fake.keys` the API keys the factory was given.
A response may also be `error(exc)` — raised when the call is made, the way
the SDK raises — and `delay=` (seconds per streamed chunk) lets a test press
Stop half-way or a browser test watch the text arrive.
"""

from __future__ import annotations

import asyncio
import copy
import itertools
from collections.abc import Callable
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

_ids = itertools.count(1)


@dataclass
class Text:
    text: str
    chunks: int = 1


@dataclass
class Tool:
    name: str
    input: dict[str, Any]
    id: str = ""


@dataclass
class Thinking:
    thinking: str = "…"
    signature: str = "sig"


@dataclass
class Response:
    parts: list[Any]
    usage: dict[str, int] = field(default_factory=dict)
    delay: float = 0.0
    stop_reason: str | None = None


@dataclass
class Error:
    exc: BaseException


def text(value: str, chunks: int = 1) -> Text:
    return Text(value, max(1, chunks))


def tool(name: str, input: dict[str, Any] | None = None, id: str = "") -> Tool:
    return Tool(name, dict(input or {}), id)


def thinking(value: str = "…") -> Thinking:
    return Thinking(value)


def usage(input: int = 100, output: int = 20, cache_read: int = 0, cache_write: int = 0) -> dict[str, int]:
    return {"input_tokens": input, "output_tokens": output,
            "cache_read_input_tokens": cache_read, "cache_creation_input_tokens": cache_write}


_usage = usage


def reply(*parts: Any, usage: dict[str, int] | None = None, delay: float = 0.0,
          stop_reason: str | None = None) -> Response:
    """One API response made of text / tool / thinking parts, in order. A bare
    string is a text part."""
    clean = [Text(p) if isinstance(p, str) else p for p in parts]
    return Response(clean, dict(usage or _usage()), delay, stop_reason)


def error(exc: BaseException) -> Error:
    return Error(exc)


# --- SDK exceptions without a network -------------------------------------------------


def _response(status: int) -> Any:
    import httpx2

    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return httpx2.Response(status, request=request)


def auth_error() -> BaseException:
    import anthropic

    return anthropic.AuthenticationError("invalid x-api-key", response=_response(401), body=None)


def rate_error() -> BaseException:
    import anthropic

    return anthropic.RateLimitError("rate limited", response=_response(429), body=None)


def overloaded_error() -> BaseException:
    import anthropic

    return anthropic.APIStatusError("Overloaded", response=_response(529), body=None)


def bad_request(message: str = "bad request") -> BaseException:
    import anthropic

    return anthropic.BadRequestError(message, response=_response(400), body=None)


def connection_error() -> BaseException:
    import anthropic
    import httpx2

    return anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))


# --- the client ---------------------------------------------------------------------------


def _ns(**kw: Any) -> SimpleNamespace:
    return SimpleNamespace(**kw)


class _Stream:
    def __init__(self, response: Response) -> None:
        self.response = response
        self.blocks: list[Any] = []
        for part in response.parts:
            if isinstance(part, Text):
                self.blocks.append(_ns(type="text", text=part.text, citations=None))
            elif isinstance(part, Tool):
                self.blocks.append(_ns(type="tool_use", id=part.id or f"toolu_{next(_ids):04d}",
                                       name=part.name, input=dict(part.input)))
            elif isinstance(part, Thinking):
                self.blocks.append(_ns(type="thinking", thinking=part.thinking, signature=part.signature))
            else:
                raise TypeError(f"unknown scripted part {part!r}")
        self.usage = dict(response.usage)
        self.emitted_output = 0
        stop = response.stop_reason or (
            "tool_use" if any(b.type == "tool_use" for b in self.blocks) else "end_turn")
        self.final = _ns(id=f"msg_{next(_ids):04d}", type="message", role="assistant",
                         content=self.blocks, stop_reason=stop, usage=_ns(**self.usage))

    @property
    def current_message_snapshot(self) -> Any:
        # Like the SDK: input known from message_start, output counted so far.
        partial = dict(self.usage, output_tokens=self.emitted_output)
        return _ns(usage=_ns(**partial), content=self.blocks)

    async def _events(self):
        yield _ns(type="message_start", message=_ns(usage=_ns(**self.usage)))
        for index, (part, block) in enumerate(zip(self.response.parts, self.blocks, strict=True)):
            yield _ns(type="content_block_start", index=index, content_block=block)
            if isinstance(part, Text):
                size = max(1, -(-len(part.text) // part.chunks))
                for start in range(0, len(part.text), size):
                    if self.response.delay:
                        await asyncio.sleep(self.response.delay)
                    self.emitted_output += 1
                    yield _ns(type="content_block_delta", index=index,
                              delta=_ns(type="text_delta", text=part.text[start:start + size]))
            elif isinstance(part, Tool):
                yield _ns(type="content_block_delta", index=index,
                          delta=_ns(type="input_json_delta", partial_json="{}"))
            elif isinstance(part, Thinking):
                yield _ns(type="content_block_delta", index=index,
                          delta=_ns(type="thinking_delta", thinking=part.thinking))
            yield _ns(type="content_block_stop", index=index)
        yield _ns(type="message_delta", delta=_ns(stop_reason=self.final.stop_reason),
                  usage=_ns(output_tokens=self.usage.get("output_tokens", 0)))
        yield _ns(type="message_stop")

    def __aiter__(self):
        return self._events()

    async def get_final_message(self) -> Any:
        return self.final


class _StreamManager:
    def __init__(self, fake: FakeAnthropic, kwargs: dict[str, Any]) -> None:
        self.fake = fake
        self.kwargs = kwargs

    async def __aenter__(self) -> _Stream:
        index = len(self.fake.calls)
        self.fake.calls.append(copy.deepcopy(self.kwargs))
        response = self.fake.next_response(self.kwargs, index)
        if isinstance(response, Error):
            raise response.exc
        if isinstance(response, (Text, Tool, str)):
            response = reply(response)
        self.fake.streams.append(_Stream(response))
        return self.fake.streams[-1]

    async def __aexit__(self, *exc: Any) -> bool:
        self.fake.closed += 1
        return False


class _Messages:
    def __init__(self, fake: FakeAnthropic) -> None:
        self.fake = fake

    def stream(self, **kwargs: Any) -> _StreamManager:
        return _StreamManager(self.fake, kwargs)

    async def create(self, **kwargs: Any) -> Any:
        """The non-streaming call the hub's job runner uses (`assistant_api`):
        the same script, the final message at once."""
        index = len(self.fake.calls)
        self.fake.calls.append(copy.deepcopy(kwargs))
        response = self.fake.next_response(kwargs, index)
        if isinstance(response, Error):
            raise response.exc
        if isinstance(response, (Text, Tool, str)):
            response = reply(response)
        return _Stream(response).final


class FakeAnthropic:
    def __init__(self, script: list[Any] | Callable[[dict[str, Any], int], Any] | None = None) -> None:
        self.script = script if script is not None else []
        self.calls: list[dict[str, Any]] = []
        self.streams: list[_Stream] = []
        self.keys: list[str] = []
        self.closed = 0
        self.messages = _Messages(self)

    def next_response(self, kwargs: dict[str, Any], index: int) -> Any:
        if callable(self.script):
            return self.script(kwargs, index)
        if index >= len(self.script):
            raise AssertionError(f"FakeAnthropic: no scripted response for call {index + 1}")
        return self.script[index]

    def factory(self) -> Callable[[str], FakeAnthropic]:
        """What `app.state.chat_client` expects: `api_key -> client`."""

        def make(api_key: str) -> FakeAnthropic:
            self.keys.append(api_key)
            return self

        return make

    # Helpers for assertions.
    @property
    def models(self) -> list[str]:
        return [c["model"] for c in self.calls]
