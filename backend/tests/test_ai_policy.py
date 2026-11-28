"""Local-only runtime policy: stage policy, local/LAN filtering, disabled user gate, usage log."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date
from typing import Any
from uuid import uuid4

import httpx
import pytest

from app.config import Settings
from app.model_registry.profiles import OperatingMode, PrivacyZone
from app.model_registry.runtime import EndpointPolicy, RegistryRuntime
from app.schemas import EvidenceRef
from app.workflow.ai_selection import ConfiguredSelection

_EXTERNAL_HOST = "api.example.test"


class _Transaction:
    async def __aenter__(self) -> _Transaction:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None


class _Connection:
    def __init__(
        self,
        profiles: dict[str, dict[str, Any]],
        route: dict[str, Any],
        *,
        policy: dict[str, Any] | None = None,
        disabled: bool = False,
        evidence_allowed: bool = True,
    ) -> None:
        self.profiles = profiles
        self.route = route
        self.policy = policy
        self.disabled = disabled
        self.evidence_allowed = evidence_allowed
        self.usage: list[tuple[Any, ...]] = []

    def transaction(self) -> _Transaction:
        return _Transaction()

    async def execute(self, query: str, *args: Any) -> str:
        if "INSERT INTO ai_usage_events" in query:
            self.usage.append(args)
        return "OK"

    async def fetchrow(self, query: str, *args: Any) -> dict[str, Any] | None:
        lowered = query.lower()
        if "from users" in lowered and "disabled_at" in lowered:
            return {"disabled_at": object() if self.disabled else None}
        if "from stage_policies" in lowered:
            return self.policy
        if "from stage_routes" in lowered:
            return self.route
        if "from model_profiles" in lowered:
            return self.profiles.get(str(args[0]))
        return None

    async def fetchval(self, query: str, *args: Any) -> Any:
        if "registry evidence gate" in query:
            return self.evidence_allowed
        return None


class _Pool:
    def __init__(self, connection: _Connection) -> None:
        self.connection = connection

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[_Connection]:
        yield self.connection


def _profile(
    key: str, *, endpoint: str = "http://127.0.0.1:11434/v1", health: str = "ready", **extra: Any
) -> dict[str, Any]:
    return {
        "profile_key": key,
        "adapter": "openai_compatible",
        "endpoint": endpoint,
        "model_id": f"{key}-model",
        "capabilities": ["answer"],
        "privacy_zone": PrivacyZone.INTERNAL.value,
        "revision": "r1",
        "fallback": [],
        "params": {},
        "provider_approved": True,
        "health": health,
        **extra,
    }


def _reply(content: str, *, usage: bool = False) -> dict[str, Any]:
    body: dict[str, Any] = {"choices": [{"message": {"content": content}}]}
    if usage:
        body["usage"] = {"prompt_tokens": 1000, "completion_tokens": 100}
    return body


def _transport(
    answer: Callable[[httpx.Request], dict[str, Any]],
) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    sent: list[httpx.Request] = []

    def dispatch(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json=answer(request), request=request)

    return httpx.MockTransport(dispatch), sent


def _runtime(connection: _Connection, transport: httpx.MockTransport) -> RegistryRuntime:
    return RegistryRuntime(
        _Pool(connection),
        OperatingMode.LOCAL,
        attempt_limit=2,
        policy=EndpointPolicy(timeout_seconds=5),
        transport=transport,
    )


def _accept_ev1(raw: str) -> bool:
    return json.loads(raw)["evidence_ids"] == ["ev_1"]


async def _select(runtime: RegistryRuntime, **kwargs: Any) -> Any:
    return await runtime.generate_selection(
        [{"role": "user", "content": "chọn căn cứ"}],
        principal_id=uuid4(),
        document_ids=[uuid4()],
        accept=_accept_ev1,
        **kwargs,
    )


def test_settings_validate_runtime_rejects_api_operating_mode() -> None:
    base = Settings.from_env()
    local_settings = base.__class__(**{**base.__dict__, "operating_mode": "LOCAL"})
    local_settings.validate_runtime()

    api_settings = base.__class__(**{**base.__dict__, "operating_mode": "API"})
    with pytest.raises(ValueError, match="AI_OPERATING_MODE must be LOCAL"):
        api_settings.validate_runtime()


@pytest.mark.asyncio
async def test_external_profile_in_route_is_skipped_for_local_fallback() -> None:
    connection = _Connection(
        {
            "external": _profile("external", endpoint=f"https://{_EXTERNAL_HOST}/v1"),
            "local": _profile("local"),
        },
        {"profile_key": "external", "fallback": ["local"]},
    )
    transport, sent = _transport(lambda _req: _reply('{"evidence_ids":["ev_1"]}'))

    outcome = await _select(_runtime(connection, transport))

    assert json.loads(outcome.content or "{}") == {"evidence_ids": ["ev_1"]}
    assert [request.url.host for request in sent] == ["127.0.0.1"]


@pytest.mark.asyncio
async def test_unapproved_or_unlisted_lan_profile_never_calls_model() -> None:
    connection = _Connection(
        {"local": _profile("local", provider_approved=False)},
        {"profile_key": "local", "fallback": []},
    )
    transport, sent = _transport(lambda _req: _reply('{"evidence_ids":["ev_1"]}'))

    outcome = await _select(_runtime(connection, transport))

    assert outcome.content is None
    assert sent == []


@pytest.mark.asyncio
async def test_usage_event_records_tokens_and_duration_without_content() -> None:
    connection = _Connection({"local": _profile("local")}, {"profile_key": "local", "fallback": []})
    transport, _ = _transport(lambda _request: _reply('{"evidence_ids":["ev_1"]}', usage=True))

    await _select(_runtime(connection, transport))

    (row,) = connection.usage
    mode, stage, profile_key, _principal, outcome, tokens_in, tokens_out, duration_ms = row
    assert (mode, stage, profile_key, outcome) == ("LOCAL", "answer", "local", "ok")
    assert (tokens_in, tokens_out) == (1000, 100)
    assert isinstance(duration_ms, int) and duration_ms >= 0
    assert "chọn căn cứ" not in repr(row)


@pytest.mark.asyncio
async def test_stage_policy_replaces_the_fixed_two_attempts() -> None:
    connection = _Connection(
        {
            "a": {**_profile("a"), "fallback": ["b"]},
            "b": {**_profile("b"), "fallback": ["c"]},
            "c": _profile("c"),
        },
        {"profile_key": "a", "fallback": []},
        policy={
            "max_attempts": 3,
            "max_output_tokens": 64,
            "timeout_seconds": 4,
            "max_concurrency": 2,
        },
    )
    transport, sent = _transport(lambda _request: _reply("not json"))

    await _select(_runtime(connection, transport))
    assert len(sent) == 3
    assert json.loads(sent[0].content)["max_tokens"] == 64

    connection.policy = {"max_attempts": 1}
    sent.clear()
    await _select(_runtime(connection, transport))
    assert len(sent) == 1


@pytest.mark.asyncio
async def test_no_evidence_means_no_model_call() -> None:
    connection = _Connection({"local": _profile("local")}, {"profile_key": "local", "fallback": []})
    transport, sent = _transport(lambda _req: _reply('{"evidence_ids":["ev_1"]}'))
    selection = ConfiguredSelection(_runtime(connection, transport))

    result = await selection("câu hỏi", [], principal_id=uuid4())

    assert result.evidence_ids is None
    assert sent == [] and connection.usage == []


@pytest.mark.asyncio
async def test_selection_returns_verified_evidence_ids() -> None:
    connection = _Connection({"local": _profile("local")}, {"profile_key": "local", "fallback": []})
    evidence = EvidenceRef(
        evidence_id="ev_1",
        document_id=uuid4(),
        document_version_id=uuid4(),
        node_id=uuid4(),
        title="Thông tư",
        label="Điều 1",
        quote_exact="Nội dung.",
        source_hash="0" * 64,
        as_of_date=date(2026, 11, 7),
        viewer_url="/viewer",
    )
    transport, _ = _transport(lambda _req: _reply('{"evidence_ids":["ev_1"]}'))
    selection = ConfiguredSelection(_runtime(connection, transport))

    result = await selection("câu hỏi", [evidence], principal_id=uuid4())

    assert result.evidence_ids == ["ev_1"]
