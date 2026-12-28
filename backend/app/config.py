"""Runtime configuration.

All installation paths and AI routing values are configuration, never code defaults.
The production application requires PostgreSQL; the in-memory store is available only
for unit tests or an explicitly enabled development POC.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def stored_pdf_limit(settings: Settings) -> int:
    """Older deployments use the upload limit for reads as well."""
    return getattr(settings, "max_stored_pdf_bytes", None) or settings.max_upload_bytes


@dataclass(frozen=True)
class Settings:
    database_url: str | None
    programs_root: str | None
    operating_mode: str
    llm_attempt_budget: int
    session_ttl_seconds: int
    retention_approved: bool
    dev_allow_in_memory_store: bool
    allowed_origins: tuple[str, ...]
    max_upload_bytes: int = 32 * 1024 * 1024
    max_stored_pdf_bytes: int | None = None
    max_preview_pages: int = 200
    document_store_root: str | None = None
    auth_ttl_seconds: int = 8 * 60 * 60
    query_timeout_seconds: float = 45
    pdf_timeout_seconds: float = 120
    search_statement_timeout_ms: int = 8000
    search_rate_limit_per_minute: int = 30
    search_max_page_depth: int = 1000
    search_count_cap: int = 8000
    db_pool_min_size: int = 2
    db_pool_max_size: int = 16
    bg_db_pool_max_size: int = 4
    search_slots: int = 8
    search_queue_wait_seconds: float = 3.0
    auth_slots: int = 8
    pdf_serve_slots: int = 16
    ai_expand_on_search: bool = False
    chat_rerank_enabled: bool = False
    embed_text_chars: int = 2000
    state_store_url: str | None = None
    max_chat_sessions: int = 2000
    max_result_sets: int = 2000
    max_synthesis_states: int = 1000
    # Directory with the built web app (index.html). When set, the backend serves
    # it on the same origin as the API so LAN users need only one URL.
    web_root: str | None = None
    # G2 comprehensive search (design §6): semantic cap N and relative threshold,
    # rerank batch limits, lifetime of a fixed result set, concept threshold.
    semantic_top_n: int = 200
    semantic_relative_threshold: float = 0.8
    rerank_top_n: int = 40
    rerank_batch_size: int = 10
    # Reranking is opt-in: pure RRF is the default of "Tìm toàn diện" (G5 benchmark, 07/11/2026).
    # A request may still ask for it ("rerank": true); this value is used when it does not say.
    rerank_default: bool = False
    result_set_ttl_seconds: int = 1800
    concept_min_terms: int = 1
    # Experimental reranker (G5 benchmark). "llm" is the Registry stage "rerank";
    # "cross_encoder" calls the local Qwen3-Reranker service on a loopback address.
    rerank_backend: str = "llm"
    cross_encoder_url: str | None = None
    cross_encoder_timeout_seconds: float = 5.0
    cross_encoder_instruction: str | None = None
    # G5: background worker of the API process that runs embedding rebuild jobs
    # queued from the Admin Portal.  Turn off only on extra API processes.
    embedding_worker_enabled: bool = True
    ocr_ai_enabled: bool = False
    # Phase 2 conflict scan worker and bounded screening limits.
    conflict_scan_max_documents: int = 20
    conflict_scan_max_pairs: int = 120
    conflict_scan_max_ai_pairs: int = 25
    conflict_scan_max_queued: int = 10
    conflict_scan_ttl_hours: int = 168
    conflict_scan_ai_timeout_seconds: float = 25.0
    conflict_scan_worker_enabled: bool = True
    # Security classification, clearance session bounds, and at-rest encryption.
    max_ai_classification_rank: int = 3
    secret_idle_timeout_seconds: int = 900
    secret_auth_ttl_seconds: int = 4 * 60 * 60
    document_encryption_enabled: bool = True
    document_kek_secret: str | None = field(default=None, repr=False)
    # Mandatory transport security for LAN deployments (no plaintext HTTP fallback).
    require_https: bool = False
    tls_certfile: str | None = None
    tls_keyfile: str | None = None

    @classmethod
    def from_env(cls) -> Settings:
        origins = tuple(
            item.strip()
            for item in os.getenv(
                "EVIDENCE_ALLOWED_ORIGINS",
                "http://127.0.0.1:1420,http://localhost:1420,http://127.0.0.1:8000",
            ).split(",")
            if item.strip()
        )
        return cls(
            database_url=os.getenv("DATABASE_URL"),
            programs_root=os.getenv("EVIDENCE_PROGRAMS_ROOT"),
            operating_mode=os.getenv("AI_OPERATING_MODE", "LOCAL").upper(),
            llm_attempt_budget=int(os.getenv("LLM_ATTEMPT_BUDGET", "2")),
            session_ttl_seconds=int(os.getenv("SESSION_TTL_SECONDS", "1800")),
            retention_approved=os.getenv("RETENTION_POLICY_APPROVED", "false").lower()
            in {"1", "true", "yes"},
            dev_allow_in_memory_store=os.getenv("DEV_ALLOW_IN_MEMORY_STORE", "false").lower()
            in {"1", "true", "yes"},
            allowed_origins=origins,
            max_upload_bytes=int(os.getenv("EVIDENCE_MAX_UPLOAD_BYTES", str(32 * 1024 * 1024))),
            max_stored_pdf_bytes=(int(os.environ["EVIDENCE_MAX_STORED_PDF_BYTES"])
                                  if os.getenv("EVIDENCE_MAX_STORED_PDF_BYTES") else None),
            max_preview_pages=int(os.getenv("EVIDENCE_MAX_PREVIEW_PAGES", "200")),
            document_store_root=os.getenv("EVIDENCE_DOCUMENT_STORE_ROOT"),
            auth_ttl_seconds=int(os.getenv("EVIDENCE_AUTH_TTL_SECONDS", str(8 * 60 * 60))),
            query_timeout_seconds=float(os.getenv("EVIDENCE_QUERY_TIMEOUT_SECONDS", "45")),
            pdf_timeout_seconds=float(os.getenv("EVIDENCE_PDF_TIMEOUT_SECONDS", "120")),
            search_statement_timeout_ms=int(
                os.getenv("EVIDENCE_SEARCH_STATEMENT_TIMEOUT_MS", "8000")
            ),
            search_rate_limit_per_minute=int(
                os.getenv("EVIDENCE_SEARCH_RATE_PER_MINUTE", "30")
            ),
            search_max_page_depth=int(os.getenv("EVIDENCE_SEARCH_MAX_PAGE_DEPTH", "1000")),
            search_count_cap=int(os.getenv("EVIDENCE_SEARCH_COUNT_CAP", "8000")),
            db_pool_min_size=int(os.getenv("EVIDENCE_DB_POOL_MIN", "2")),
            db_pool_max_size=int(os.getenv("EVIDENCE_DB_POOL_MAX", "16")),
            bg_db_pool_max_size=int(os.getenv("EVIDENCE_BG_DB_POOL_MAX", "4")),
            search_slots=int(os.getenv("EVIDENCE_SEARCH_SLOTS", "8")),
            search_queue_wait_seconds=float(
                os.getenv("EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS", "3.0")
            ),
            auth_slots=int(os.getenv("EVIDENCE_AUTH_SLOTS", "8")),
            pdf_serve_slots=int(os.getenv("EVIDENCE_PDF_SERVE_SLOTS", "16")),
            ai_expand_on_search=os.getenv("EVIDENCE_AI_EXPAND_ON_SEARCH", "false")
            .strip().lower() in {"1", "true", "yes"},
            chat_rerank_enabled=os.getenv("EVIDENCE_CHAT_RERANK_ENABLED", "false")
            .strip().lower() in {"1", "true", "yes"},
            embed_text_chars=int(os.getenv("EVIDENCE_EMBED_TEXT_CHARS", "2000")),
            state_store_url=os.getenv("EVIDENCE_STATE_STORE_URL") or None,
            max_chat_sessions=int(os.getenv("EVIDENCE_MAX_CHAT_SESSIONS", "2000")),
            max_result_sets=int(os.getenv("EVIDENCE_MAX_RESULT_SETS", "2000")),
            max_synthesis_states=int(os.getenv("EVIDENCE_MAX_SYNTHESIS_STATES", "1000")),
            web_root=os.getenv("EVIDENCE_WEB_ROOT") or None,
            semantic_top_n=int(os.getenv("EVIDENCE_SEMANTIC_TOP_N", "200")),
            semantic_relative_threshold=float(
                os.getenv("EVIDENCE_SEMANTIC_RELATIVE_THRESHOLD", "0.8")
            ),
            rerank_top_n=int(os.getenv("EVIDENCE_RERANK_TOP_N", "40")),
            rerank_batch_size=int(os.getenv("EVIDENCE_RERANK_BATCH_SIZE", "10")),
            rerank_default=os.getenv("EVIDENCE_RERANK_DEFAULT", "false").strip().lower()
            in {"1", "true", "yes"},
            result_set_ttl_seconds=int(os.getenv("EVIDENCE_RESULT_SET_TTL_SECONDS", "1800")),
            concept_min_terms=int(os.getenv("EVIDENCE_CONCEPT_MIN_TERMS", "1")),
            rerank_backend=os.getenv("EVIDENCE_RERANK_BACKEND", "llm").strip().lower(),
            cross_encoder_url=os.getenv("EVIDENCE_CROSS_ENCODER_URL") or None,
            cross_encoder_timeout_seconds=float(
                os.getenv("EVIDENCE_CROSS_ENCODER_TIMEOUT_SECONDS", "5.0")
            ),
            cross_encoder_instruction=os.getenv("EVIDENCE_CROSS_ENCODER_INSTRUCTION") or None,
            embedding_worker_enabled=os.getenv("EVIDENCE_EMBEDDING_WORKER", "true")
            .strip().lower() not in {"0", "false", "no"},
            ocr_ai_enabled=os.getenv("EVIDENCE_OCR_AI_ENABLED", "false")
            .strip().lower() not in {"0", "false", "no"},
            conflict_scan_max_documents=int(
                os.getenv("EVIDENCE_CONFLICT_SCAN_MAX_DOCUMENTS", "20")
            ),
            conflict_scan_max_pairs=int(os.getenv("EVIDENCE_CONFLICT_SCAN_MAX_PAIRS", "120")),
            conflict_scan_max_ai_pairs=int(
                os.getenv("EVIDENCE_CONFLICT_SCAN_MAX_AI_PAIRS", "25")
            ),
            conflict_scan_max_queued=int(os.getenv("EVIDENCE_CONFLICT_SCAN_MAX_QUEUED", "10")),
            conflict_scan_ttl_hours=int(os.getenv("EVIDENCE_CONFLICT_SCAN_TTL_HOURS", "168")),
            conflict_scan_ai_timeout_seconds=float(
                os.getenv("EVIDENCE_CONFLICT_SCAN_AI_TIMEOUT_SECONDS", "25.0")
            ),
            conflict_scan_worker_enabled=os.getenv("EVIDENCE_CONFLICT_SCAN_WORKER", "true")
            .strip().lower() not in {"0", "false", "no"},
            max_ai_classification_rank=int(
                os.getenv("EVIDENCE_MAX_AI_CLASSIFICATION_RANK", "3")
            ),
            secret_idle_timeout_seconds=int(
                os.getenv("EVIDENCE_SECRET_IDLE_TIMEOUT_SECONDS", "900")
            ),
            secret_auth_ttl_seconds=int(
                os.getenv("EVIDENCE_SECRET_AUTH_TTL_SECONDS", str(4 * 60 * 60))
            ),
            document_encryption_enabled=os.getenv(
                "EVIDENCE_DOCUMENT_ENCRYPTION_ENABLED", "true"
            ).strip().lower() not in {"0", "false", "no"},
            document_kek_secret=os.getenv("EVIDENCE_DOCUMENT_KEK") or None,
            require_https=os.getenv("EVIDENCE_REQUIRE_HTTPS", "false").strip().lower()
            in {"1", "true", "yes"},
            tls_certfile=os.getenv("EVIDENCE_TLS_CERTFILE") or None,
            tls_keyfile=os.getenv("EVIDENCE_TLS_KEYFILE") or None,
        )

    def validate_runtime(self) -> None:
        if self.operating_mode != "LOCAL":
            raise ValueError("AI_OPERATING_MODE must be LOCAL")
        # Server default for stages without a configured policy (ADR-007).
        if self.llm_attempt_budget < 1 or self.llm_attempt_budget > 10:
            raise ValueError("LLM_ATTEMPT_BUDGET must be between 1 and 10")
        if not 60 <= self.auth_ttl_seconds <= 30 * 24 * 60 * 60:
            raise ValueError("EVIDENCE_AUTH_TTL_SECONDS must be between 60 and 2592000")
        if self.max_stored_pdf_bytes is not None and self.max_stored_pdf_bytes < 1:
            raise ValueError("EVIDENCE_MAX_STORED_PDF_BYTES must be positive")
        if self.max_upload_bytes < 1 or self.max_preview_pages < 1:
            raise ValueError("PDF preview limits must be positive")
        if not 1 <= self.session_ttl_seconds <= 86400:
            raise ValueError("SESSION_TTL_SECONDS must be between 1 and 86400")
        if not 100 <= self.search_statement_timeout_ms <= 60000:
            raise ValueError("search statement timeout must be 100..60000 ms")
        if not 1 <= self.search_rate_limit_per_minute <= 600:
            raise ValueError("search rate limit must be 1..600 per minute")
        if not 50 <= self.search_max_page_depth <= 10000:
            raise ValueError("search page depth must be 50..10000")
        if not 500 <= self.search_count_cap <= 100000:
            raise ValueError("search count cap must be 500..100000 clauses")
        if not 1 <= self.semantic_top_n <= 2000 or not 0 <= self.semantic_relative_threshold <= 1:
            raise ValueError("semantic search limits are invalid")
        if not 0 <= self.rerank_top_n <= 200 or not 1 <= self.rerank_batch_size <= 50:
            raise ValueError("rerank limits are invalid")
        if self.rerank_backend not in {"llm", "cross_encoder"}:
            raise ValueError("EVIDENCE_RERANK_BACKEND must be llm or cross_encoder")
        if self.rerank_backend == "cross_encoder":
            from .storage.cross_encoder import validate_loopback_url

            if not self.cross_encoder_url:
                raise ValueError("EVIDENCE_CROSS_ENCODER_URL is required for cross_encoder")
            validate_loopback_url(self.cross_encoder_url)
            if not 1 <= self.cross_encoder_timeout_seconds <= 600:
                raise ValueError("cross-encoder timeout must be 1..600 seconds")
        if not 60 <= self.result_set_ttl_seconds <= 86400 or not 0 <= self.concept_min_terms <= 20:
            raise ValueError("result set or concept limits are invalid")
        if not 0 < self.query_timeout_seconds <= 300 or not 0 < self.pdf_timeout_seconds <= 600:
            raise ValueError("Operation timeouts must be positive and bounded")
        if not 2 <= self.conflict_scan_max_documents <= 200:
            raise ValueError("conflict_scan_max_documents must be between 2 and 200")
        if not 1 <= self.conflict_scan_max_pairs <= 1000:
            raise ValueError("conflict_scan_max_pairs must be between 1 and 1000")
        if not 0 <= self.conflict_scan_max_ai_pairs <= 200:
            raise ValueError("conflict_scan_max_ai_pairs must be between 0 and 200")
        if not 1 <= self.conflict_scan_max_queued <= 100:
            raise ValueError("conflict_scan_max_queued must be between 1 and 100")
        if not 1 <= self.conflict_scan_ttl_hours <= 24 * 365:
            raise ValueError("conflict_scan_ttl_hours must be between 1 and 8760")
        if not 0 < self.conflict_scan_ai_timeout_seconds <= 30.0:
            raise ValueError("conflict_scan_ai_timeout_seconds must be between 0 and 30")
        if not 0 <= self.max_ai_classification_rank <= 3:
            raise ValueError("EVIDENCE_MAX_AI_CLASSIFICATION_RANK must be between 0 and 3")
        if not 60 <= self.secret_idle_timeout_seconds <= 86400:
            raise ValueError("EVIDENCE_SECRET_IDLE_TIMEOUT_SECONDS must be between 60 and 86400")
        if not 60 <= self.secret_auth_ttl_seconds <= 30 * 24 * 60 * 60:
            raise ValueError("EVIDENCE_SECRET_AUTH_TTL_SECONDS must be between 60 and 2592000")
        if self.document_store_root:
            store = Path(self.document_store_root)
            if not store.is_absolute():
                raise ValueError("EVIDENCE_DOCUMENT_STORE_ROOT must be absolute")
        if self.web_root:
            web = Path(self.web_root)
            if not web.is_absolute() or not (web / "index.html").is_file():
                raise ValueError(
                    "EVIDENCE_WEB_ROOT must be an absolute directory containing index.html"
                )
        if bool(self.tls_certfile) != bool(self.tls_keyfile):
            raise ValueError(
                "EVIDENCE_TLS_CERTFILE and EVIDENCE_TLS_KEYFILE must both be set together"
            )
        if self.require_https and (not self.tls_certfile or not self.tls_keyfile):
            raise ValueError(
                "EVIDENCE_REQUIRE_HTTPS=true requires "
                "EVIDENCE_TLS_CERTFILE and EVIDENCE_TLS_KEYFILE"
            )
        if self.tls_certfile and self.tls_keyfile:
            from .tls import validate_tls_pair

            validate_tls_pair(Path(self.tls_certfile), Path(self.tls_keyfile))
        if not self.database_url and not self.dev_allow_in_memory_store:
            raise RuntimeError(
                "DATABASE_URL is required; set DEV_ALLOW_IN_MEMORY_STORE=true only for a local POC"
            )
