"""The real SDKs, answered by a fake server instead of the internet."""

import asyncio
import json

import httpx2
import pytest
from google import genai
from google.genai import types

from app import llm as llm_module
from app.config import Settings
from app.llm import (
    UNSIGNED_CALL,
    GeminiLLM,
    LLMError,
    OpenAICompatibleLLM,
    Prompt,
    ToolCall,
    ToolRound,
    build_llms,
    read_arguments,
)

PROMPT = Prompt(system="You are Aria.", user="Hi", max_tokens=300)


def fake_server(chunks, status=200):
    """Streams the chunks, and keeps every request it receives."""
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        if status != 200:
            return httpx2.Response(status, json={"error": {"code": status, "message": "Hi secret"}})
        body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks)
        return httpx2.Response(200, text=body, headers={"Content-Type": "text/event-stream"})

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handle)), requests


def groq(chunks, status=200):
    llm = OpenAICompatibleLLM("groq", "key", "model", "http://groq.test/v1", {"reasoning_effort": "low"})
    http, requests = fake_server(chunks, status)
    llm.client = llm.client.with_options(http_client=http)
    return llm, requests


def gemini(chunks, status=200):
    llm = GeminiLLM("key", "model")
    http, requests = fake_server(chunks, status)
    options = types.HttpOptions(httpx_async_client=http)
    llm.client = genai.Client(api_key="key", http_options=options).aio
    return llm, requests


def groq_chunk(**delta):
    return {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "m",
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}


def gemini_chunk(*parts):
    return {"candidates": [{"content": {"role": "model", "parts": list(parts)}}]}


async def collect(llm, prompt=PROMPT):
    return [event async for event in llm.stream(prompt)]


async def test_groq_streams_text_without_its_reasoning():
    llm, [*_] = groq([groq_chunk(reasoning="The guest is greeting me"), groq_chunk(content="Hel"), groq_chunk(content="lo")])

    assert await collect(llm) == ["Hel", "lo"]


async def test_gemini_streams_text_without_its_reasoning():
    llm, _ = gemini([gemini_chunk({"text": "The guest is greeting me", "thought": True}), gemini_chunk({"text": "Hello"})])

    assert await collect(llm) == ["Hello"]


async def test_groq_tool_call_is_put_together_from_pieces():
    def piece(**function):
        return groq_chunk(tool_calls=[{"index": 0, "function": function}])

    first = groq_chunk(tool_calls=[{"index": 0, "id": "a1", "type": "function",
                                    "function": {"name": "search_hotel_info", "arguments": ""}}])
    llm, _ = groq([first, piece(arguments='{"query": '), piece(arguments='"spa"}')])

    assert await collect(llm) == [ToolCall("a1", "search_hotel_info", {"query": "spa"})]


async def test_gemini_tool_call_keeps_its_signature():
    part = {"functionCall": {"id": "a1", "name": "search_hotel_info", "args": {"query": "spa"}},
            "thoughtSignature": "c2lnbmVk"}
    llm, _ = gemini([gemini_chunk(part)])

    assert await collect(llm) == [ToolCall("a1", "search_hotel_info", {"query": "spa"}, b"signed")]


ROUND = ToolRound("", [ToolCall("a1", "lookup_booking", {"phone_last4": "3210"})], [{"error": "No"}])


async def test_groq_request():
    llm, requests = groq([groq_chunk(content="Ok")])
    await collect(llm, Prompt("You are Aria.", "Hi", 300, [ROUND], allow_tools=False))

    [request] = requests
    assert request["reasoning_effort"] == "low"
    assert request["max_completion_tokens"] == 300
    assert request["tool_choice"] == "none"
    assert len(request["tools"]) == 6
    assert [message["role"] for message in request["messages"]] == ["system", "user", "assistant", "tool"]
    assert request["messages"][3] == {"role": "tool", "tool_call_id": "a1", "content": '{"error": "No"}'}


