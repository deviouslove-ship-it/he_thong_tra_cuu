"""RAM-only per-principal temporary upload & report synthesis run store."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal
from uuid import uuid4

from .extractors import MAX_TEMP_FILE_BYTES, ExtractedTempSource

MAX_REPORT_SOURCES: Final = 20
MAX_TEMP_FILES_PER_PRINCIPAL: Final = 20
MAX_RUNS_PER_PRINCIPAL: Final = 20
DEFAULT_TTL_SECONDS: Final = 3600

ReportRunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


@dataclass
class TempUploadRecord:
    """In-memory temporary file belonging strictly to one user session."""

    file_id: str
    principal_id: str
    extracted: ExtractedTempSource
    uploaded_at: datetime
    expires_at: datetime

    def to_summary(self) -> dict[str, Any]:
        return {
            "file_id": self.file_id,
            "filename": self.extracted.filename,
            "file_format": self.extracted.file_format,
            "size_bytes": self.extracted.size_bytes,
            "section_count": len(self.extracted.sections),
            "table_count": self.extracted.table_count,
            "char_count": self.extracted.char_count,
            "warnings": list(self.extracted.warnings),
            "uploaded_at": self.uploaded_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
        }


@dataclass
class ReportRunRecord:
    """In-memory state for one report synthesis run owned by one principal."""

    run_id: str
    principal_id: str
    prompt: str
    include_proposals: bool
    source_count: int
    system_source_count: int
    temp_source_count: int
    use_ai: bool = True
    status: ReportRunStatus = "queued"
    progress_done: int = 0
    progress_total: int = 0
    current_step: str = "Đang chuẩn bị nguồn tài liệu…"
    phase: str = "preparing"
    phase_label: str = "Đang chuẩn bị nguồn tài liệu…"
    started_at: datetime | None = None
    step_started_at: datetime | None = None
    elapsed_seconds: float = 0.0
    eta_min_seconds: int | None = None
    eta_max_seconds: int | None = None
    eta_basis: str = "default"
    overrun: bool = False
    estimated_step_seconds: float | None = None
    result: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    expires_at: datetime = field(
        default_factory=lambda: datetime.now(UTC) + timedelta(seconds=DEFAULT_TTL_SECONDS)
    )
    cancel_requested: bool = False
    task: asyncio.Task[None] | None = None

    def to_view(self, *, include_result: bool = True) -> dict[str, Any]:
        now = datetime.now(UTC)
        elapsed = self.elapsed_seconds
        eta_min = self.eta_min_seconds
        eta_max = self.eta_max_seconds
        overrun = self.overrun
        if self.status in {"queued", "running"} and self.started_at is not None:
            elapsed = max(0.0, (now - self.started_at).total_seconds())
            if self.step_started_at is not None:
                step_elapsed = max(0.0, (now - self.step_started_at).total_seconds())
                if (
                    self.estimated_step_seconds is not None
                    and self.estimated_step_seconds > 0
                    and step_elapsed > self.estimated_step_seconds * 1.15
                ):
                    overrun = True
                if eta_min is not None and eta_max is not None:
                    credit = (
                        min(step_elapsed, self.estimated_step_seconds * 0.85)
                        if self.estimated_step_seconds
                        else min(step_elapsed, max(0.0, float(eta_min) - 1.0))
                    )
                    eta_min = max(1, int(round(eta_min - credit)))
                    eta_max = max(eta_min, int(round(eta_max - credit)))
        elif self.status in {"completed", "failed", "cancelled"}:
            eta_min = None
            eta_max = None
            overrun = False
            if self.started_at is not None and self.completed_at is not None:
                elapsed = max(0.0, (self.completed_at - self.started_at).total_seconds())

        payload: dict[str, Any] = {
            "run_id": self.run_id,
            "prompt": self.prompt,
            "include_proposals": self.include_proposals,
            "use_ai": self.use_ai,
            "source_count": self.source_count,
            "system_source_count": self.system_source_count,
            "temp_source_count": self.temp_source_count,
            "status": self.status,
            "progress_done": self.progress_done,
            "progress_total": self.progress_total,
            "current_step": self.current_step,
            "phase": self.phase,
            "phase_label": self.phase_label,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "step_started_at": self.step_started_at.isoformat() if self.step_started_at else None,
            "elapsed_seconds": round(elapsed, 1),
            "eta_min_seconds": eta_min,
            "eta_max_seconds": eta_max,
            "eta_basis": self.eta_basis,
            "overrun": overrun,
            "estimated_step_seconds": self.estimated_step_seconds,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "expires_at": self.expires_at.isoformat(),
        }
        if include_result:
            payload["result"] = self.result
        return payload


class ReportStore:
    """Strictly per-principal RAM-only store for temporary files and report runs."""

    def __init__(
        self,
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        max_temp_files_per_principal: int = MAX_TEMP_FILES_PER_PRINCIPAL,
        max_runs_per_principal: int = MAX_RUNS_PER_PRINCIPAL,
    ) -> None:
        self._ttl_seconds = max(60, ttl_seconds)
        self._max_temp_files = max(1, max_temp_files_per_principal)
        self._max_runs = max(1, max_runs_per_principal)
        self._temp_files: dict[str, TempUploadRecord] = {}
        self._runs: dict[str, ReportRunRecord] = {}
        self.upload_slots = asyncio.Semaphore(2)
        self.pending_uploads: dict[str, object] = {}

    def _now(self) -> datetime:
        return datetime.now(UTC)

    def purge_expired(self) -> int:
        now = self._now()
        removed = 0
        for fid in [k for k, v in self._temp_files.items() if v.expires_at <= now]:
            self._temp_files.pop(fid, None)
            removed += 1
        for rid in [k for k, v in self._runs.items() if v.expires_at <= now]:
            run = self._runs.pop(rid, None)
            if run is not None and run.task is not None and not run.task.done():
                run.cancel_requested = True
                run.task.cancel()
            removed += 1
        return removed

    def purge_principal(self, principal_id: str) -> None:
        """Erase every temporary file and report run owned by ``principal_id`` (e.g. logout)."""
        self.pending_uploads.pop(principal_id, None)
        for fid in [k for k, v in self._temp_files.items() if v.principal_id == principal_id]:
            self._temp_files.pop(fid, None)
        for rid in [k for k, v in self._runs.items() if v.principal_id == principal_id]:
            run = self._runs.pop(rid, None)
            if run is not None and run.task is not None and not run.task.done():
                run.cancel_requested = True
                run.task.cancel()

    async def close(self) -> None:
        tasks = [
            run.task
            for run in self._runs.values()
            if run.task is not None and not run.task.done()
        ]
        for run in self._runs.values():
            run.cancel_requested = True
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self.pending_uploads.clear()
        self._temp_files.clear()
        self._runs.clear()

    # ---- Temporary personal files -----------------------------------------

    def add_batch(
        self, principal_id: str, batch: list[ExtractedTempSource]
    ) -> list[TempUploadRecord]:
        # Check capacity before the first mutation. No await between validation and commit.
        hashes = {r.extracted.sha256 for r in self.list_temp_files(principal_id)}
        hashes.update(item.sha256 for item in batch)
        if len(hashes) > self._max_temp_files:
            raise ValueError("REPORT_TOO_MANY_TEMP_FILES")
        return [self.add_temp_file(principal_id, item) for item in batch]

    def add_temp_file(self, principal_id: str, extracted: ExtractedTempSource) -> TempUploadRecord:
        self.purge_expired()
        owned = [v for v in self._temp_files.values() if v.principal_id == principal_id]
        # Deduplicate identical uploaded file bytes within the same user's temp workspace.
        for existing in owned:
            if existing.extracted.sha256 == extracted.sha256:
                existing.expires_at = self._now() + timedelta(seconds=self._ttl_seconds)
                return existing
        if len(owned) >= self._max_temp_files:
            raise ValueError("REPORT_TOO_MANY_TEMP_FILES")
        now = self._now()
        record = TempUploadRecord(
            file_id=f"tmp_{uuid4().hex[:16]}",
            principal_id=principal_id,
            extracted=extracted,
            uploaded_at=now,
            expires_at=now + timedelta(seconds=self._ttl_seconds),
        )
        self._temp_files[record.file_id] = record
        return record

    def list_temp_files(self, principal_id: str) -> list[TempUploadRecord]:
        self.purge_expired()
        items = [v for v in self._temp_files.values() if v.principal_id == principal_id]
        items.sort(key=lambda item: item.uploaded_at, reverse=True)
        return items

    def get_temp_file(self, file_id: str, principal_id: str) -> TempUploadRecord | None:
        self.purge_expired()
        record = self._temp_files.get(file_id)
        if record is None or record.principal_id != principal_id:
            return None
        return record

    def delete_temp_file(self, file_id: str, principal_id: str) -> bool:
        record = self.get_temp_file(file_id, principal_id)
        if record is None:
            return False
        self._temp_files.pop(file_id, None)
        return True

    def clear_temp_files(self, principal_id: str) -> int:
        self.pending_uploads.pop(principal_id, None)
        ids = [k for k, v in self._temp_files.items() if v.principal_id == principal_id]
        for fid in ids:
            self._temp_files.pop(fid, None)
        return len(ids)

    # ---- Report synthesis runs --------------------------------------------

    def create_run(
        self,
        *,
        principal_id: str,
        prompt: str,
        include_proposals: bool,
        system_source_count: int,
        temp_source_count: int,
        use_ai: bool = True,
    ) -> ReportRunRecord:
        self.purge_expired()
        owned = [r for r in self._runs.values() if r.principal_id == principal_id]
        if len(owned) >= self._max_runs:
            # Drop oldest finished run for this user to stay within RAM bounds.
            finished = sorted(
                [r for r in owned if r.status in {"completed", "failed", "cancelled"}],
                key=lambda r: r.created_at,
            )
            if not finished:
                raise ValueError("REPORT_TOO_MANY_RUNS")
            self._runs.pop(finished[0].run_id, None)
        now = self._now()
        total_sources = system_source_count + temp_source_count
        run = ReportRunRecord(
            run_id=f"rep_{uuid4().hex[:16]}",
            principal_id=principal_id,
            prompt=prompt,
            include_proposals=include_proposals,
            use_ai=use_ai,
            source_count=total_sources,
            system_source_count=system_source_count,
            temp_source_count=temp_source_count,
            progress_total=total_sources + 1,
            started_at=now,
            step_started_at=now,
            created_at=now,
            expires_at=now + timedelta(seconds=self._ttl_seconds),
        )
        self._runs[run.run_id] = run
        return run

    def get_run(self, run_id: str, principal_id: str) -> ReportRunRecord | None:
        self.purge_expired()
        run = self._runs.get(run_id)
        if run is None or run.principal_id != principal_id:
            return None
        return run

    def list_runs(self, principal_id: str) -> list[ReportRunRecord]:
        self.purge_expired()
        items = [r for r in self._runs.values() if r.principal_id == principal_id]
        items.sort(key=lambda r: r.created_at, reverse=True)
        return items

    def cancel_run(self, run_id: str, principal_id: str) -> ReportRunRecord | None:
        run = self.get_run(run_id, principal_id)
        if run is None:
            return None
        run.cancel_requested = True
        if run.status in {"queued", "running"}:
            run.status = "cancelled"
            run.current_step = "Đã dừng tổng hợp theo yêu cầu."
            run.completed_at = self._now()
            if run.task is not None and not run.task.done():
                run.task.cancel()
        return run

    def delete_run(self, run_id: str, principal_id: str) -> bool:
        run = self.get_run(run_id, principal_id)
        if run is None:
            return False
        if run.task is not None and not run.task.done():
            run.cancel_requested = True
            run.task.cancel()
        self._runs.pop(run_id, None)
        return True


__all__ = [
    "DEFAULT_TTL_SECONDS",
    "MAX_REPORT_SOURCES",
    "MAX_RUNS_PER_PRINCIPAL",
    "MAX_TEMP_FILE_BYTES",
    "MAX_TEMP_FILES_PER_PRINCIPAL",
    "ReportRunRecord",
    "ReportRunStatus",
    "ReportStore",
    "TempUploadRecord",
]
