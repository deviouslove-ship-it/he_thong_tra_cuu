"""Progress tracking and runtime ETA estimation for Report Synthesis runs."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

ReportPhase = Literal[
    "preparing",
    "extracting",
    "ai_map",
    "ai_reduce",
    "verifying",
    "completed",
    "cancelled",
    "failed",
]
EtaBasis = Literal["history", "live", "deterministic", "default"]

_DEFAULT_DET_SEC_PER_SOURCE = 0.25
_SUGGEST_FAST_MODE_THRESHOLD_SECONDS = 300


def compute_eta_range(
    remaining_seconds: float | None,
    basis: EtaBasis,
) -> tuple[int | None, int | None]:
    """Convert a point estimate (seconds) into an honest [min, max] interval."""
    if remaining_seconds is None or not math.isfinite(remaining_seconds) or remaining_seconds <= 0:
        return None, None
    spread = 0.20 if basis in {"live", "history"} else 0.25
    if basis == "deterministic":
        low = max(1, int(math.floor(remaining_seconds)))
        high = max(low + 1, int(math.ceil(remaining_seconds * 1.6)) + 1)
        return low, high
    low = max(1, int(math.floor(remaining_seconds * (1.0 - spread))))
    high = max(low, int(math.ceil(remaining_seconds * (1.0 + spread))))
    return low, high


def estimate_before_run(
    *,
    source_count: int,
    use_ai: bool,
    per_call_seconds: float,
    basis: EtaBasis,
    ai_available: bool,
    planned_ai_calls: int | None = None,
) -> dict[str, Any]:
    """Estimate total runtime before starting a report synthesis run."""
    n = max(1, int(source_count))
    effective_ai = use_ai and ai_available
    if not effective_ai:
        det_total = max(1.0, n * _DEFAULT_DET_SEC_PER_SOURCE + 0.6)
        eta_min, eta_max = compute_eta_range(det_total, "deterministic")
        return {
            "source_count": n,
            "use_ai": use_ai,
            "ai_available": ai_available,
            "eta_min_seconds": eta_min,
            "eta_max_seconds": eta_max,
            "eta_basis": "deterministic",
            "per_call_seconds": None,
            "planned_ai_calls": 0,
            "suggest_fast_mode": False,
        }

    # Estimate expected AI calls: compact runs skip per-source map or only map a subset,
    # while worst-case long runs map each source + 1..k reduce steps.
    calls = planned_ai_calls if planned_ai_calls is not None else (n + max(1, (n + 3) // 4))
    calls = max(1, calls)
    total_sec = calls * max(1.0, per_call_seconds) + n * _DEFAULT_DET_SEC_PER_SOURCE
    eta_min, eta_max = compute_eta_range(total_sec, basis)
    return {
        "source_count": n,
        "use_ai": True,
        "ai_available": True,
        "eta_min_seconds": eta_min,
        "eta_max_seconds": eta_max,
        "eta_basis": basis,
        "per_call_seconds": round(per_call_seconds, 1),
        "planned_ai_calls": calls,
        "suggest_fast_mode": bool(
            eta_max is not None and eta_max >= _SUGGEST_FAST_MODE_THRESHOLD_SECONDS
        ),
    }


@dataclass
class RunProgressTracker:
    """Tracks phase transitions, real step durations, and live ETA for one run."""

    total_sources: int
    ai_active: bool
    prior_ai_seconds: float = 35.0
    prior_basis: EtaBasis = "default"
    planned_ai_maps: int = 0
    planned_ai_reduces: int = 0
    started_mono: float = field(default_factory=time.monotonic)
    step_started_mono: float = field(default_factory=time.monotonic)
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    step_started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    phase: ReportPhase = "preparing"
    phase_label: str = "Đang chuẩn bị nguồn tài liệu…"
    extracted_sources: int = 0
    completed_ai_maps: int = 0
    completed_ai_reduces: int = 0
    ai_call_durations: list[float] = field(default_factory=list)
    det_durations: list[float] = field(default_factory=list)
    current_step_expected: float | None = None

    def avg_ai_seconds(self) -> tuple[float, EtaBasis]:
        if self.ai_call_durations:
            live_avg = sum(self.ai_call_durations) / len(self.ai_call_durations)
            return max(1.0, live_avg), "live"
        return max(1.0, self.prior_ai_seconds), self.prior_basis

    def avg_det_seconds(self) -> float:
        if self.det_durations:
            return max(0.05, sum(self.det_durations) / len(self.det_durations))
        return _DEFAULT_DET_SEC_PER_SOURCE

    def enter_phase(
        self,
        phase: ReportPhase,
        label: str,
        *,
        expected_step_seconds: float | None = None,
    ) -> None:
        self.phase = phase
        self.phase_label = label
        self.step_started_mono = time.monotonic()
        self.step_started_at = datetime.now(UTC)
        self.current_step_expected = expected_step_seconds

    def record_source_extracted(self, duration_seconds: float) -> None:
        self.extracted_sources += 1
        if duration_seconds > 0:
            self.det_durations.append(duration_seconds)

    def record_ai_call(self, duration_seconds: float, *, kind: Literal["map", "reduce"]) -> None:
        if duration_seconds > 0:
            self.ai_call_durations.append(duration_seconds)
        if kind == "map":
            self.completed_ai_maps += 1
        else:
            self.completed_ai_reduces += 1

    def set_reduce_plan(self, planned_reduces: int) -> None:
        self.planned_ai_reduces = max(0, planned_reduces)

    def disable_ai(self) -> None:
        self.ai_active = False
        self.planned_ai_maps = self.completed_ai_maps
        self.planned_ai_reduces = self.completed_ai_reduces
        self.current_step_expected = max(0.5, self.avg_det_seconds())

    def remaining_estimate(self) -> tuple[float | None, EtaBasis, bool]:
        if self.phase in {"completed", "cancelled", "failed"}:
            return None, "deterministic", False
        step_elapsed = max(0.0, time.monotonic() - self.step_started_mono)
        overrun = bool(
            self.current_step_expected is not None
            and self.current_step_expected > 0
            and step_elapsed > self.current_step_expected * 1.15
        )

        det_per = self.avg_det_seconds()
        rem_extract = max(0, self.total_sources - self.extracted_sources)
        if not self.ai_active:
            rem = rem_extract * det_per + 0.5
            return max(1.0, rem), "deterministic", overrun

        ai_per, basis = self.avg_ai_seconds()
        rem_maps = max(0, self.planned_ai_maps - self.completed_ai_maps)
        rem_reduces = max(0, self.planned_ai_reduces - self.completed_ai_reduces)
        total_rem_ai_calls = rem_maps + rem_reduces

        if total_rem_ai_calls == 0:
            rem = max(0.5, rem_extract * det_per + 0.4)
            return rem, "deterministic", overrun

        # Subtract elapsed time in the active AI call while keeping at least 15% of that call
        # if it hasn't finished yet (so ETA never hits zero prematurely).
        in_ai_step = self.phase in {"ai_map", "ai_reduce"}
        active_credit = min(step_elapsed, ai_per * 0.85) if in_ai_step else 0.0
        rem = max(1.0, total_rem_ai_calls * ai_per - active_credit + rem_extract * det_per + 0.5)
        return rem, basis, overrun

    def apply_to_run(
        self,
        run: Any,
        *,
        progress_done: int | None = None,
        progress_total: int | None = None,
    ) -> None:
        now_mono = time.monotonic()
        elapsed = max(0.0, now_mono - self.started_mono)
        rem, basis, overrun = self.remaining_estimate()
        eta_min, eta_max = compute_eta_range(rem, basis)

        run.phase = self.phase
        run.phase_label = self.phase_label
        run.current_step = self.phase_label
        run.started_at = self.started_at
        run.step_started_at = self.step_started_at
        run.elapsed_seconds = round(elapsed, 1)
        run.eta_min_seconds = eta_min
        run.eta_max_seconds = eta_max
        run.eta_basis = basis
        run.overrun = overrun
        run.estimated_step_seconds = (
            round(self.current_step_expected, 1)
            if self.current_step_expected is not None
            else None
        )
        if progress_done is not None:
            run.progress_done = progress_done
        if progress_total is not None:
            run.progress_total = progress_total
