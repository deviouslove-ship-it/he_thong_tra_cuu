"""Enforce mechanically checkable architecture & security invariants across the repo.

Converts prose rules from ADR-006, ADR-011, ADR-012, docs/threat-model.md, and
backend/app/migrations/README.md into executable CI checks.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND_APP = ROOT / "backend" / "app"
MIGRATIONS_DIR = BACKEND_APP / "migrations"
FRONTEND_SRC = ROOT / "frontend" / "src"

PUBLIC_API_ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/system/mode"),
    }
)

_FORBIDDEN_EXTERNAL_AI_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("external-openai-host", re.compile(r"api\.openai\.com", re.IGNORECASE)),
    ("external-anthropic-host", re.compile(r"api\.anthropic\.com", re.IGNORECASE)),
    (
        "external-gemini-host",
        re.compile(r"generativelanguage\.googleapis\.com", re.IGNORECASE),
    ),
    ("external-groq-host", re.compile(r"api\.groq\.com", re.IGNORECASE)),
    ("external-mistral-host", re.compile(r"api\.mistral\.ai", re.IGNORECASE)),
)

_BTREE_DOC_VER_IDX_RE = re.compile(
    r"CREATE\s+(?:UNIQUE\s+)?INDEX\b[^;]*\bON\s+(?:public\.)?document_nodes\s*"
    r"(?:USING\s+btree\s*)?\(\s*document_version_id\s*\)",
    re.IGNORECASE | re.DOTALL,
)

_RLS_SYSTEM_SET_RE = re.compile(
    r"set_config\s*\(\s*'app\.rls_scope'\s*,\s*'system'",
    re.IGNORECASE,
)

_TAURI_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("tauri-origin", re.compile(r"tauri://", re.IGNORECASE)),
    ("tauri-package", re.compile(r"@tauri-apps/", re.IGNORECASE)),
)

_RAW_HTML_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("dangerouslySetInnerHTML", re.compile(r"\bdangerouslySetInnerHTML\s*=")),
    ("innerHTML-assign", re.compile(r"\.innerHTML\s*=")),
)


def _strip_js_comments(source: str) -> str:
    without_block = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return re.sub(r"//[^\n]*", "", without_block)


def check_migrations() -> list[str]:
    violations: list[str] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name.endswith(".down.sql"):
            continue
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT)
        if _BTREE_DOC_VER_IDX_RE.search(text):
            violations.append(
                f"[ADR-006] {rel}: forbidden single-column b-tree index on "
                "document_nodes(document_version_id)"
            )
        if _RLS_SYSTEM_SET_RE.search(text):
            if "EXCEPTION WHEN OTHERS" not in text.upper():
                violations.append(
                    f"[THREAT-MODEL] {rel}: sets app.rls_scope='system' "
                    "without EXCEPTION WHEN OTHERS restoration guard"
                )
            if "v_prev_scope" not in text and "'user'" not in text:
                violations.append(
                    f"[THREAT-MODEL] {rel}: sets app.rls_scope='system' "
                    "without restoring previous/user scope"
                )
    return violations


def check_local_only_and_web_only() -> list[str]:
    violations: list[str] = []
    for path in sorted(BACKEND_APP.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT)
        for label, pattern in _FORBIDDEN_EXTERNAL_AI_PATTERNS:
            if pattern.search(text):
                violations.append(
                    f"[ADR-011] {rel}: forbidden external AI reference ({label})"
                )
        is_api_v1 = "api" in path.parts and "v1" in path.parts
        if is_api_v1 and _RLS_SYSTEM_SET_RE.search(text):
            violations.append(
                f"[THREAT-MODEL] {rel}: direct app.rls_scope='system' "
                "bypass in API route layer"
            )
        if re.search(r"tauri://", text, re.IGNORECASE):
            violations.append(f"[ADR-012] {rel}: forbidden legacy tauri:// origin")

    for path in sorted(FRONTEND_SRC.rglob("*")):
        if not path.is_file() or path.suffix not in {".ts", ".tsx"}:
            continue
        if ".test." in path.name:
            continue
        raw = path.read_text(encoding="utf-8")
        cleaned = _strip_js_comments(raw)
        rel = path.relative_to(ROOT)
        for label, pattern in _FORBIDDEN_EXTERNAL_AI_PATTERNS:
            if pattern.search(cleaned):
                violations.append(
                    f"[ADR-011] {rel}: forbidden external AI reference ({label})"
                )
        for label, pattern in _TAURI_PATTERNS:
            if pattern.search(cleaned):
                violations.append(
                    f"[ADR-012] {rel}: forbidden legacy Tauri reference ({label})"
                )
        for label, pattern in _RAW_HTML_PATTERNS:
            if pattern.search(cleaned):
                violations.append(
                    f"[XSS] {rel}: forbidden raw HTML injection sink ({label})"
                )
    return violations


def _dependant_has_auth(dependant: Any) -> bool:
    stack = list(getattr(dependant, "dependencies", ()) or ())
    seen: set[int] = set()
    while stack:
        dep = stack.pop()
        if id(dep) in seen:
            continue
        seen.add(id(dep))
        call = getattr(dep, "call", None)
        mod = getattr(call, "__module__", "") or ""
        qual = getattr(call, "__qualname__", "") or ""
        ident = f"{mod}.{qual}".lower()
        if any(
            token in ident
            for token in (
                "get_principal",
                "get_session_user",
                "guards.",
                "require_roles",
                "require_user",
                "require_admin",
                "require_auditor",
                "require_curator",
                "require_reviewer",
                "require_document_",
                "current_principal",
                "authenticated_principal",
                "auth_acl",
            )
        ):
            return True
        stack.extend(getattr(dep, "dependencies", ()) or ())
    return False


def check_api_route_auth() -> list[str]:
    if str(ROOT / "backend") not in sys.path:
        sys.path.insert(0, str(ROOT / "backend"))
    from app.main import app
    from fastapi.routing import APIRoute

    violations: list[str] = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/"):
            continue
        methods = sorted(
            m for m in (route.methods or set()) if m not in {"HEAD", "OPTIONS"}
        )
        for method in methods:
            if (method, route.path) in PUBLIC_API_ALLOWLIST:
                continue
            if not _dependant_has_auth(route.dependant):
                violations.append(
                    f"[THREAT-MODEL] {method} {route.path}: missing auth dependency"
                )
    return violations


def collect_violations() -> list[str]:
    return [
        *check_migrations(),
        *check_local_only_and_web_only(),
        *check_api_route_auth(),
    ]


def main() -> int:
    violations = collect_violations()
    if violations:
        for item in violations:
            print(item, file=sys.stderr)
        print(
            f"architecture invariants FAILED ({len(violations)} violation(s))",
            file=sys.stderr,
        )
        return 1
    print("architecture invariants OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
