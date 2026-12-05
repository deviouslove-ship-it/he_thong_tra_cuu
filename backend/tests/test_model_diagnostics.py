"""Local AI token (3B) and the connection / usability check of a model profile.

HTTP to the model is a mock transport; nothing leaves the machine. Tokens are invented.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from app.model_registry.diagnostics import PROMPT, diagnose_profile
from app.model_registry.profiles import ModelProfile, OperatingMode, PrivacyZone
from app.model_registry.runtime import EndpointPolicy, RegistryRuntime, model_advertised

KEY = "local-token-invented-1234567890"


def _profile(**changes: Any) -> ModelProfile:
    values: dict[str, Any] = {
        "profile_id": "p",
        "adapter": "ollama_local",
        "endpoint": "http://127.0.0.1:11434/v1",
        "model_id": "model-a",
        "capabilities": frozenset({"answer", "summarize"}),
        "privacy_zone": PrivacyZone.INTERNAL,
        "revision": "v1",
        "params": {"max_tokens": 256},
        "provider_approved": True,
    }
    values.update(changes)
    return ModelProfile(**values)


class Server:
    """A local model server that records what it was sent."""

    def __init__(
        self,
        *,
        models: list[str] | None = None,
        chat: Any = None,
        embed: Any = None,
        key: str | None = KEY,
        list_status: int = 200,
    ) -> None:
        self.models = ["model-a"] if models is None else models
        self.chat = chat if chat is not None else {
            "choices": [{"message": {"content": '{"ok": true}'}}]
        }
        self.embed = embed
        self.key = key
        self.list_status = list_status
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.key is not None and request.headers.get("authorization") != f"Bearer {self.key}":
            return httpx.Response(401, json={"error": "bad token"}, request=request)
        if request.url.path.endswith("/models"):
            if self.list_status != 200:
                return httpx.Response(self.list_status, request=request)
            return httpx.Response(
                200,
                request=request,
                json={"data": [{"id": name} for name in self.models]},
            )
        if request.url.path.endswith("/embeddings"):
            vector = {"data": [{"index": 0, "embedding": [0.1] * 8}]}
            return self._reply(self.embed, request, vector)
        return self._reply(self.chat, request, None)

    @staticmethod
    def _reply(value: Any, request: httpx.Request, default: Any) -> httpx.Response:
        value = default if value is None else value
        if isinstance(value, int):
            return httpx.Response(value, request=request)
        return httpx.Response(200, json=value, request=request)


def _runtime(
    server: Server,
    *,
    allowed_lan: tuple[str, ...] = (),
    local_ai_token: str | None = KEY,
) -> RegistryRuntime:
    return RegistryRuntime(
        object(),
        mode=OperatingMode.LOCAL,
        attempt_limit=1,
        policy=EndpointPolicy(
            allowed_lan_endpoints=frozenset(allowed_lan),
            local_ai_token=local_ai_token,
            timeout_seconds=5,
        ),
        transport=httpx.MockTransport(server.handler),
    )


def _by_id(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in result["checks"]}


async def test_complete_pass_with_local_ai_token() -> None:
    server = Server()
    result = await diagnose_profile(_runtime(server), _profile())
    checks = _by_id(result)
    assert result["ok"] and result["usable"]
    assert [c["id"] for c in result["checks"]] == [
        "config",
        "connect",
        "model",
        "generate",
        "json",
    ]
    assert all(c["status"] == "ok" for c in result["checks"])
    assert result["latency_ms"] is not None and checks["connect"]["ms"] is not None
    # The token goes only to the local server, never into the result.
    assert KEY not in json.dumps(result)
    assert all(r.headers["authorization"] == f"Bearer {KEY}" for r in server.requests)
    sent = json.loads(server.requests[-1].content)
    # The profile's own parameters, and only the fixed synthetic prompt (no document text).
    assert sent["max_tokens"] == 256 and sent["messages"] == PROMPT


def test_endpoint_policy_from_env_reads_local_ai_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EVIDENCE_LOCAL_AI_TOKEN", f"  {KEY}  ")
    policy = EndpointPolicy.from_env()
    assert policy.local_ai_token == KEY
    assert KEY not in repr(policy)


async def test_local_profile_works_without_token() -> None:
    server = Server(key=None)
    result = await diagnose_profile(_runtime(server, local_ai_token=None), _profile())
    assert result["ok"] and result["usable"]
    assert [c["id"] for c in result["checks"]] == [
        "config",
        "connect",
        "model",
        "generate",
        "json",
    ]
    assert all("authorization" not in r.headers for r in server.requests)


@pytest.mark.parametrize(
    ("server", "step", "code"),
    [
        (Server(key="another-token"), "connect", "AUTH_FAILED"),
        (Server(list_status=500), "connect", "REQUEST_REFUSED"),
        (Server(models=["other"]), "model", "MODEL_NOT_FOUND"),
        (Server(chat=400), "generate", "REQUEST_PARAMS_REJECTED"),
        (Server(chat=404), "generate", "CHAT_ENDPOINT_NOT_FOUND"),
        (Server(chat=429), "generate", "RATE_LIMITED"),
        (Server(chat={"unexpected": True}), "generate", "RESPONSE_INVALID"),
        (
            Server(chat={"choices": [{"message": {"content": "<think>hmm</think>"}}]}),
            "generate",
            "EMPTY_ANSWER",
        ),
    ],
)
async def test_each_failure_has_its_own_code(server: Server, step: str, code: str) -> None:
    result = await diagnose_profile(_runtime(server), _profile())
    assert not result["ok"] and not result["usable"]
    assert _by_id(result)[step]["status"] == "fail" and _by_id(result)[step]["code"] == code
    assert result["checks"][-1]["id"] == step, "later steps are not run after a failure"


async def test_model_not_found_lists_what_the_server_has() -> None:
    result = await diagnose_profile(_runtime(Server(models=["x-1", "x-2"])), _profile())
    assert result["models"] == ["x-1", "x-2"]
    assert _by_id(result)["model"]["info"] == {"count": 2}


async def test_bare_model_id_matching_and_missing_models_endpoint() -> None:
    assert model_advertised(frozenset({"model-a"}), "model-a")
    assert not model_advertised(frozenset({"models/model-a"}), "model-a")
    assert not model_advertised(frozenset({"gemini-y"}), "gemini-x")
    # A service without GET /models can still chat: warned, not failed, not "verified".
    nolist = await diagnose_profile(_runtime(Server(list_status=404)), _profile())
    assert nolist["usable"]
    assert _by_id(nolist)["connect"] == {
        "id": "connect",
        "status": "warn",
        "code": "MODELS_LIST_UNSUPPORTED",
    }
    assert _by_id(nolist)["model"]["status"] == "skip"


async def test_json_that_is_not_json_is_a_warning() -> None:
    server = Server(chat={"choices": [{"message": {"content": "Xin chào"}}]})
    result = await diagnose_profile(_runtime(server), _profile())
    assert result["usable"] and _by_id(result)["json"] == {
        "id": "json",
        "status": "warn",
        "code": "JSON_NOT_RETURNED",
    }


async def test_local_endpoint_policy_is_checked_before_any_request() -> None:
    server = Server(key=None)
    external = await diagnose_profile(
        _runtime(server, local_ai_token=None),
        _profile(endpoint="https://api.example.test/v1"),
    )
    assert not external["ok"] and _by_id(external)["config"]["code"] == "AI_LOCAL_ENDPOINT_DENIED"
    public_ip = await diagnose_profile(
        _runtime(server, local_ai_token=None),
        _profile(endpoint="http://8.8.8.8:8000/v1"),
    )
    assert _by_id(public_ip)["config"]["code"] == "AI_LOCAL_ENDPOINT_DENIED"
    lan = await diagnose_profile(
        _runtime(server, local_ai_token=None),
        _profile(endpoint="http://192.168.1.20:8000/v1"),
    )
    assert _by_id(lan)["config"]["code"] == "AI_LOCAL_ENDPOINT_DENIED"
    bad_adapter = await diagnose_profile(
        _runtime(server, local_ai_token=None),
        _profile(adapter="soap"),
    )
    assert _by_id(bad_adapter)["config"]["code"] == "ADAPTER_UNSUPPORTED"
    assert server.requests == [], "a refused configuration never reaches the network"

    allowed_lan = await diagnose_profile(
        _runtime(server, allowed_lan=("http://192.168.1.20:8000/v1",), local_ai_token=None),
        _profile(endpoint="http://192.168.1.20:8000/v1"),
    )
    assert allowed_lan["usable"]


async def test_embedding_profile_reports_dimensions_and_skips_chat() -> None:
    server = Server(key=None)
    profile = _profile(capabilities=frozenset({"embedding"}), params={})
    result = await diagnose_profile(_runtime(server, local_ai_token=None), profile)
    assert result["usable"] and result["dimensions"] == 8 and result["stage"] == "embedding"
    assert [c["id"] for c in result["checks"]][-1] == "embed"
    assert not any(r.url.path.endswith("/chat/completions") for r in server.requests)
    broken = await diagnose_profile(
        _runtime(Server(key=None, embed={"data": []}), local_ai_token=None),
        profile,
    )
    assert _by_id(broken)["embed"]["code"] == "RESPONSE_INVALID" and not broken["usable"]


async def test_unreachable_server_stops_at_connect() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    runtime = RegistryRuntime(
        object(),
        mode=OperatingMode.LOCAL,
        attempt_limit=1,
        policy=EndpointPolicy(timeout_seconds=5),
        transport=httpx.MockTransport(refuse),
    )
    result = await diagnose_profile(
        runtime,
        _profile(adapter="vllm_local", endpoint="http://127.0.0.1:8000/v1"),
    )
    assert _by_id(result)["connect"]["code"] == "CONNECTION_FAILED"
    assert result["checks"][-1]["id"] == "connect"


async def test_ocr_diagnostics_requires_vision_capability_and_image_probe() -> None:
    def make_handler(*, capabilities: list[str], ocr_content: str) -> Any:
        def handle(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/models"):
                return httpx.Response(200, json={"data": [{"id": "qwen3.5:4b"}]}, request=request)
            if request.url.path.endswith("/api/show"):
                return httpx.Response(
                    200,
                    json={"capabilities": capabilities, "digest": "sha256:abc"},
                    request=request,
                )
            if request.url.path.endswith("/api/chat"):
                body = json.loads(request.content)
                assert body["think"] is False
                assert len(body["messages"][0]["images"]) == 1
                return httpx.Response(
                    200,
                    json={
                        "done": True,
                        "done_reason": "stop",
                        "message": {"role": "assistant", "content": ocr_content},
                    },
                    request=request,
                )
            return httpx.Response(404, request=request)

        return handle

    ocr_profile = _profile(
        profile_id="ocr-1",
        adapter="ollama_local",
        endpoint="http://127.0.0.1:11434/v1",
        model_id="qwen3.5:4b",
        capabilities=frozenset({"ocr"}),
        params={"ollama_native": True, "think": False, "num_ctx": 8192},
    )
    # Text-only model without vision capability fails even if /models lists it
    no_vision_rt = RegistryRuntime(
        object(),
        mode=OperatingMode.LOCAL,
        attempt_limit=1,
        policy=EndpointPolicy(timeout_seconds=5),
        transport=httpx.MockTransport(
            make_handler(capabilities=["completion"], ocr_content='{"text":"OK"}')
        ),
    )
    no_vision_res = await diagnose_profile(no_vision_rt, ocr_profile)
    assert not no_vision_res["usable"]
    assert _by_id(no_vision_res)["vision"]["code"] == "VISION_UNSUPPORTED"

    # Full vision probe succeeds
    ok_rt = RegistryRuntime(
        object(),
        mode=OperatingMode.LOCAL,
        attempt_limit=1,
        policy=EndpointPolicy(timeout_seconds=5),
        transport=httpx.MockTransport(
            make_handler(
                capabilities=["completion", "vision"],
                ocr_content='{"text":"OCR-PROBE-17"}',
            )
        ),
    )
    ok_res = await diagnose_profile(ok_rt, ocr_profile)
    assert ok_res["usable"] and ok_res["ok"]
    assert [c["id"] for c in ok_res["checks"]] == [
        "config",
        "connect",
        "model",
        "vision",
        "generate",
        "json",
    ]
    wrong_rt = RegistryRuntime(
        object(),
        mode=OperatingMode.LOCAL,
        attempt_limit=1,
        policy=EndpointPolicy(timeout_seconds=5),
        transport=httpx.MockTransport(
            make_handler(
                capabilities=["completion", "vision"],
                ocr_content='{"text":"OK"}',
            )
        ),
    )
    wrong_res = await diagnose_profile(wrong_rt, ocr_profile)
    assert not wrong_res["usable"]
    assert _by_id(wrong_res)["generate"]["code"] == "OCR_PROBE_MISMATCH"
