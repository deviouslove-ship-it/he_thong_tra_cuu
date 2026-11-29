"""Tests for mandatory LAN HTTPS/TLS provisioning, validation and transport enforcement."""

from __future__ import annotations

import http.server
import ssl
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.tls import TlsError, ensure_lan_tls_material, probe_https, validate_tls_pair


def test_local_ca_provisions_reuses_and_rotates_on_ip_change(tmp_path: Path) -> None:
    tls_dir = tmp_path / "tls"
    first = ensure_lan_tls_material(
        tls_dir,
        dns_names=["LAN-HOST"],
        ip_addresses=["192.168.10.15"],
    )
    assert first.mode == "local_ca"
    assert first.regenerated is True
    assert first.ca_certfile is not None and first.ca_certfile.is_file()
    assert "localhost" in first.san_dns
    assert "lan-host" in first.san_dns
    assert "127.0.0.1" in first.san_ips
    assert "192.168.10.15" in first.san_ips

    # Same SAN reuses existing server certificate without regenerating.
    second = ensure_lan_tls_material(
        tls_dir,
        dns_names=["LAN-HOST"],
        ip_addresses=["192.168.10.15"],
    )
    assert second.regenerated is False
    assert second.fingerprint_sha256 == first.fingerprint_sha256

    # Changing LAN IP rotates the server cert while preserving the trusted Local CA.
    ca_bytes_before = first.ca_certfile.read_bytes()
    rotated = ensure_lan_tls_material(
        tls_dir,
        dns_names=["LAN-HOST"],
        ip_addresses=["192.168.10.88"],
    )
    assert rotated.regenerated is True
    assert rotated.ca_certfile is not None
    assert rotated.ca_certfile.read_bytes() == ca_bytes_before
    assert rotated.fingerprint_sha256 != first.fingerprint_sha256
    assert "192.168.10.88" in rotated.san_ips


def test_custom_tls_material_validation_and_rejection(tmp_path: Path) -> None:
    tls_dir = tmp_path / "tls"
    generated = ensure_lan_tls_material(tls_dir, dns_names=["HOST"], ip_addresses=["10.0.0.5"])

    custom = ensure_lan_tls_material(
        tmp_path / "unused",
        custom_cert=generated.certfile,
        custom_key=generated.keyfile,
    )
    assert custom.mode == "custom"
    assert custom.regenerated is False
    assert custom.fingerprint_sha256 == generated.fingerprint_sha256

    with pytest.raises(TlsError):
        ensure_lan_tls_material(tmp_path / "unused", custom_cert=generated.certfile)

    bad_key = tmp_path / "bad.key"
    bad_key.write_text("not a pem key", encoding="utf-8")
    with pytest.raises(TlsError):
        validate_tls_pair(generated.certfile, bad_key)


def test_real_tls_handshake_verified_against_local_ca(tmp_path: Path) -> None:
    material = ensure_lan_tls_material(
        tmp_path / "tls", dns_names=["LAN-SERVER"], ip_addresses=["192.168.1.50"]
    )

    class _HealthHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')

        def log_message(self, format: str, *args: object) -> None:
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), _HealthHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(material.certfile), str(material.keyfile))
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    port = server.server_address[1]
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    try:
        status_code, body = probe_https(
            f"https://127.0.0.1:{port}/health",
            cafile=material.ca_certfile,
            timeout=5.0,
        )
    finally:
        thread.join(timeout=3.0)
        server.server_close()
    assert status_code == 200
    assert '"ok"' in body


def test_settings_require_https_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEV_ALLOW_IN_MEMORY_STORE", "true")
    monkeypatch.setenv("EVIDENCE_REQUIRE_HTTPS", "true")
    monkeypatch.delenv("EVIDENCE_TLS_CERTFILE", raising=False)
    monkeypatch.delenv("EVIDENCE_TLS_KEYFILE", raising=False)
    with pytest.raises(ValueError, match="EVIDENCE_REQUIRE_HTTPS"):
        Settings.from_env().validate_runtime()

    material = ensure_lan_tls_material(tmp_path / "tls")
    monkeypatch.setenv("EVIDENCE_TLS_CERTFILE", str(material.certfile))
    monkeypatch.setenv("EVIDENCE_TLS_KEYFILE", str(material.keyfile))
    Settings.from_env().validate_runtime()


def test_https_enforcement_middleware_rejects_http_and_sets_hsts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    material = ensure_lan_tls_material(tmp_path / "tls")
    monkeypatch.setenv("DEV_ALLOW_IN_MEMORY_STORE", "true")
    monkeypatch.setenv("EVIDENCE_REQUIRE_HTTPS", "true")
    monkeypatch.setenv("EVIDENCE_TLS_CERTFILE", str(material.certfile))
    monkeypatch.setenv("EVIDENCE_TLS_KEYFILE", str(material.keyfile))

    app = create_app()
    with TestClient(app, base_url="http://testserver") as http_client:
        rejected = http_client.get("/health")
        assert rejected.status_code == 426
        assert rejected.json()["code"] == "HTTPS_REQUIRED"

    with TestClient(app, base_url="https://testserver") as https_client:
        ok = https_client.get("/health")
        assert ok.status_code == 200
        assert "max-age=" in ok.headers.get("strict-transport-security", "")
        assert ok.headers.get("x-content-type-options") == "nosniff"
        assert ok.headers.get("referrer-policy") == "no-referrer"
