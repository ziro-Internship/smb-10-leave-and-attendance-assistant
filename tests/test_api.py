from fastapi.testclient import TestClient

from app.api import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"ok": True}


def test_chat_and_approve():
    r = client.post(
        "/chat",
        json={
            "thread_id": "api1",
            "message": "send Asha: meeting at 5",
        },
    ).json()

    assert r["pending_action"]["name"] == "send_message"

    r = client.post(
        "/approve",
        json={"thread_id": "api1", "approve": True},
    ).json()

    # Check the actual message content, not the LLM's wording.
    assert "Asha" in r["reply"]
    assert "meeting at 5" in r["reply"]
    assert r["pending_action"] is None

def test_chat_and_reject():
    r = client.post(
        "/chat",
        json={
            "thread_id": "api_reject_1",
            "message": "send Ravi: your order is ready",
        },
    ).json()

    assert r["pending_action"]["name"] == "send_message"

    r = client.post(
        "/approve",
        json={
            "thread_id": "api_reject_1",
            "approve": False,
        },
    ).json()

    assert r["pending_action"] is None
    assert r["structured_response"]["status"] == "info"
    assert "rejected" in r["structured_response"]["message"].lower()
    assert r["reply"] == "Okay, I won't do that."

import app.api as api


def test_approve_without_pending_action_returns_409(monkeypatch):
    monkeypatch.setattr(api, "get_pending_interrupt", lambda config: None)

    response = client.post(
        "/approve",
        json={"thread_id": "no_pending", "approve": True},
    )

    assert response.status_code == 409


def test_chat_blocked_while_approval_pending(monkeypatch):
    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: {"action": {"name": "send_message"}},
    )

    response = client.post(
        "/chat",
        json={"thread_id": "pending_chat", "message": "Hello"},
    )

    assert response.status_code == 409


def test_leave_approval_requires_approver_id(monkeypatch):
    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: {
            "action": {
                "type": "leave_approval",
                "approver_id": "MGRTEST",
            }
        },
    )

    response = client.post(
        "/approve",
        json={"thread_id": "leave_missing_approver", "approve": True},
    )

    assert response.status_code == 400


def test_wrong_leave_approver_is_forbidden(monkeypatch):
    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: {
            "action": {
                "type": "leave_approval",
                "approver_id": "MGRTEST",
            }
        },
    )

    response = client.post(
        "/approve",
        json={
            "thread_id": "leave_wrong_approver",
            "approve": True,
            "approver_id": "EMPTEST",
        },
    )

    assert response.status_code == 403