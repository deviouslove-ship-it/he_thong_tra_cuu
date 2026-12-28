"""Bounded, registry-backed runtime for OpenAI-compatible answer models.

The runtime intentionally owns only the answer selection call.  It loads the
active route and profile from the database for every operation, applies the
egress and document policy before sending evidence-derived content, and
returns a small canonical JSON selection for the caller to validate.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import math
import os
import re
import time
from collections import deque
from collections.abc import Callable, Coroutine, Mapping, Sequence
from dataclasses import dataclass, field, replace
from ipaddress import IPv4Address, IPv6Address
from statistics import median
from typing import Any, cast
from urllib.parse import SplitResult, urlsplit
from uuid import UUID

import httpx

from ..ai_limits import MAX_AI_OUTPUT_TOKENS
from .adapters import AdapterBudget, AdapterError, OllamaLocalAdapter, OpenAICompatibleAdapter
from .adapters.ollama_local import (
    OCR_PROBE_PROMPT,
    OCR_PROBE_SCHEMA,
    synthetic_ocr_probe_png,
    valid_ocr_probe,
)
from .profiles import ModelProfile, OperatingMode, PrivacyZone, profile_fingerprint
from .stages import (
    MAX_STAGE_ATTEMPTS,
    OCR_DEFAULT_TIMEOUT_SECONDS,
    OCR_MAX_OUTPUT_TOKENS,
    OCR_MAX_TIMEOUT_SECONDS,
    REPORT_DEFAULT_OUTPUT_TOKENS,
    REPORT_MAX_OUTPUT_TOKENS,
    STAGES,
    StagePolicy,
)

_SUPPORTED_ADAPTERS = frozenset(
    {"openai_compatible", "vllm_local", "llama_cpp_local", "ollama_local"}
)

# Base path under which local OpenAI-compatible runtimes (Ollama, vLLM, llama.cpp) expose
# /chat/completions and /embeddings.  Where requests may go is still decided by EndpointPolicy.
ALLOWED_ENDPOINT_PATHS = frozenset({"/v1"})
_LOG = logging.getLogger(__name__)
# The caller cross-checks IDs against the authorized evidence set.  Keep the
# runtime format-neutral while excluding whitespace, control characters, and
# JSON/path-like delimiters from model output.
_EVIDENCE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,200}$")
_SAFE_PROFILE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,200}$")
_MAX_CANDIDATES = 16
# How long a profile that timed out or could not be reached is skipped before
# chat turns try it again (a successful probe clears it immediately).
UNREACHABLE_COOLDOWN_SECONDS = 60.0


def model_advertised(advertised: frozenset[str], model_id: str) -> bool:
    """Whether ``GET /models`` lists the configured local model."""

    return model_id in advertised


class RegistryRuntimeError(ValueError):
    """A redacted configuration or policy error."""


class PolicyError(RegistryRuntimeError):
    """An endpoint is outside the local/LAN egress policy."""


class ProfileValidationError(RegistryRuntimeError):
    """A profile cannot be used by the bounded answer adapter."""


def _csv(value: str | None) -> tuple[str, ...]:
    if value is None:
        return ()
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _authority(parsed: SplitResult) -> str:
    host = parsed.hostname
    if not host:
        raise PolicyError("AI_ENDPOINT_INVALID")
    host = host.lower().rstrip(".")
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    try:
        port = parsed.port
    except ValueError as exc:
        raise PolicyError("AI_ENDPOINT_INVALID") from exc
    if port is not None:
        host = f"{host}:{port}"
    return host


def _normalise_endpoint(value: str) -> str:
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise PolicyError("AI_ENDPOINT_INVALID") from exc
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise PolicyError("AI_ENDPOINT_INVALID")
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme.lower()}://{_authority(parsed)}{path}"


@dataclass(frozen=True)
class EndpointPolicy:
    """The only local/LAN network destinations the AI runtime may use."""

    allowed_lan_endpoints: frozenset[str] = frozenset()
    local_ai_token: str | None = field(default=None, repr=False)
    timeout_seconds: float = 120.0
    max_response_bytes: int = 2_000_000
    max_tokens: int = MAX_AI_OUTPUT_TOKENS

    def __post_init__(self) -> None:
        if (
            not math.isfinite(self.timeout_seconds)
            or self.timeout_seconds <= 0
            or self.timeout_seconds > 120
        ):
            raise ValueError("AI timeout must be between 0 and 120 seconds")
        if self.max_response_bytes < 1 or self.max_response_bytes > 10_000_000:
            raise ValueError("AI response limit is invalid")
        if self.max_tokens < 1 or self.max_tokens > 16_384:
            raise ValueError("AI token limit is invalid")

    @classmethod
    def from_env(cls) -> EndpointPolicy:
        timeout_text = os.getenv("EVIDENCE_AI_TIMEOUT_SECONDS", "120").strip()
        try:
            timeout_seconds = float(timeout_text)
        except ValueError as exc:
            raise ValueError("invalid AI timeout") from exc
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0 or timeout_seconds > 120:
            raise ValueError("AI timeout must be between 0 and 120 seconds")

        lan_endpoints = frozenset(
            _normalise_endpoint(item)
            for item in _csv(os.getenv("EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS"))
        )
        token = os.getenv("EVIDENCE_LOCAL_AI_TOKEN", "").strip() or None
        return cls(
            allowed_lan_endpoints=lan_endpoints,
            local_ai_token=token,
            timeout_seconds=timeout_seconds,
        )

    def validate_endpoint(
        self, endpoint: str, mode: OperatingMode = OperatingMode.LOCAL
    ) -> None:
        try:
            parsed = urlsplit(endpoint)
        except ValueError as exc:
            raise PolicyError("AI_ENDPOINT_INVALID") from exc
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise PolicyError("AI_ENDPOINT_INVALID")
        host = parsed.hostname
        if not host:
            raise PolicyError("AI_ENDPOINT_INVALID")
        if OperatingMode(mode) != OperatingMode.LOCAL:
            raise PolicyError("AI_LOCAL_ENDPOINT_DENIED")

        # Local mode accepts literal loopback addresses without an allowlist.
        # Other private addresses need an exact, normalized base URL entry.
        # The reserved name "localhost" is the usual way to address Ollama,
        # llama.cpp and vLLM on the same machine; it never leaves loopback.
        if host.lower().rstrip(".") == "localhost":
            return
        try:
            address: IPv4Address | IPv6Address = ipaddress.ip_address(host)
        except ValueError as exc:
            raise PolicyError("AI_LOCAL_ENDPOINT_DENIED") from exc
        if address.is_loopback:
            return
        if not address.is_private:
            raise PolicyError("AI_LOCAL_ENDPOINT_DENIED")
        if _normalise_endpoint(endpoint) not in self.allowed_lan_endpoints:
            raise PolicyError("AI_LOCAL_ENDPOINT_DENIED")

    def allows_endpoint(
        self, endpoint: str, mode: OperatingMode = OperatingMode.LOCAL
    ) -> bool:
        try:
            self.validate_endpoint(endpoint, mode)
        except (PolicyError, ValueError):
            return False
        return True


def _is_loopback_endpoint(endpoint: str) -> bool:
    try:
        host = urlsplit(endpoint).hostname
    except ValueError:
        return False
    if not host:
        return False
    if host.lower().rstrip(".") == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _uses_ollama_native(profile: ModelProfile, stage: str = "") -> bool:
    if profile.adapter.strip().lower() != "ollama_local":
        return False
    if stage == "ocr" or "ocr" in profile.capabilities:
        return True
    params = profile.params if isinstance(profile.params, dict) else {}
    # Local summaries need Ollama's native thinking controls. Keep explicit
    # transport choices and the routing of other stages unchanged.
    if "ollama_native" in params:
        return bool(params["ollama_native"])
    return stage == "summarize" and _is_loopback_endpoint(profile.endpoint)


def validate_profile(
    profile: ModelProfile,
    mode: OperatingMode | str | None = None,
    policy: EndpointPolicy | None = None,
    stage: str = "answer",
) -> None:
    """Validate a local/LAN profile for one stage without exposing endpoint or token values."""

    if not profile.profile_id or len(profile.profile_id) > 200:
        raise ProfileValidationError("PROFILE_INVALID")
    if not profile.model_id or len(profile.model_id) > 256:
        raise ProfileValidationError("PROFILE_INVALID")
    if not profile.revision or len(profile.revision) > 256:
        raise ProfileValidationError("PROFILE_INVALID")
    adapter = profile.adapter.strip().lower()
    if adapter not in _SUPPORTED_ADAPTERS:
        raise ProfileValidationError("ADAPTER_UNSUPPORTED")
    stage_supported = (
        stage in profile.capabilities
        or (stage == "report" and "summarize" in profile.capabilities)
    )
    if not stage_supported:
        raise ProfileValidationError("MODEL_CAPABILITY_UNAVAILABLE")

    try:
        parsed = urlsplit(profile.endpoint)
    except ValueError as exc:
        raise ProfileValidationError("AI_ENDPOINT_INVALID") from exc
    if (
        len(profile.endpoint) > 2048
        or parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or not parsed.hostname
    ):
        raise ProfileValidationError("AI_ENDPOINT_INVALID")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ProfileValidationError("AI_ENDPOINT_INVALID") from exc
    if port is not None and not 1 <= port <= 65535:
        raise ProfileValidationError("AI_ENDPOINT_INVALID")
    if parsed.path.rstrip("/") not in ALLOWED_ENDPOINT_PATHS:
        raise ProfileValidationError("AI_ENDPOINT_INVALID")

    try:
        zone = profile.privacy_zone
        if not isinstance(zone, PrivacyZone):
            zone = PrivacyZone(str(zone))
    except ValueError as exc:
        raise ProfileValidationError("PROFILE_INVALID") from exc
    if zone not in (PrivacyZone.INTERNAL, PrivacyZone.RESTRICTED):
        raise ProfileValidationError("PROFILE_INVALID")

    if stage == "ocr" or "ocr" in profile.capabilities:
        if adapter != "ollama_local":
            raise ProfileValidationError("ADAPTER_UNSUPPORTED")
        if not _is_loopback_endpoint(profile.endpoint):
            raise PolicyError("AI_LOCAL_ENDPOINT_DENIED")

    if mode is not None:
        try:
            selected_mode = OperatingMode(mode)
        except ValueError as exc:
            raise PolicyError("AI_LOCAL_ENDPOINT_DENIED") from exc
        (policy or EndpointPolicy()).validate_endpoint(profile.endpoint, selected_mode)


def _as_json(value: Any, default: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return default
    return value if value is not None else default


def _strings(value: Any) -> tuple[str, ...]:
    decoded = _as_json(value, value)
    if isinstance(decoded, str):
        return (decoded,)
    if not isinstance(decoded, list | tuple | set):
        return ()
    return tuple(item for item in decoded if isinstance(item, str) and item)


def _profile_from_row(row: Mapping[str, Any]) -> ModelProfile:
    try:
        zone = PrivacyZone(str(row.get("privacy_zone", "")))
    except ValueError as exc:
        raise ProfileValidationError("PROFILE_INVALID") from exc
    params = _as_json(row.get("params"), {})
    if not isinstance(params, dict):
        params = {}
    return ModelProfile(
        profile_id=str(row.get("profile_key", "")),
        adapter=str(row.get("adapter", "")),
        endpoint=str(row.get("endpoint", "")),
        model_id=str(row.get("model_id", "")),
        capabilities=frozenset(_strings(row.get("capabilities"))),
        privacy_zone=zone,
        revision=str(row.get("revision", "")),
        fallback=_strings(row.get("fallback")),
        params=params,
        provider_approved=bool(row.get("provider_approved", row.get("approved", False))),
        health=str(row.get("health", "unknown")).lower(),
    )


def _optional_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


def _unwrap_model_text(content: str) -> str:
    """Drop reasoning blocks and a single markdown fence that local models add."""

    text = _THINK_BLOCK.sub("", content).strip()
    fenced = _CODE_FENCE.match(text)
    return fenced.group(1) if fenced else text


def _canonical_selection(content: str) -> str | None:
    try:
        payload = json.loads(_unwrap_model_text(content))
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict) or set(payload) != {"evidence_ids"}:
        return None
    if not isinstance(payload.get("evidence_ids"), list):
        return None
    if len(payload["evidence_ids"]) > 3:
        return None
    evidence_ids: list[str] = []
    for value in payload["evidence_ids"]:
        if not isinstance(value, str) or not _EVIDENCE_ID.fullmatch(value):
            return None
        if value not in evidence_ids:
            evidence_ids.append(value)
        else:
            return None
    return json.dumps({"evidence_ids": evidence_ids}, separators=(",", ":"))


def _reason(exc: BaseException) -> str:
    """Log only a redacted code or exception class, never URLs or secrets."""
    if isinstance(exc, RegistryRuntimeError | AdapterError):
        return str(exc)
    return type(exc).__name__


def _safe_profile_id(value: str) -> str:
    return value if _SAFE_PROFILE_ID.fullmatch(value) else "unknown"


@dataclass(frozen=True)
class GenerationOutcome:
    """What one local stage call produced, without prompt or answer details for logs."""

    content: str | None = None
    error_code: str | None = None


@dataclass(frozen=True)
class EmbeddingOutcome:
    """Vectors from the ``embedding`` stage and the model that made them.

    ``error`` is a redacted code (never a URL or token) explaining why no vector
    was produced, so callers can report it to the administrator.
    """

    vectors: list[list[float]] | None = None
    profile_key: str | None = None
    model_id: str | None = None
    revision: str | None = None
    error: str | None = None

    @property
    def dimensions(self) -> int | None:
        return len(self.vectors[0]) if self.vectors else None


@dataclass(frozen=True)
class VisionGenerationOutcome:
    """Result of one bounded local OCR vision call (single attempt)."""

    content: str | None = None
    error_code: str | None = None
    profile_id: str = ""
    profile_revision: str = ""
    model_digest: str = ""
    attempts_used: int = 0
    profile_fingerprint: str = ""


@dataclass
class _CallState:
    local_sends: int = 0
    error_code: str | None = None

    def outcome(self, content: str | None) -> GenerationOutcome:
        return GenerationOutcome(content=content, error_code=self.error_code)


@dataclass(frozen=True)
class _StagePlan:
    candidates: list[ModelProfile]
    policy: StagePolicy


class RegistryRuntime:
    """Resolve the configured local route of a stage and make a bounded number of sends.

    ``attempt_limit`` is the server default; a ``stage_policies`` row for the
    (mode, stage) overrides it (ADR-007).  Only loopback or allowlisted LAN
    endpoints are permitted; external APIs and public profiles are never used.
    """

    def __init__(
        self,
        pool: Any,
        mode: OperatingMode | str,
        attempt_limit: int,
        policy: EndpointPolicy,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.pool = pool
        self.mode = OperatingMode(mode)
        if attempt_limit < 1 or attempt_limit > MAX_STAGE_ATTEMPTS:
            raise ValueError(f"LLM attempt budget must be between 1 and {MAX_STAGE_ATTEMPTS}")
        self.attempt_limit = attempt_limit
        # (mode, stage) -> (configured size, semaphore) bounding concurrent sends.
        self._semaphores: dict[tuple[str, str], tuple[int, asyncio.Semaphore]] = {}
        self._background: set[asyncio.Future[None]] = set()
        self.policy = policy
        self.transport = transport
        # (profile, endpoint, model) -> monotonic time until which the profile is
        # skipped after it was unreachable or too slow.  Health stays "ready" in
        # the database until an administrator probes again, so without this every
        # chat turn would wait for the full timeout of a stopped model server.
        self._cooldown_until: dict[tuple[str, str, str], float] = {}
        self._http_client: httpx.AsyncClient | None = None

    def _get_http_client(self) -> httpx.AsyncClient:
        """Lazily create a shared keep-alive HTTP client (avoids TIME_WAIT exhaustion)."""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                follow_redirects=False,
                trust_env=False,
                transport=self.transport,
                limits=httpx.Limits(
                    max_connections=128,
                    max_keepalive_connections=32,
                    keepalive_expiry=30.0,
                ),
            )
        return self._http_client

    async def close(self) -> None:
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
        self._http_client = None

    @staticmethod
    def _cooldown_key(profile: ModelProfile) -> tuple[str, str, str]:
        return (profile.profile_id, profile.endpoint, profile.model_id)

    def _cooling_down(self, profile: ModelProfile) -> bool:
        until = self._cooldown_until.get(self._cooldown_key(profile))
        if until is None:
            return False
        if time.monotonic() >= until:
            self._cooldown_until.pop(self._cooldown_key(profile), None)
            return False
        return True

    def _start_cooldown(self, profile: ModelProfile) -> None:
        if len(self._cooldown_until) >= 64:
            self._cooldown_until.clear()
        self._cooldown_until[self._cooldown_key(profile)] = (
            time.monotonic() + UNREACHABLE_COOLDOWN_SECONDS
        )

    async def generate_selection(
        self,
        messages: Sequence[dict[str, str]],
        *,
        principal_id: UUID | str,
        document_ids: Sequence[UUID | str],
        accept: Callable[[str], bool] | None = None,
    ) -> GenerationOutcome:
        """Generate only a canonical evidence-id selection for the local answer stage."""

        return await self.generate(
            "answer",
            messages,
            principal_id=principal_id,
            document_ids=document_ids,
            parse=_canonical_selection,
            accept=accept,
        )

    async def generate(
        self,
        stage: str,
        messages: Sequence[dict[str, str]],
        *,
        principal_id: UUID | str,
        document_ids: Sequence[UUID | str],
        parse: Callable[[str], str | None],
        accept: Callable[[str], bool] | None = None,
        max_tokens_override: int | None = None,
    ) -> GenerationOutcome:
        """Run one stage through its local route and local fallbacks."""

        state = _CallState()
        if self.pool is None or not messages:
            state.error_code = "ai_unavailable"
            return state.outcome(None)
        try:
            plan = await self._load_plan(stage)
            if plan is None:
                state.error_code = "ai_unavailable"
                return state.outcome(None)
            budget = AdapterBudget(limit=plan.policy.max_attempts)
            for profile in plan.candidates:
                if budget.used >= budget.limit:
                    break
                content = await self._send(
                    profile,
                    stage,
                    messages,
                    plan.policy,
                    state,
                    principal_id=principal_id,
                    document_ids=document_ids,
                    parse=parse,
                    accept=accept,
                    budget=budget,
                    max_tokens_override=max_tokens_override,
                )
                if content is not None:
                    state.error_code = None
                    return state.outcome(content)
            if state.error_code is None:
                state.error_code = "ai_unavailable"
        except Exception as exc:
            # Database and transport details never cross the runtime boundary.
            _LOG.warning("AI %s unavailable: %s", stage, _reason(exc))
            state.error_code = "ai_unavailable"
        return state.outcome(None)

    async def estimate_stage_seconds(
        self,
        stage: str = "report",
    ) -> dict[str, Any]:
        """Estimate typical single-call latency (seconds) for ``stage`` from usage history."""
        default_timeout = float(self.policy.timeout_seconds)
        fallback_sec = min(max(5.0, default_timeout * 0.45), 45.0)
        if self.pool is None:
            return {
                "ai_available": False,
                "per_call_seconds": fallback_sec,
                "basis": "default",
                "timeout_seconds": default_timeout,
            }
        try:
            effective_stage = stage
            plan = await self._load_plan(stage)
            if plan is None and stage == "report":
                effective_stage = "summarize"
                plan = await self._load_plan("summarize")
            if plan is None:
                return {
                    "ai_available": False,
                    "per_call_seconds": fallback_sec,
                    "basis": "default",
                    "timeout_seconds": default_timeout,
                }
            ready_candidates = [
                p
                for p in plan.candidates
                if p.provider_approved and p.health == "ready" and not self._cooling_down(p)
            ]
            timeout = float(
                min(
                    plan.policy.timeout_seconds or self.policy.timeout_seconds,
                    self.policy.timeout_seconds,
                )
            )
            if not ready_candidates:
                return {
                    "ai_available": False,
                    "per_call_seconds": min(max(5.0, timeout * 0.45), 45.0),
                    "basis": "default",
                    "timeout_seconds": timeout,
                }
            profile_id = ready_candidates[0].profile_id
            async with self.pool.acquire() as connection:
                rows = await connection.fetch(
                    """SELECT duration_ms
                       FROM ai_usage_events
                       WHERE mode = $1
                         AND stage = $2
                         AND profile_key = $3
                         AND outcome = 'ok'
                         AND duration_ms IS NOT NULL
                         AND duration_ms > 0
                       ORDER BY occurred_at DESC
                       LIMIT 20""",
                    self.mode.value,
                    effective_stage,
                    profile_id,
                )
            samples = [
                float(r["duration_ms"]) / 1000.0
                for r in rows
                if r["duration_ms"] is not None and float(r["duration_ms"]) > 0
            ]
            if len(samples) >= 2:
                med = min(timeout, max(1.0, float(median(samples))))
                return {
                    "ai_available": True,
                    "per_call_seconds": round(med, 2),
                    "basis": "history",
                    "timeout_seconds": timeout,
                }
            return {
                "ai_available": True,
                "per_call_seconds": round(min(max(5.0, timeout * 0.45), 45.0), 2),
                "basis": "default",
                "timeout_seconds": timeout,
            }
        except Exception as exc:
            _LOG.warning("AI stage latency estimate unavailable: %s", _reason(exc))
            return {
                "ai_available": False,
                "per_call_seconds": fallback_sec,
                "basis": "default",
                "timeout_seconds": default_timeout,
            }

    async def embed(
        self,
        texts: Sequence[str],
        *,
        principal_id: UUID | str | None = None,
        profile_key: str | None = None,
        purpose: str = "query",
    ) -> EmbeddingOutcome:
        """Embed with the local ``embedding`` route (or one named local profile)."""

        if self.pool is None or not texts:
            return EmbeddingOutcome(error="EMBEDDING_NOT_CONFIGURED")
        error = "EMBEDDING_NOT_CONFIGURED"
        try:
            if profile_key:
                named = await self._load_profile(profile_key)
                candidates = [named] if named is not None else []
                error = "PROFILE_NOT_FOUND"
                async with self.pool.acquire() as connection:
                    policy_row = await connection.fetchrow(
                        """/* stage policy */
                           SELECT max_attempts, max_output_tokens, timeout_seconds,
                                  max_concurrency
                           FROM stage_policies WHERE mode = $1 AND stage = 'embedding'
                           LIMIT 1""",
                        self.mode.value,
                    )
                loaded = self._stage_policy(policy_row, stage="embedding")
                stage_policy = StagePolicy(
                    max_attempts=1,
                    timeout_seconds=loaded.timeout_seconds,
                    max_concurrency=loaded.max_concurrency,
                    stage="embedding",
                )
            else:
                plan = await self._load_plan("embedding")
                if plan is None:
                    return EmbeddingOutcome(error="EMBEDDING_NOT_CONFIGURED")
                candidates, stage_policy = plan.candidates, plan.policy
            for profile in candidates[: stage_policy.max_attempts]:
                if not profile.provider_approved:
                    error = "PROFILE_UNAPPROVED"
                    continue
                if profile.health == "unhealthy":
                    error = "PROFILE_UNHEALTHY"
                    continue
                # The background build has its own back-off; the cool-down protects
                # interactive searches from waiting on a stopped model server.
                if purpose != "index" and self._cooling_down(profile):
                    error = "MODEL_UNREACHABLE"
                    continue
                try:
                    validate_profile(profile, self.mode, self.policy, "embedding")
                except RegistryRuntimeError as exc:
                    _LOG.warning("AI embedding profile skipped: %s", exc)
                    error = str(exc)
                    continue
                adapter = OpenAICompatibleAdapter(
                    timeout_seconds=min(
                        stage_policy.timeout_seconds or self.policy.timeout_seconds,
                        self.policy.timeout_seconds,
                    ),
                    max_response_bytes=max(self.policy.max_response_bytes, 10_000_000)
                    if len(texts) > 1
                    else self.policy.max_response_bytes,
                    api_key=self.policy.local_ai_token,
                    transport=self.transport,
                    http_client=self._get_http_client(),
                )
                started = time.monotonic()
                try:
                    async with self._semaphore("embedding", stage_policy):
                        vectors = await adapter.embed(texts, profile)
                except (AdapterError, httpx.HTTPError, TimeoutError) as exc:
                    unreachable = isinstance(exc, TimeoutError | httpx.TransportError) or (
                        isinstance(exc, AdapterError) and exc.unreachable
                    )
                    if unreachable:
                        self._start_cooldown(profile)
                    error = (
                        "MODEL_UNREACHABLE"
                        if unreachable
                        else (str(exc) if isinstance(exc, AdapterError) else "MODEL_REQUEST_FAILED")
                    )
                    await self._record_usage(
                        profile,
                        "embedding",
                        adapter,
                        started,
                        "error",
                        principal_id=principal_id or "",
                    )
                    continue
                await self._record_usage(
                    profile,
                    "embedding",
                    adapter,
                    started,
                    "ok",
                    principal_id=principal_id or "",
                )
                return EmbeddingOutcome(
                    vectors, profile.profile_id, profile.model_id, profile.revision
                )
        except Exception as exc:
            _LOG.warning("AI embedding unavailable: %s", _reason(exc))
            error = "EMBEDDING_UNAVAILABLE"
        return EmbeddingOutcome(error=error)

    async def _send(
        self,
        profile: ModelProfile,
        stage: str,
        messages: Sequence[dict[str, str]],
        stage_policy: StagePolicy,
        state: _CallState,
        *,
        principal_id: UUID | str,
        document_ids: Sequence[UUID | str],
        parse: Callable[[str], str | None],
        accept: Callable[[str], bool] | None,
        budget: AdapterBudget | None = None,
        max_tokens_override: int | None = None,
    ) -> str | None:
        """Send once to ``profile`` if every local gate allows it; return the accepted text."""

        del document_ids  # Documents are never routed outside the local security perimeter.
        if not profile.provider_approved or profile.health != "ready":
            return None
        if self._cooling_down(profile):
            return None
        try:
            validate_profile(profile, self.mode, self.policy, stage)
        except RegistryRuntimeError as exc:
            _LOG.warning("AI profile skipped: %s", exc)
            return None
        if budget is not None:
            budget.consume()
        state.local_sends += 1
        timeout = min(
            stage_policy.timeout_seconds or self.policy.timeout_seconds,
            self.policy.timeout_seconds,
        )
        token_cap = (
            max(self.policy.max_tokens, REPORT_MAX_OUTPUT_TOKENS)
            if stage == "report"
            else self.policy.max_tokens
        )
        default_stage_tokens = (
            max(self.policy.max_tokens, REPORT_DEFAULT_OUTPUT_TOKENS)
            if stage == "report"
            else self.policy.max_tokens
        )
        max_tokens = min(
            stage_policy.max_output_tokens or default_stage_tokens, token_cap
        )
        if max_tokens_override is not None and max_tokens_override > 0:
            max_tokens = min(max_tokens, max_tokens_override)
        # Report synthesis produces multi-section JSON; never let a short Q&A profile's
        # params.max_tokens (e.g. 1024) silently truncate the report stage.
        force_max_tokens = stage == "report"
        adapter: OpenAICompatibleAdapter
        binary_rerank = (
            stage == "rerank" and profile.adapter == "ollama_local"
            and profile.model_id.lower().split(":")[0] == "qwen3-reranker"
            and _is_loopback_endpoint(profile.endpoint)
        )
        if binary_rerank or _uses_ollama_native(profile, stage):
            # Summaries are parsed as JSON. Constrain decoding only for this
            # call, preserving any more specific schema supplied by the profile.
            if stage == "summarize" and "response_format" not in profile.params:
                profile = replace(profile, params={**profile.params, "json_mode": True})
            adapter = OllamaLocalAdapter(
                timeout_seconds=timeout,
                max_response_bytes=self.policy.max_response_bytes,
                max_tokens=max_tokens,
                api_key=self.policy.local_ai_token,
                transport=self.transport,
                http_client=self._get_http_client(),
                force_max_tokens=force_max_tokens,
            )
        else:
            adapter = OpenAICompatibleAdapter(
                timeout_seconds=timeout,
                max_response_bytes=self.policy.max_response_bytes,
                max_tokens=max_tokens,
                api_key=self.policy.local_ai_token,
                transport=self.transport,
                http_client=self._get_http_client(),
                force_max_tokens=force_max_tokens,
            )
        started = time.monotonic()

        def record(outcome: str) -> Coroutine[Any, Any, None]:
            return self._record_usage(
                profile,
                stage,
                adapter,
                started,
                outcome,
                principal_id=principal_id,
            )

        try:
            async with self._semaphore(stage, stage_policy):
                if binary_rerank and isinstance(adapter, OllamaLocalAdapter):
                    async with asyncio.timeout(timeout):
                        content = await adapter.rerank(messages, profile)
                else:
                    content = await adapter.generate(messages, profile, stream=False)
        except asyncio.CancelledError:
            # L07: cancellation is not an unreachable profile; no cooldown.
            task = asyncio.ensure_future(record("cancelled"))
            self._background.add(task)
            task.add_done_callback(self._background.discard)
            raise
        except (AdapterError, httpx.HTTPError, TimeoutError) as exc:
            # L07: a timeout is not an unreachable model.  Only the adapter's explicit
            # connection-failure flag may trigger the global cooldown.
            unreachable = isinstance(exc, AdapterError) and exc.unreachable
            timed_out = isinstance(exc, httpx.TimeoutException | TimeoutError) or (
                isinstance(exc, AdapterError) and str(exc) == "MODEL_REQUEST_TIMEOUT"
            )
            truncated = isinstance(exc, AdapterError) and str(exc) == "MODEL_OUTPUT_TRUNCATED"
            if unreachable:
                self._start_cooldown(profile)
                outcome_label = "unreachable"
                state.error_code = "ai_unavailable"
            elif timed_out:
                outcome_label = "timeout"
                state.error_code = "ai_timeout"
            elif truncated:
                outcome_label = "truncated"
                state.error_code = "ai_output_truncated"
            else:
                outcome_label = "error"
                state.error_code = "ai_unavailable"
            _LOG.warning("AI %s attempt failed (%s): %s", stage, outcome_label, _reason(exc))
            await record(outcome_label)
            return None
        parsed = parse(content)
        if parsed is None:
            outcome = "unusable"
            state.error_code = "ai_output_invalid"
        elif accept is not None and not accept(parsed):
            outcome = "rejected"
            state.error_code = "ai_output_rejected"
        else:
            outcome = "ok"
        await record(outcome)
        if outcome != "ok":
            _LOG.warning("AI %s attempt returned an unusable answer", stage)
            return None
        return parsed

    def _semaphore(self, stage: str, stage_policy: StagePolicy) -> asyncio.Semaphore:
        default_limit = max(1, int(os.getenv("EVIDENCE_AI_DEFAULT_MAX_CONCURRENCY", "8")))
        size = stage_policy.max_concurrency or default_limit
        key = (self.mode.value, stage)
        current = self._semaphores.get(key)
        if current is None or current[0] != size:
            current = (size, asyncio.Semaphore(size))
            self._semaphores[key] = current
        return current[1]

    async def _record_usage(
        self,
        profile: ModelProfile,
        stage: str,
        adapter: OpenAICompatibleAdapter,
        started: float,
        outcome: str,
        *,
        principal_id: UUID | str,
    ) -> None:
        """Log one local send: tokens and duration.  Never prompt or answer content."""

        input_tokens, output_tokens = adapter.last_usage
        try:
            principal: UUID | None = UUID(str(principal_id))
        except (TypeError, ValueError):
            principal = None
        try:
            async with self.pool.acquire() as connection:
                await connection.execute(
                    """INSERT INTO ai_usage_events
                       (mode, stage, profile_key, principal_id, outcome,
                        input_tokens, output_tokens, duration_ms)
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8)""",
                    self.mode.value,
                    stage,
                    profile.profile_id,
                    principal,
                    outcome,
                    input_tokens,
                    output_tokens,
                    int((time.monotonic() - started) * 1000),
                )
        except Exception as exc:
            _LOG.warning("AI usage event not recorded: %s", _reason(exc))

    async def generate_vision(
        self,
        *,
        image_png: bytes,
        prompt: str,
        schema: dict[str, Any],
        principal_id: UUID | str,
        document_id: UUID | str,
        on_fingerprint: Callable[[VisionGenerationOutcome], Coroutine[Any, Any, bool]]
        | None = None,
    ) -> VisionGenerationOutcome:
        """Run one bounded local vision call on the ``ocr`` route (no API escalation)."""
        del document_id  # Document ACL is verified before/after by the caller & worker.
        if self.pool is None:
            return VisionGenerationOutcome(error_code="OCR_NOT_CONFIGURED")
        try:
            plan = await self._load_plan("ocr")
        except Exception as exc:
            _LOG.warning("AI ocr unavailable: %s", _reason(exc))
            return VisionGenerationOutcome(error_code="OCR_UNAVAILABLE")
        if plan is None or not plan.candidates:
            return VisionGenerationOutcome(error_code="OCR_NOT_CONFIGURED")

        profile = plan.candidates[0]
        if not profile.provider_approved:
            return VisionGenerationOutcome(
                error_code="PROFILE_UNAPPROVED",
                profile_id=profile.profile_id,
                profile_revision=profile.revision,
            )
        if profile.health != "ready":
            return VisionGenerationOutcome(
                error_code="PROFILE_UNHEALTHY",
                profile_id=profile.profile_id,
                profile_revision=profile.revision,
            )
        if self._cooling_down(profile):
            return VisionGenerationOutcome(
                error_code="MODEL_UNREACHABLE",
                profile_id=profile.profile_id,
                profile_revision=profile.revision,
            )
        try:
            validate_profile(profile, OperatingMode.LOCAL, self.policy, "ocr")
        except RegistryRuntimeError as exc:
            return VisionGenerationOutcome(
                error_code=str(exc),
                profile_id=profile.profile_id,
                profile_revision=profile.revision,
            )

        timeout = min(
            plan.policy.timeout_seconds or OCR_DEFAULT_TIMEOUT_SECONDS,
            OCR_MAX_TIMEOUT_SECONDS,
        )
        max_tokens = min(
            plan.policy.max_output_tokens or OCR_MAX_OUTPUT_TOKENS,
            OCR_MAX_OUTPUT_TOKENS,
        )
        adapter = OllamaLocalAdapter(
            timeout_seconds=timeout,
            max_response_bytes=min(self.policy.max_response_bytes, 2_000_000),
            max_tokens=max_tokens,
            api_key=self.policy.local_ai_token,
            transport=self.transport,
            http_client=self._get_http_client(),
        )
        started = time.monotonic()
        attempts_used = 0
        model_digest = ""

        def record(outcome: str) -> Coroutine[Any, Any, None]:
            return self._record_usage(
                profile,
                "ocr",
                adapter,
                started,
                outcome,
                principal_id=principal_id,
            )

        try:
            async with self._semaphore("ocr", plan.policy):
                show_info = await adapter.show_model(profile)
                model_digest = adapter.last_model_digest or ""
                if not OllamaLocalAdapter.supports_vision(show_info):
                    return VisionGenerationOutcome(
                        error_code="OCR_VISION_UNSUPPORTED",
                        profile_id=profile.profile_id,
                        profile_revision=profile.revision,
                        model_digest=model_digest,
                        attempts_used=0,
                    )
                attempts_used = 1
                if on_fingerprint is not None and not await on_fingerprint(
                    VisionGenerationOutcome(
                        profile_id=profile.profile_id,
                        profile_revision=profile.revision,
                        model_digest=model_digest,
                        profile_fingerprint=profile_fingerprint(profile),
                    )
                ):
                    attempts_used = 0
                    raise AdapterError("OCR_AI_CANCELLED")
                content = await adapter.generate_vision(
                    image_png=image_png,
                    prompt=prompt,
                    schema=schema,
                    profile=profile,
                )
                current_plan = await self._load_plan("ocr")
                await adapter.show_model(profile)
                if (
                    current_plan is None
                    or not current_plan.candidates
                    or current_plan.candidates[0] != profile
                    or adapter.last_model_digest != model_digest
                ):
                    raise AdapterError("OCR_AI_MODEL_CHANGED")
        except asyncio.CancelledError:
            if attempts_used:
                task = asyncio.ensure_future(record("cancelled"))
                self._background.add(task)
                task.add_done_callback(self._background.discard)
            raise
        except (AdapterError, httpx.HTTPError, TimeoutError) as exc:
            unreachable = isinstance(exc, TimeoutError | httpx.TransportError) or (
                isinstance(exc, AdapterError) and exc.unreachable
            )
            if unreachable:
                self._start_cooldown(profile)
            _LOG.warning("AI ocr attempt failed: %s", _reason(exc))
            if attempts_used:
                await record("unreachable" if unreachable else "error")
            if isinstance(exc, TimeoutError):
                code = "OCR_TIMEOUT"
            elif isinstance(exc, AdapterError):
                code = "MODEL_UNREACHABLE" if exc.unreachable else str(exc)
            else:
                code = "MODEL_REQUEST_FAILED"
            return VisionGenerationOutcome(
                error_code=code,
                profile_id=profile.profile_id,
                profile_revision=profile.revision,
                model_digest=model_digest,
                attempts_used=attempts_used,
            )
        await record("ok")
        return VisionGenerationOutcome(
            content=content,
            error_code=None,
            profile_id=profile.profile_id,
            profile_revision=profile.revision,
            model_digest=model_digest,
            attempts_used=attempts_used,
            profile_fingerprint=profile_fingerprint(profile),
        )

    async def validate_vision_snapshot(self, snapshot: Mapping[str, Any]) -> bool:
        """Check a saved proposal against the active route and installed weights."""
        try:
            plan = await self._load_plan("ocr")
            if plan is None or not plan.candidates:
                return False
            profile = plan.candidates[0]
            params = snapshot.get("render_params") or {}
            if isinstance(params, str):
                params = json.loads(params)
            if (
                profile.profile_id != snapshot.get("profile_id")
                or profile.revision != snapshot.get("profile_revision")
                or profile_fingerprint(profile) != params.get("model_profile_sha256")
                or not profile.provider_approved
            ):
                return False
            validate_profile(profile, OperatingMode.LOCAL, self.policy, "ocr")
            adapter = OllamaLocalAdapter(
                timeout_seconds=min(self.policy.timeout_seconds, 30),
                max_response_bytes=self.policy.max_response_bytes,
                max_tokens=1,
                api_key=self.policy.local_ai_token,
                transport=self.transport,
                http_client=self._get_http_client(),
            )
            await adapter.show_model(profile)
            return bool(adapter.last_model_digest) and adapter.last_model_digest == snapshot.get(
                "model_digest"
            )
        except (RegistryRuntimeError, AdapterError, httpx.HTTPError, TimeoutError, ValueError):
            return False

    async def probe(self, profile_id: str) -> dict[str, Any]:
        """Probe ``GET /models`` and persist only a sanitized health state."""

        safe_id = _safe_profile_id(profile_id)
        if self.pool is None:
            return {"profile_id": safe_id, "status": "not_configured", "health": "unknown"}
        try:
            profile = await self._load_profile(profile_id)
        except Exception:
            return {"profile_id": safe_id, "status": "unavailable", "health": "unknown"}
        if profile is None:
            return {"profile_id": safe_id, "status": "not_configured", "health": "unknown"}

        base = {"profile_id": safe_id, "model_id": profile.model_id}
        if not profile.provider_approved:
            return await self._probe_health_result(profile, base, "unapproved", "unknown")
        try:
            stage = next(iter(sorted(profile.capabilities)), "answer")
            validate_profile(profile, self.mode, self.policy, stage)
        except PolicyError:
            return await self._probe_health_result(profile, base, "denied", "unknown")
        except ProfileValidationError:
            return await self._probe_health_result(profile, base, "unsupported", "unknown")

        token = self.policy.local_ai_token
        adapter: OpenAICompatibleAdapter
        if _uses_ollama_native(profile, stage):
            adapter = OllamaLocalAdapter(
                timeout_seconds=self.policy.timeout_seconds,
                max_response_bytes=self.policy.max_response_bytes,
                max_tokens=self.policy.max_tokens,
                api_key=token,
                transport=self.transport,
                http_client=self._get_http_client(),
            )
        else:
            adapter = OpenAICompatibleAdapter(
                timeout_seconds=self.policy.timeout_seconds,
                max_response_bytes=self.policy.max_response_bytes,
                max_tokens=self.policy.max_tokens,
                api_key=token,
                transport=self.transport,
                http_client=self._get_http_client(),
            )
        try:
            advertised = await adapter.list_models(profile)
        except (AdapterError, httpx.HTTPError, TimeoutError):
            return await self._probe_health_result(profile, base, "unhealthy", "unhealthy")
        if not model_advertised(advertised, profile.model_id):
            return await self._probe_health_result(profile, base, "unhealthy", "unhealthy")
        if stage == "ocr" and isinstance(adapter, OllamaLocalAdapter):
            try:
                show_info = await adapter.show_model(profile)
                if not OllamaLocalAdapter.supports_vision(show_info):
                    return await self._probe_health_result(
                        profile, base, "vision_unsupported", "unhealthy"
                    )
                probe_content = await adapter.generate_vision(
                    image_png=synthetic_ocr_probe_png(),
                    prompt=OCR_PROBE_PROMPT,
                    schema=OCR_PROBE_SCHEMA,
                    profile=profile,
                )
                if not valid_ocr_probe(probe_content):
                    return await self._probe_health_result(
                        profile, base, "ocr_probe_mismatch", "unhealthy"
                    )
            except (AdapterError, httpx.HTTPError, TimeoutError):
                return await self._probe_health_result(profile, base, "unhealthy", "unhealthy")
        # A successful probe is the administrator's signal that the server is back.
        self._cooldown_until.pop(self._cooldown_key(profile), None)
        return await self._probe_health_result(profile, base, "ready", "ready")

    async def _probe_health_result(
        self,
        profile: ModelProfile,
        base: dict[str, Any],
        status: str,
        health: str,
    ) -> dict[str, Any]:
        if not await self._set_health(profile, health):
            return {**base, "status": "config_changed", "health": "unknown"}
        return {**base, "status": status, "health": health}

    async def _load_plan(self, stage: str) -> _StagePlan | None:
        if stage not in STAGES:
            return None
        async with self.pool.acquire() as connection:
            candidates = await self._load_route(connection, stage)
            if not candidates and stage == "report":
                candidates = await self._load_route(connection, "summarize")
            if not candidates:
                return None
            policy_row = await connection.fetchrow(
                """/* stage policy */
                   SELECT max_attempts, max_output_tokens, timeout_seconds, max_concurrency
                   FROM stage_policies WHERE mode = $1 AND stage = $2 LIMIT 1""",
                self.mode.value,
                stage,
            )
        return _StagePlan(candidates, self._stage_policy(policy_row, stage=stage))

    def _stage_policy(self, row: Mapping[str, Any] | None, *, stage: str = "answer") -> StagePolicy:
        default = StagePolicy(
            max_attempts=1 if stage == "ocr" else self.attempt_limit,
            stage=stage,
        )
        if row is None:
            return default
        try:
            timeout = _optional_number(row.get("timeout_seconds"))
            return StagePolicy(
                max_attempts=int(
                    row.get("max_attempts") or (1 if stage == "ocr" else self.attempt_limit)
                ),
                max_output_tokens=row.get("max_output_tokens"),
                timeout_seconds=timeout,
                max_concurrency=row.get("max_concurrency"),
                stage=stage,
            )
        except (TypeError, ValueError):
            return default

    async def _load_candidates(self, stage: str = "answer") -> list[ModelProfile]:
        async with self.pool.acquire() as connection:
            return await self._load_route(connection, stage)

    async def _load_route(self, connection: Any, stage: str) -> list[ModelProfile]:
        route = await connection.fetchrow(
            """/* registry route */
               SELECT mp.profile_key AS profile_key, sr.fallback AS route_fallback
               FROM stage_routes sr
               JOIN model_profiles mp ON mp.id = sr.profile_id
               WHERE sr.mode = $1 AND sr.stage = $2
               LIMIT 1""",
            self.mode.value,
            stage,
        )
        if route is None:
            return []
        primary_id = route.get("profile_key") or route.get("profile_id")
        if not isinstance(primary_id, str) or not primary_id:
            return []
        primary_row = await self._fetch_profile(connection, primary_id)
        if primary_row is None:
            return []
        try:
            primary = _profile_from_row(primary_row)
        except ProfileValidationError:
            return []
        candidates = [primary]
        primary_zone = primary.privacy_zone
        pending: deque[str] = deque(
            _strings(route.get("route_fallback", route.get("fallback")))[:_MAX_CANDIDATES]
        )
        pending.extend(primary.fallback[:_MAX_CANDIDATES])
        seen = {primary.profile_id}
        examined = 1
        while pending and examined < _MAX_CANDIDATES:
            profile_id = pending.popleft()
            examined += 1
            if profile_id in seen:
                continue
            seen.add(profile_id)
            row = await self._fetch_profile(connection, profile_id)
            if row is None:
                continue
            try:
                candidate = _profile_from_row(row)
            except ProfileValidationError:
                continue
            if candidate.privacy_zone != primary_zone:
                continue
            candidates.append(candidate)
            pending.extend(candidate.fallback[:_MAX_CANDIDATES])
        return candidates

    async def _load_profile(self, profile_id: str) -> ModelProfile | None:
        async with self.pool.acquire() as connection:
            row = await self._fetch_profile(connection, profile_id)
        if row is None:
            return None
        try:
            return _profile_from_row(row)
        except ProfileValidationError:
            return None

    @staticmethod
    async def _fetch_profile(connection: Any, profile_id: str) -> Mapping[str, Any] | None:
        row = await connection.fetchrow(
            """/* registry profile */
               SELECT mp.profile_key, p.adapter, p.endpoint, p.approved AS provider_approved,
                      mp.model_id, mp.revision, mp.capabilities, mp.privacy_zone,
                      mp.params, mp.fallback, mp.health
               FROM model_profiles mp
               JOIN providers p ON p.id = mp.provider_id
               WHERE mp.profile_key = $1
               LIMIT 1""",
            profile_id,
        )
        if row is None:
            return None
        return cast(Mapping[str, Any], row)

    async def _set_health(self, profile: ModelProfile, health: str) -> bool:
        if self.pool is None:
            return False
        try:
            async with self.pool.acquire() as connection:
                status = await connection.execute(
                    """UPDATE model_profiles AS mp
                       SET health = $1
                       FROM providers AS p
                       WHERE mp.provider_id = p.id
                         AND mp.profile_key = $2
                         AND mp.model_id = $3
                         AND mp.revision = $4
                         AND p.endpoint = $5
                         AND p.adapter = $6
                         AND p.approved = $7""",
                    health,
                    profile.profile_id,
                    profile.model_id,
                    profile.revision,
                    profile.endpoint,
                    profile.adapter,
                    profile.provider_approved,
                )
                return isinstance(status, str) and status.rsplit(" ", 1)[-1] == "1"
        except Exception:
            return False


__all__ = [
    "EndpointPolicy",
    "GenerationOutcome",
    "PolicyError",
    "ProfileValidationError",
    "RegistryRuntime",
    "RegistryRuntimeError",
    "VisionGenerationOutcome",
    "validate_profile",
]