async def test_gemini_request():
    llm, requests = gemini([gemini_chunk({"text": "Ok"})])
    signed = ToolRound("", [ToolCall("a2", "lookup_booking", {}, b"signed")], [{"error": "No"}])
    await collect(llm, Prompt("You are Aria.", "Hi", 300, [ROUND, signed], allow_tools=False))

    [request] = requests
    assert request["generationConfig"]["maxOutputTokens"] == 300
    assert request["generationConfig"]["thinkingConfig"] == {"thinking_level": "LOW"}
    assert request["toolConfig"]["functionCallingConfig"]["mode"] == "NONE"
    assert len(request["tools"][0]["functionDeclarations"]) == 6

    contents = [types.Content.model_validate(content) for content in request["contents"]]
    assert [content.role for content in contents] == ["user", "model", "user", "model", "user"]
    assert contents[1].parts[0].thought_signature == UNSIGNED_CALL
    assert contents[3].parts[0].thought_signature == b"signed"
    assert contents[2].parts[0].function_response.response == {"error": "No"}


@pytest.mark.parametrize("make", [groq, gemini])
@pytest.mark.parametrize("status", [400, 401, 429, 500])
async def test_errors_never_repeat_what_the_guest_said(make, status):
    llm, requests = make([], status)
    with pytest.raises(LLMError) as error:
        await collect(llm)

    assert str(error.value) == f"status {status}"
    assert len(requests) == 1  # no hidden second try


@pytest.mark.parametrize("make", [groq, gemini])
async def test_lost_connection_is_an_llm_error(make):
    def broken(request):
        raise httpx2.ConnectError("no internet")

    llm, _ = make([])
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(broken))
    if make is groq:
        llm.client = llm.client.with_options(http_client=http)
    else:
        options = types.HttpOptions(httpx_async_client=http)
        llm.client = genai.Client(api_key="key", http_options=options).aio

    with pytest.raises(LLMError):
        await collect(llm)


@pytest.mark.parametrize(("keep_open", "connections"), [(60, 1), (0.05, 2)])
async def test_the_connection_stays_open_between_answers(monkeypatch, keep_open, connections):
    monkeypatch.setattr(llm_module, "KEEP_OPEN_SECONDS", keep_open)
    opened = 0

    async def serve(reader, writer):
        nonlocal opened
        opened += 1
        while head := await reader.readuntil(b"\r\n\r\n"):
            length = next(
                int(line.split(b":")[1])
                for line in head.lower().split(b"\r\n")
                if line.startswith(b"content-length:")
            )
            await reader.readexactly(length)
            body = b'data: {"choices": [{"index": 0, "delta": {"content": "Hi"}}]}\n\ndata: [DONE]\n\n'
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                b"Content-Length: %d\r\n\r\n%s" % (len(body), body)
            )

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    model = llm_module.OpenAICompatibleLLM("groq", "key", "model", f"http://127.0.0.1:{port}")
    try:
        for _ in range(2):
            assert await collect(model) == ["Hi"]
            await asyncio.sleep(0.1)
    finally:
        await model.client.close()
        server.close()
    assert opened == connections


async def test_unusual_hyphens_become_plain():
    llm, _ = groq([groq_chunk(content="HLV\u20117K2MQ for\u202f₹500")])

    assert await collect(llm) == ["HLV-7K2MQ for ₹500"]


@pytest.mark.parametrize("text", ["", "{broken", "[1]", "null"])
def test_broken_arguments_become_empty(text):
    assert read_arguments(text) == {}


def test_only_providers_with_a_key_are_used():
    keys = {"gemini_api_key": "", "groq_api_key": "", "openai_api_key": "", "openai_model": ""}

    assert build_llms(Settings(**keys)) == {}
    assert list(build_llms(Settings(**keys | {"groq_api_key": "k"}))) == ["groq"]
    assert build_llms(Settings(**keys | {"openai_api_key": "k"})) == {}
    everything = {"gemini_api_key": "k", "groq_api_key": "k", "openai_api_key": "k", "openai_model": "m"}
    assert list(build_llms(Settings(**everything))) == ["gemini", "groq", "openai"]
    assert "secret" not in repr(Settings(**keys | {"groq_api_key": "secret"}))
