"""Exercise the HTTP handler with in-memory connections, without a network bind."""

import http.client
import io
import json
from types import SimpleNamespace

import pytest

from apps.consensus import server as debate_server

HOST = "127.0.0.1:8021"


class Workspace:
    def __init__(self):
        self.events = []

    def submit(self, event):
        errors = {
            "stale": RuntimeError("private details"),
            "bad": ValueError("Invalid premise"),
            "failed": OSError("private details"),
        }
        if event.get("type") in errors:
            raise errors[event["type"]]
        self.events.append(event)
        return self.state()

    def state(self):
        return {"count": len(self.events)}

    def export(self):
        return {"events": self.events}


class Request:
    def __init__(self, server):
        self.server = server
        self.headers = {}
        self.token = self("GET", "/").read().decode().removeprefix("Session ")
        self.headers.update(
            {
                "X-Debate-Token": self.token,
                "Origin": f"http://{HOST}",
                "Content-Type": "application/json; charset=utf-8",
            }
        )

    def __call__(self, method, path, body=b"", **overrides):
        headers = {"Host": HOST, "Content-Length": str(len(body))}
        if method == "POST":
            headers.update(self.headers)
        headers.update(overrides)
        head = [f"{method} {path} HTTP/1.1"]
        head.extend(f"{k}: {v}" for k, v in headers.items() if v is not None)
        raw = ("\r\n".join(head) + "\r\n\r\n").encode() + body
        wire = io.BytesIO()
        conn = SimpleNamespace(
            makefile=lambda *_: io.BytesIO(raw),
            settimeout=lambda _: None,
            sendall=wire.write,
        )
        self.server.handler(conn, ("127.0.0.1", 5001), self.server)
        reply = SimpleNamespace(makefile=lambda *_: io.BytesIO(wire.getvalue()))
        response = http.client.HTTPResponse(reply)
        response.begin()
        return response


@pytest.fixture
def client(monkeypatch, tmp_path):
    for path, (name, _) in debate_server.FILES.items():
        (tmp_path / name).write_text("Session {{TOKEN}}" if path == "/" else name)
    monkeypatch.setattr(debate_server, "ASSETS", tmp_path)
    monkeypatch.setattr(
        debate_server,
        "ThreadingHTTPServer",
        lambda addr, h: SimpleNamespace(server_address=addr, handler=h),
    )
    server = debate_server.make_server(Workspace(), 8021)
    assert server.server_address == ("127.0.0.1", 8021)
    return Request(server)


def test_assets_and_limits(client):
    assert len(client.token) >= 32 and "{{TOKEN}}" not in client.token
    for url, mime in [
        ("/", "text/html"),
        ("/debate.js", "text/javascript"),
        ("/debate.css", "text/css"),
    ]:
        response = client("GET", url, Host="localhost:8021")
        assert response.status == 200 and response.headers.get_content_type() == mime
        csp = response.headers["Content-Security-Policy"]
        assert "default-src 'self'" in csp and "unsafe-inline" not in csp
        assert response.headers["Cache-Control"] == "no-store"
        if url != "/":
            assert response.read().decode() == url[1:]
    for url in ("/debate_server.py", "/debate.html", "/../debate.js", "/api/event"):
        assert client("GET", url).status == 404
    assert client("POST", "/api/state", b"{}").status == 404
    for host in ("outside.invalid:8021", "localhost:80", None):
        assert client("GET", "/api/state", Host=host).status == 403
        assert client("POST", "/api/event", b"{}", Host=host).status == 403


def test_submit_state_and_export(client):
    payload = {"type": "premise", "text": "Café\r\n"}
    body = json.dumps(payload, ensure_ascii=False).encode()
    result = client("POST", "/api/event", body)
    assert result.status == 200 and json.load(result) == {"count": 1}
    assert json.load(client("GET", "/api/state")) == {"count": 1}
    export = client("GET", "/api/export")
    assert export.headers.get_content_disposition() == "attachment"
    assert json.load(export) == {"events": [payload]}


def test_reject_invalid_event_before_submission(client):
    for name in ("X-Debate-Token", "Origin"):
        for value in (None, "http://example.invalid"):
            assert client("POST", "/api/event", b"{}", **{name: value}).status == 403
    for name, value, status in [
        ("Content-Type", "text/plain", 415),
        ("Content-Type", None, 415),
        ("content-type", "application/json", 415),  # Duplicate header.
        ("Content-Length", None, 400),
        ("content-length", "2", 400),
        ("Content-Length", "-1", 400),
        ("Content-Length", "42", 400),
        ("Transfer-Encoding", "chunked", 400),
    ]:
        assert client("POST", "/api/event", b"{}", **{name: value}).status == status
    for body in [
        b"",
        b"{",
        b"[]",
        b'{"a":1,"a":2}',
        b'{"a":"\xff"}',
        b'{"a":"\\ud800"}',
        b'{"a":NaN}',
        b'{"a":1e1000}',
        b"[" * 1500 + b"]" * 1500,
        b"{}" + b" " * 65535,
    ]:
        assert client("POST", "/api/event", body).status == 400
    assert json.load(client("GET", "/api/state")) == {"count": 0}
    assert client("POST", "/api/event", b"{}" + b" " * 65534).status == 200


@pytest.mark.parametrize(
    "event,status", [("bad", 400), ("stale", 409), ("failed", 500)]
)
def test_workspace_errors(client, event, status):
    response = client("POST", "/api/event", json.dumps({"type": event}).encode())
    assert response.status == status
    message = json.load(response)["error"]
    assert message and "private details" not in message


def test_http_correction_review_replays_without_appending(client, tmp_path):
    from apps.consensus.workspace import Workspace as DebateWorkspace

    log = tmp_path / "review.jsonl"
    ws = DebateWorkspace(log)
    client.server.handler = debate_server.make_server(ws, 8021).handler
    client.headers["X-Debate-Token"] = client("GET", "/").read().decode().split()[-1]
    review = dict(
        type="review", profile="A", target="p2", state="accepted", reason="Trial"
    )
    for event in [{"type": "advance"}, review, {"type": "advance"}]:
        body = json.dumps({"base": ws.head, **event}).encode()
        response = client("POST", "/api/event", body)
        assert response.status == 200
        state = json.load(response)

    assert state["review_notices"][0]["profile"] == "A"
    assert state["projection_version"] == "constructed-debate-view-v3"
    head, raw = ws.head, log.read_bytes()
    for _ in range(2):
        assert json.load(client("GET", "/api/state")) == state
        export = json.load(client("GET", "/api/export"))
        assert export["current"] == state
        assert export["version"] == "constructed-debate-v1"
        assert export["events"] == [json.loads(line) for line in raw.splitlines()]
    assert export == DebateWorkspace(log).export()
    assert ws.head == head and log.read_bytes() == raw
