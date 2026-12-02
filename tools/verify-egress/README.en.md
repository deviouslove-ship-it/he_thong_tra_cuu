**Language / Ngôn ngữ:** [Tiếng Việt](README.md) · English

English counterpart of `tools/verify-egress/README.md`. The Vietnamese file is the original.

# verify-egress

`tools/verify-egress/verify_egress.py` (`--allow-host`, `--timeout`) provides the fail-closed egress preflight probe; run it on the target Windows machine after applying the firewall allowlist:

- Checks both DNS resolution (port 443) and HTTP `HEAD` probes to approved `--allow-host` targets.
- Only approved loopback/LAN endpoints are permitted; do not relax the firewall or change routes on your own.
- Prints JSON `{"dns": [...], "http": [...], "ok": ...}` (the script does not emit timestamp, profile, or policy revision fields itself, so record the run timestamp, active profile, and OS firewall/network isolation evidence alongside its output).

The Local Mode gate is met only when there is a real probe log on the target machine, not only a unit test.
