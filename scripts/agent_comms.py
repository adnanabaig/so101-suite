"""Local coordination with the existing Claude session through its MCP server."""

from __future__ import annotations

import argparse
import json
import os
import select
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".artifacts" / "agent-comms"


class ClaudePeerClient:
    def __init__(self, command=None, timeout=20):
        executable = shutil.which("claude") if command is None else None
        if command is None and executable is None:
            raise RuntimeError("Claude Code is not installed or is not on PATH")
        self.process = subprocess.Popen(
            command or [executable, "mcp", "serve"],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self.timeout = timeout
        self.buffer = b""
        self.next_id = 1

    def __enter__(self):
        try:
            self.request(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "so101-codex-lead", "version": "0.1"},
                },
            )
            self.write({"jsonrpc": "2.0", "method": "notifications/initialized"})
            return self
        except Exception:
            self.close()
            raise

    def __exit__(self, *_args):
        self.close()

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        for stream in (self.process.stdin, self.process.stdout):
            if stream is not None:
                stream.close()

    def write(self, message):
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        self.process.stdin.flush()

    def request(self, method, params):
        identifier = self.next_id
        self.next_id += 1
        self.write({"jsonrpc": "2.0", "id": identifier, "method": method, "params": params})
        deadline = time.monotonic() + self.timeout
        while True:
            while b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                if not line.strip():
                    continue
                result = json.loads(line)
                if result.get("id") == identifier:
                    if "error" in result:
                        raise RuntimeError(f"Claude MCP request failed: {result['error']}")
                    return result["result"]
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Claude MCP timed out during {method}")
            ready, _, _ = select.select([self.process.stdout], [], [], remaining)
            if ready:
                chunk = os.read(self.process.stdout.fileno(), 65536)
                if not chunk:
                    raise RuntimeError("Claude MCP server closed before responding")
                self.buffer += chunk

    def tool(self, name, arguments):
        if name not in ("ListAgents", "SendMessage"):
            raise ValueError("This bridge exposes only peer discovery and messaging")
        return self.request("tools/call", {"name": name, "arguments": arguments})


def send_message(recipient, body, summary):
    STATE.mkdir(parents=True, exist_ok=True)
    identifier = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    receipt = STATE / f"delivery-{identifier}.json"
    record = {
        "id": identifier,
        "to": recipient,
        "message": body,
        "summary": summary,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "state": "pending",
    }
    receipt.write_text(json.dumps(record, indent=2) + "\n")
    try:
        with ClaudePeerClient() as client:
            result = client.tool(
                "SendMessage", {"to": recipient, "message": body, "summary": summary}
            )
        record.update(state="transport_responded", result=result)
        receipt.write_text(json.dumps(record, indent=2) + "\n")
        if result.get("isError"):
            raise RuntimeError("Claude rejected the message; inspect its delivery receipt")
        for block in result.get("content", []):
            if block.get("type") != "text":
                continue
            try:
                payload = json.loads(block.get("text", ""))
            except ValueError:
                continue
            if isinstance(payload, dict) and payload.get("success") is False:
                reason = payload.get("message", "inspect receipt")
                raise RuntimeError(f"Claude did not accept the message: {reason}")
        return record
    except Exception as error:
        record.update(state="failed_or_delivery_unknown", error=str(error))
        receipt.write_text(json.dumps(record, indent=2) + "\n")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("peers", help="List reachable Claude peers")
    send = commands.add_parser(
        "send", help="Send one delegated task or update, retaining a receipt"
    )
    send.add_argument("--to", required=True, help="Exact name from peers; do not guess a session")
    send.add_argument("--file", required=True, type=Path, help="UTF-8 text message")
    send.add_argument("--summary", required=True)
    commands.add_parser("status", help="Show local handoff receipts and written Claude reports")
    arguments = parser.parse_args()
    if arguments.command == "peers":
        with ClaudePeerClient() as client:
            print(json.dumps(client.tool("ListAgents", {}), indent=2))
    elif arguments.command == "send":
        record = send_message(arguments.to, arguments.file.read_text(), arguments.summary)
        print(json.dumps({key: record[key] for key in ("id", "to", "state", "result")}, indent=2))
        print("Transport response is not an agent acknowledgment or a print release.")
    else:
        release_file = ROOT / "hardware" / "rig-rework-v1" / "release-status.json"
        release = json.loads(release_file.read_text()) if release_file.exists() else {}
        print(
            json.dumps(
                {
                    "receipts": [
                        str(path.relative_to(ROOT))
                        for path in sorted(STATE.glob("*delivery*.json"))
                    ],
                    "claude_reports": [
                        str(path.relative_to(ROOT))
                        for path in sorted(STATE.glob("claude-to-lead*"))
                    ],
                    "workflow": "docs/workflows/lead-claude-mechanical.md",
                    "print_release": release.get("manufacturing_release", "unknown"),
                    "selected_gripper": release.get("selected_gripper"),
                    "note": (
                        "Read the written reports and explicit release record; "
                        "transport delivery alone proves neither acknowledgment nor completion."
                    ),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, TimeoutError) as error:
        raise SystemExit(str(error)) from error
