import importlib.util
import json
import sys
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "agent_comms.py"
SPEC = importlib.util.spec_from_file_location("agent_comms", MODULE_PATH)
comms = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(comms)


def fake_server(tmp_path, failure=False):
    path = tmp_path / "mcp_server.py"
    path.write_text(
        "import json,sys\n"
        "for line in sys.stdin:\n"
        " request=json.loads(line)\n"
        ' if "id" not in request: continue\n'
        ' response={"jsonrpc":"2.0","id":request["id"]}\n'
        f' if {failure!r}: response["error"]={{"code":-1,"message":"test refusal"}}\n'
        ' else: response["result"]={"echo":request.get("params",{})}\n'
        ' notice=json.dumps({"jsonrpc":"2.0","method":"notice"})\n'
        ' data=(notice+"\\n"+json.dumps(response)+"\\n").encode()\n'
        " sys.stdout.buffer.write(data[:17]);sys.stdout.buffer.flush()\n"
        " sys.stdout.buffer.write(data[17:]);sys.stdout.buffer.flush()\n"
    )
    return [sys.executable, "-u", str(path)]


def test_fragmented_rpc_with_notifications_and_multiple_requests(tmp_path):
    client = comms.ClaudePeerClient(fake_server(tmp_path))
    with client:
        assert client.tool("ListAgents", {})["echo"]["name"] == "ListAgents"
        result = client.tool("SendMessage", {"to": "mechanical", "message": "Review only"})
        assert result["echo"]["arguments"]["message"] == "Review only"
        with pytest.raises(ValueError, match="only peer discovery"):
            client.tool("Bash", {"command": "unrelated"})
    assert client.process.poll() is not None


def test_initialize_failure_closes_child(tmp_path):
    client = comms.ClaudePeerClient(fake_server(tmp_path, failure=True))
    with pytest.raises(RuntimeError, match="test refusal"):
        with client:
            pytest.fail("Initialization must fail")
    assert client.process.poll() is not None


def test_refused_delivery_is_retained_without_retry(tmp_path, monkeypatch):
    class RefusingClient:
        calls = 0

        def __enter__(self):
            return self

        def __exit__(self, *_arguments):
            return None

        def tool(self, name, arguments):
            self.calls += 1
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({"success": False, "message": "Inbound refused"}),
                    }
                ]
            }

    client = RefusingClient()
    monkeypatch.setattr(comms, "STATE", tmp_path)
    monkeypatch.setattr(comms, "ClaudePeerClient", lambda: client)
    with pytest.raises(RuntimeError, match="Inbound refused"):
        comms.send_message("mechanical", "Review only", "Design review")
    assert client.calls == 1
    (receipt,) = tmp_path.glob("delivery-*.json")
    record = json.loads(receipt.read_text())
    assert record["state"] == "failed_or_delivery_unknown"
    assert record["message"] == "Review only"
    assert record["result"]["content"]
