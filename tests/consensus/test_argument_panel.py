"""Local model protocol controls. No model or socket is required."""

import hashlib
import json

import pytest

from apps.consensus import argument_panel as panel

CONTEXT = {
    "question": "Should the trial continue?",
    "premises": [
        {"id": "p1", "text": "Trips increased.", "kind": "fact", "state": "accepted"}
    ],
    "sources": [
        {"id": "s1", "title": "Trial", "text": "Cafe\u0301\r\nTrips increased."}
    ],
    "arguments": [],
}
LOCAL = {"name": "local:latest", "digest": "a" * 64}


def answer(payload, **changes):
    item = {
        "title": "Weekend trips",
        "direction": payload["format"]["properties"]["direction"]["enum"][0],
        "premises": ["p1"],
        "warrant": "Trips matter if mobility is the sole criterion.",
        "objection": "Distinct riders remain unknown.",
        **changes,
    }
    return json.dumps(
        {
            "model": payload["model"],
            "done": True,
            "done_reason": "stop",
            "message": {"role": "assistant", "content": json.dumps(item)},
        }
    ).encode()


@pytest.fixture
def fake(monkeypatch):
    calls = []

    def request(port, path, body=None):
        assert port == 11434
        if path == "/api/tags":
            return 200, json.dumps({"models": fake_tags}).encode()
        assert path == "/api/chat"
        calls.append(body)
        if errors:
            return errors.pop(0)
        return 200, answer(json.loads(body))

    fake_tags = [LOCAL.copy()]
    errors = []
    monkeypatch.setattr(panel, "_request", request)
    return calls, fake_tags, errors


def test_fresh_roles_same_snapshot_and_raw_audit(fake):
    calls, tags, _ = fake
    tags.append({"name": "other:7b", "digest": "b" * 64})
    results = panel.run_panel(CONTEXT, ["local", "other:7b"])
    assert [r["role"] for r in results] == ["for", "against"] * 2
    assert [r["proposal"]["direction"] for r in results] == ["supports", "attacks"] * 2
    for i, record in enumerate(results):
        assert record["error"] is None
        assert record["model_digest"] == tags[i // 2]["digest"]
        request = bytes.fromhex(record["request_hex"])
        payload = json.loads(request)
        assert request == calls[i]
        assert not payload["stream"]
        assert [m["role"] for m in payload["messages"]] == ["system", "user"]
        context = payload["messages"][1]["content"].encode()
        assert json.loads(context) == CONTEXT
        assert (
            record["exposure"]["context_sha256"] == hashlib.sha256(context).hexdigest()
        )
        assert record["exposure"]["sources"] == ["s1"]
        assert record["request_sha256"] == hashlib.sha256(request).hexdigest()
        raw = bytes.fromhex(record["response_hex"])
        assert raw == answer(payload)
        assert record["response_sha256"] == hashlib.sha256(raw).hexdigest()
    json.dumps(results, allow_nan=False)


@pytest.mark.parametrize(
    "changes",
    [
        {"direction": "attacks"},
        {"premises": ["invented"]},
        {"premises": ["p1", "p1"]},
        {"premises": []},
        {"premises": "p1"},
        {"warrant": " "},
        {"objection": "x" * 601},
        {"vote": "yes"},
    ],
)
def test_invalid_proposal_preserved_without_losing_second_role(fake, changes):
    _, _, errors = fake
    request = json.loads(panel._payload("local:latest", b"{}", "supports", ["p1"]))
    raw = answer(request, **changes)
    errors.append((200, raw))
    bad, good = panel.run_panel(CONTEXT, ["local"])
    assert bad["error"] and bad["proposal"] is None
    assert bad["response_hex"] == raw.hex()
    assert good["error"] is None and good["proposal"]


@pytest.mark.parametrize(
    "extra",
    [
        {"remote_host": "https://example.invalid"},
        {"remote_model": "cloud"},
        {"digest": "unknown"},
        {"name": "some-other-tag"},
    ],
)
def test_local_checks_block_chat(fake, extra):
    calls, tags, _ = fake
    tags[0].update(extra)
    results = panel.run_panel(CONTEXT, ["local", "demo:cloud"])
    assert all(r["error"] and r["proposal"] is None for r in results)
    assert calls == []


def test_transport_errors_and_malformed_json_are_recorded(fake):
    _, _, errors = fake
    errors.extend([(302, b"redirect"), (200, b"\xff")])
    results = panel.run_panel(CONTEXT, ["local"])
    assert "302" in results[0]["error"]
    assert results[1]["error"] and results[1]["response_hex"] == "ff"


def test_connection_unavailable(monkeypatch):
    def offline(host, port, timeout):
        assert host == "127.0.0.1" and port == 12345 and timeout > 0
        raise ConnectionRefusedError("offline")

    monkeypatch.setattr(panel.http.client, "HTTPConnection", offline)
    results = panel.run_panel(CONTEXT, ["local"], port=12345)
    assert all("offline" in r["error"] for r in results)
    assert panel.run_panel(CONTEXT, []) == []
    with pytest.raises(ValueError):
        panel.run_panel(CONTEXT, ["local"], port=True)
