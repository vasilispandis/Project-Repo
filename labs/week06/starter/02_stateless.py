"""Block 2's demonstration: the protocol core, at the wire. TODO 7.

    python 02_stateless.py

Raw HTTP requests, with no SDK client in the way. The 2026-07-28 request is
sent to both server settings. The SDK routes that revision through its
modern per-request path, so it is sessionless even when the legacy
`stateless_http` setting is false. A second, 2025-era request isolates that
setting: without an initialize handshake, stateless mode answers and
session mode refuses it.

This replaces an earlier version of this demonstration that started two
servers, alternated a client between them, and showed that a case handle
still resolved. That version passed identically in both modes, because the
state was in a shared file and the client opened a fresh connection per
call. It proved that a file is a file.

The bar for a demonstration is that it FAILS when the thing being
demonstrated is switched off. This one does.
"""

from __future__ import annotations

import asyncio
import json
import multiprocessing as mp
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

PORT_STATELESS = 8941
PORT_SESSION = 8942
MODERN_VERSION = "2026-07-28"
LEGACY_VERSION = "2025-11-25"


def serve(port: int, stateless: bool) -> None:
    """One server. The only difference between the two runs is `stateless`."""
    from mcp.server import MCPServer

    app = MCPServer("memory-desk")

    @app.tool()
    def recall(handle: str) -> list[str]:
        """Read back everything attached to a case handle."""
        return [f"notes for {handle}"]

    asyncio.run(app.run_streamable_http_async(
        host="127.0.0.1", port=port, stateless_http=stateless))


# The request that carries its own context. Note what is in `params`: the
# protocol version, who the client is, and what it can do. Under the old
# protocol none of this was here, because it had been established once
# during an `initialize` handshake and then remembered by the server. Moving
# it into every request is exactly what "self-describing" means, and it is
# what makes the request routable to any instance.
# TODO 7a. Build the self-describing request.
#
# A `tools/list` call, JSON-RPC 2.0. The interesting part is `params`: it has
# to carry its own protocolVersion, clientInfo, and capabilities, because
# under this revision there is no handshake that established them earlier.
# Look at the specification for the exact field names before you guess.
SELF_DESCRIBING = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/list",
    "params": {
        "_meta": {
            "io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientInfo": {
                "name": "week06-stateless-check",
                "version": "1.0.0",
            },
            "io.modelcontextprotocol/clientCapabilities": {},
        },
    },
}

# A legacy tools/list call without initialize and without a session id.
# This is the request that distinguishes the transport setting in SDK 2.0.0rc1.
LEGACY_NO_SESSION = {
    "jsonrpc": "2.0",
    "id": 2,
    "method": "tools/list",
    "params": {},
}


def raw_post(port: int, body: dict, protocol_version: str) -> tuple[int, dict[str, str], str]:
    """One HTTP request. No SDK, because the SDK is what hides the headers."""
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/mcp",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream",
                 "MCP-Protocol-Version": protocol_version,
                 "Mcp-Method": "tools/list"},
        method="POST")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, dict(response.headers), \
                response.read().decode()[:400]
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode()[:400]


def ask(stateless: bool, port: int) -> dict:
    process = mp.Process(target=serve, args=(port, stateless), daemon=True)
    process.start()
    time.sleep(4)
    try:
        modern = raw_post(port, SELF_DESCRIBING, MODERN_VERSION)
        legacy = raw_post(port, LEGACY_NO_SESSION, LEGACY_VERSION)
        return {"stateless": stateless,
                "modern": result_row(*modern), "legacy": result_row(*legacy)}
    finally:
        process.terminate()


def result_row(status: int, headers: dict[str, str], body: str) -> dict:
    lower = {k.lower(): v for k, v in headers.items()}
    return {"status": status, "session_id": lower.get("mcp-session-id"),
            "answered": '"tools"' in body, "body": body}


def main() -> int:
    recorded_at = datetime.now().astimezone().isoformat(timespec="seconds")
    rows = [ask(True, PORT_STATELESS), ask(False, PORT_SESSION)]

    print(f"\n{'2026-07-28 per-request envelope':<38}{'status':>8}"
          f"{'Mcp-Session-Id':>24}{'answered':>10}")
    print("-" * 80)
    for row in rows:
        mode = ("stateless_http=True" if row["stateless"]
                else "stateless_http=False")
        result = row["modern"]
        print(f"{mode:<38}{result['status']:>8}"
              f"{str(result['session_id'])[:22]:>24}{str(result['answered']):>10}")

    print(f"\n{'2025-11-25 request, no initialize':<38}{'status':>8}"
          f"{'Mcp-Session-Id':>24}{'answered':>10}")
    print("-" * 80)
    for row in rows:
        mode = ("stateless_http=True" if row["stateless"]
                else "stateless_http=False")
        result = row["legacy"]
        print(f"{mode:<38}{result['status']:>8}"
              f"{str(result['session_id'])[:22]:>24}{str(result['answered']):>10}")
    print()
    for row in rows:
        print(f"  {'stateless' if row['stateless'] else 'session  '} legacy body: "
              f"{row['legacy']['body'][:130]}")

    # TODO 7b. Three checks. The third is the one that matters.
    #
    # A demonstration is only worth running if it FAILS when the thing being
    # demonstrated is switched off. An earlier version of this block started
    # two servers and showed a case handle resolving on both; it passed
    # identically in session mode, so it demonstrated nothing.
    #
    # The modern request is answered in both settings because the 2026
    # protocol is per-request by definition. To test the legacy setting, use
    # the same no-handshake request in both modes and require it to fail only
    # when stateless_http is off.
    stateless, session = rows
    checks = {
        "modern envelope answers without a session in both settings": all(
            row["modern"]["status"] == 200
            and not row["modern"]["session_id"]
            and row["modern"]["answered"] for row in rows),
        "legacy request answers without a session in stateless mode": (
            stateless["legacy"]["status"] == 200
            and not stateless["legacy"]["session_id"]
            and stateless["legacy"]["answered"]),
        "legacy request is refused in session mode": session["legacy"]["status"] == 400,
        "session-mode error names the missing session": (
            "missing session id" in session["legacy"]["body"].lower()),
    }
    print()
    for name, passed in checks.items():
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    passed = all(checks.values())
    report = {
        "source": "local protocol run",
        "recorded_at": recorded_at,
        "sdk_version": "mcp==2.0.0rc1",
        "modern_protocol": MODERN_VERSION,
        "legacy_protocol": LEGACY_VERSION,
        "rows": [
            {
                "server_mode": "stateless_http=True" if row["stateless"] else "stateless_http=False",
                "modern": {
                    "status": row["modern"]["status"],
                    "session_id_present": bool(row["modern"]["session_id"]),
                    "answered": row["modern"]["answered"],
                },
                "legacy_no_handshake": {
                    "status": row["legacy"]["status"],
                    "session_id_present": bool(row["legacy"]["session_id"]),
                    "answered": row["legacy"]["answered"],
                    "error": "Bad Request: Missing session ID" if not row["legacy"]["answered"] else None,
                },
            }
            for row in rows
        ],
        "checks": checks,
        "passed": passed,
    }
    artifact = Path(__file__).resolve().parents[3] / "artifacts/week06_stateless_live.json"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved {artifact}")
    return 0 if passed else 1


if __name__ == "__main__":
    mp.set_start_method("spawn")
    raise SystemExit(main())
