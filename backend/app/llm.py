"""Streaming clients for the language models.

Every client takes the same Prompt and yields the same events, so the rest of
the app doesn't care which company is answering.
"""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Protocol

import httpx2
from google import genai
from google.genai import errors as gemini_errors
from google.genai import types
from openai import AsyncOpenAI, DefaultAsyncHttpxClient, OpenAIError

from app.config import Settings, settings
from app.tools import tool_schemas

GROQ_URL = "https://api.groq.com/openai/v1"

# How long an unused connection stays open. The normal 5 seconds is often over
# before the guest asks the next thing, and a new connection takes up to a second.
KEEP_OPEN_SECONDS = 60

# Gemini signs its own tool calls and refuses unsigned ones. This value, from
# Google's documentation, is for calls that another model made.
UNSIGNED_CALL = b"skip_thought_signature_validator"

# Unusual spaces and hyphens that some models write. They look normal, but
# would break a confirmation code that a guest copies.
PLAIN_CHARACTERS = str.maketrans({"\u202f": " ", "\u00a0": " ", "\u2011": "-", "\u2010": "-"})


class LLMError(Exception):
    """The model could not answer. Never contains what the guest said."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    signature: bytes | None = None  # only Gemini uses this


@dataclass(frozen=True)
class ToolRound:
    """What the model asked for, and what the tools answered."""

    text: str
    calls: list[ToolCall]
    results: list[dict[str, Any]]


@dataclass(frozen=True)
class Prompt:
    system: str
    user: str
    max_tokens: int
    rounds: list[ToolRound] = field(default_factory=list)
    allow_tools: bool = True


class LLM(Protocol):
    provider: str
    model: str

    def stream(self, prompt: Prompt) -> AsyncIterator[str | ToolCall]:
        """Yields pieces of the answer, then any tool calls."""


class GeminiLLM:
    provider = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        # We switch to another provider instead of trying the same one again
        options = types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
        self.client = genai.Client(api_key=api_key, http_options=options).aio

    def _contents(self, prompt: Prompt) -> list[types.Content]:
        contents = [types.Content(role="user", parts=[types.Part(text=prompt.user)])]
        for done in prompt.rounds:
            asked = [types.Part(text=done.text)] if done.text else []
            for call in done.calls:
                asked.append(
                    types.Part(
                        function_call=types.FunctionCall(
                            id=call.id, name=call.name, args=call.arguments
                        ),
                        thought_signature=call.signature or UNSIGNED_CALL,
                    )
                )
            answers = [
                types.Part(
                    function_response=types.FunctionResponse(
                        id=call.id, name=call.name, response=result
                    )
                )
                for call, result in zip(done.calls, done.results, strict=True)
            ]
            contents.append(types.Content(role="model", parts=asked))
            contents.append(types.Content(role="user", parts=answers))
        return contents

    def _config(self, prompt: Prompt) -> types.GenerateContentConfig:
        functions = [
            types.FunctionDeclaration(
                name=tool["name"],
                description=tool["description"],
                parameters_json_schema=tool["parameters"],
            )
            for tool in tool_schemas()
        ]
        mode = "AUTO" if prompt.allow_tools else "NONE"
        return types.GenerateContentConfig(
            system_instruction=prompt.system,
            max_output_tokens=prompt.max_tokens,
            tools=[types.Tool(function_declarations=functions)],
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode=mode)
            ),
            # We run the tools ourselves, so that our safety rules apply
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        )

    async def stream(self, prompt: Prompt) -> AsyncIterator[str | ToolCall]:
        calls: list[ToolCall] = []
        try:
            chunks = await self.client.models.generate_content_stream(
                model=self.model, contents=self._contents(prompt), config=self._config(prompt)
            )
            async for chunk in chunks:
                candidate = chunk.candidates[0] if chunk.candidates else None
                parts = candidate.content.parts if candidate and candidate.content else None
                for part in parts or []:
                    if part.thought:  # the model's private reasoning
                        continue
                    if part.function_call:
                        call = part.function_call
                        calls.append(
                            ToolCall(
                                id=call.id or f"call-{len(calls)}",
                                name=call.name or "",
                                arguments=call.args or {},
                                signature=part.thought_signature,
                            )
                        )
                    elif part.text:
                        yield part.text.translate(PLAIN_CHARACTERS)
        except gemini_errors.APIError as error:
            raise LLMError(f"status {error.code}") from None
        except (httpx2.HTTPError, gemini_errors.UnknownApiResponseError) as error:
            raise LLMError(type(error).__name__) from None
        for call in calls:
            yield call


class OpenAICompatibleLLM:
    """OpenAI, and other companies that copy its API, such as Groq."""

    def __init__(
        self,
        provider: str,
        api_key: str,
        model: str,
        base_url: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        self.options = options or {}
        limits = httpx2.Limits(keepalive_expiry=KEEP_OPEN_SECONDS)
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            max_retries=0,
            http_client=DefaultAsyncHttpxClient(limits=limits),
        )

    def _messages(self, prompt: Prompt) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": prompt.system},
            {"role": "user", "content": prompt.user},
        ]
        for done in prompt.rounds:
            calls = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
                }
                for call in done.calls
            ]
            messages.append({"role": "assistant", "content": done.text or None, "tool_calls": calls})
            for call, result in zip(done.calls, done.results, strict=True):
                content = json.dumps(result, ensure_ascii=False)
                messages.append({"role": "tool", "tool_call_id": call.id, "content": content})
        return messages

    async def stream(self, prompt: Prompt) -> AsyncIterator[str | ToolCall]:
        # A tool call arrives in pieces: first its name, then its arguments
        pieces: dict[int, dict[str, str]] = {}
        try:
            chunks = await self.client.chat.completions.create(
                model=self.model,
                messages=self._messages(prompt),
                tools=[{"type": "function", "function": tool} for tool in tool_schemas()],
                tool_choice="auto" if prompt.allow_tools else "none",
                max_completion_tokens=prompt.max_tokens,
                stream=True,
                **self.options,
            )
            async with chunks:
                async for chunk in chunks:
                    if not chunk.choices:
                        continue
                    # Reasoning arrives in a separate field, which we never read
                    delta = chunk.choices[0].delta
                    if delta.content:
                        yield delta.content.translate(PLAIN_CHARACTERS)
                    for piece in delta.tool_calls or []:
                        call = pieces.setdefault(piece.index, {"id": "", "name": "", "arguments": ""})
                        call["id"] += piece.id or ""
                        if piece.function:
                            call["name"] += piece.function.name or ""
                            call["arguments"] += piece.function.arguments or ""
        except OpenAIError as error:
            status = getattr(error, "status_code", None)
            raise LLMError(f"status {status}" if status else type(error).__name__) from None
        except httpx2.HTTPError as error:
            raise LLMError(type(error).__name__) from None
        for index, call in sorted(pieces.items()):
            yield ToolCall(
                id=call["id"] or f"call-{index}",
                name=call["name"],
                arguments=read_arguments(call["arguments"]),
            )


def read_arguments(text: str) -> dict[str, Any]:
    """Broken arguments become {}, and the tool then says what is missing."""
    try:
        arguments = json.loads(text.translate(PLAIN_CHARACTERS) or "{}")
    except json.JSONDecodeError:
        return {}
    return arguments if isinstance(arguments, dict) else {}


def build_llms(config: Settings) -> dict[str, LLM]:
    """One client for each provider that has a key."""
    llms: dict[str, LLM] = {}
    if key := config.gemini_api_key.get_secret_value():
        llms["gemini"] = GeminiLLM(key, config.gemini_model)
    if key := config.groq_api_key.get_secret_value():
        options = {"reasoning_effort": "low", "extra_body": {"include_reasoning": False}}
        llms["groq"] = OpenAICompatibleLLM("groq", key, config.groq_model, GROQ_URL, options)
    if (key := config.openai_api_key.get_secret_value()) and config.openai_model:
        llms["openai"] = OpenAICompatibleLLM("openai", key, config.openai_model)
    return llms


@lru_cache
def get_llms() -> dict[str, LLM]:
    """The clients are shared, so their connections stay open between turns."""
    return build_llms(settings)
