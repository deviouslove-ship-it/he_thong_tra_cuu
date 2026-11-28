"""Model profile types.  Values are configuration, never source defaults."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from hashlib import sha256
from typing import Any


class OperatingMode(StrEnum):
    LOCAL = "LOCAL"


class PrivacyZone(StrEnum):
    INTERNAL = "internal"
    RESTRICTED = "restricted"


@dataclass(frozen=True)
class ModelProfile:
    profile_id: str
    adapter: str
    endpoint: str
    model_id: str
    capabilities: frozenset[str]
    privacy_zone: PrivacyZone
    revision: str
    fallback: tuple[str, ...] = ()
    params: dict[str, Any] = field(default_factory=dict)
    # Provider approval and health are persisted beside the profile.  Defaults
    # keep the value safe for callers that construct profiles in memory.
    provider_approved: bool = False
    health: str = "unknown"


def profile_fingerprint(profile: ModelProfile) -> str:
    """Identify the model configuration independently of a mutable profile label."""
    payload = {
        "profile_id": profile.profile_id,
        "adapter": profile.adapter,
        "endpoint": profile.endpoint,
        "model_id": profile.model_id,
        "revision": profile.revision,
        "params": profile.params,
        "capabilities": sorted(profile.capabilities),
        "privacy_zone": profile.privacy_zone,
    }
    return sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
