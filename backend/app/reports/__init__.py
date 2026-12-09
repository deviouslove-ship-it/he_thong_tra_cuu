"""Temporary-file + system-corpus report synthesis package (RAM-only user workspace)."""

from __future__ import annotations

from .engine import PROPOSALS_REFERENCE_NOTICE, ReportService, ReportServiceError
from .extractors import (
    ExtractedTempSource,
    TempSection,
    extract_temp_upload,
)
from .store import (
    DEFAULT_TTL_SECONDS,
    MAX_REPORT_SOURCES,
    MAX_TEMP_FILE_BYTES,
    MAX_TEMP_FILES_PER_PRINCIPAL,
    ReportRunRecord,
    ReportStore,
    TempUploadRecord,
)

__all__ = [
    "DEFAULT_TTL_SECONDS",
    "ExtractedTempSource",
    "MAX_REPORT_SOURCES",
    "MAX_TEMP_FILE_BYTES",
    "MAX_TEMP_FILES_PER_PRINCIPAL",
    "PROPOSALS_REFERENCE_NOTICE",
    "ReportRunRecord",
    "ReportService",
    "ReportServiceError",
    "ReportStore",
    "TempSection",
    "TempUploadRecord",
    "extract_temp_upload",
]
