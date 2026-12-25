
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage

import app.api as api

app = api.app
client = TestClient(app)


@pytest.fixture(autouse=True)
def configure_test_api_key(monkeypatch):
    monkeypatch.setenv("API_ACCESS_KEY", "test-api-key")
    api.processed_telegram_updates.clear()
    api.processing_telegram_updates.clear()


def api_headers():
    return {"X-API-Key": "test-api-key"}


def test_health():
    assert client.get("/health").json() == {"ok": True}


def test_chat_rejects_missing_api_key():
    response = client.post(
        "/chat",
        json={"thread_id": "missing_key", "message": "Hello"},
    )
    assert response.status_code == 401


def test_chat_rejects_invalid_api_key():
    response = client.post(
        "/chat",
        json={"thread_id": "wrong_key", "message": "Hello"},
        headers={"X-API-Key": "wrong-api-key"},
    )
    assert response.status_code == 401


def test_approve_rejects_missing_api_key():
    response = client.post(
        "/approve",
        json={"thread_id": "missing_approve_key", "approve": True},
    )
    assert response.status_code == 401


def test_chat_and_approve():
    r = client.post(
        "/chat",
        json={
            "thread_id": "api1",
            "message": "send Asha: meeting at 5",
        },
        headers=api_headers(),
    ).json()

    assert r["pending_action"]["name"] == "send_message"

    r = client.post(
        "/approve",
        json={"thread_id": "api1", "approve": True},
        headers=api_headers(),
    ).json()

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
        headers=api_headers(),
    ).json()

    assert r["pending_action"]["name"] == "send_message"

    r = client.post(
        "/approve",
        json={
            "thread_id": "api_reject_1",
            "approve": False,
        },
        headers=api_headers(),
    ).json()

    assert r["pending_action"] is None
    assert r["structured_response"]["status"] == "info"
    assert "rejected" in r["structured_response"]["message"].lower()
    assert r["reply"] == "Okay, I won't do that."


def test_approve_without_pending_action_returns_409(monkeypatch):
    monkeypatch.setattr(api, "get_pending_interrupt", lambda config: None)

    response = client.post(
        "/approve",
        json={"thread_id": "no_pending", "approve": True},
        headers=api_headers(),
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
        headers=api_headers(),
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
        headers=api_headers(),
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
        headers=api_headers(),
    )
    assert response.status_code == 403


# Day 12: Telegram webhook tests


def telegram_headers():
    return {
        "X-Telegram-Bot-Api-Secret-Token": "test-webhook-secret"
    }


def configure_telegram(monkeypatch):
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "test-webhook-secret")
    monkeypatch.setenv("MANAGER_CHAT_ID", "1234567890")
    monkeypatch.setenv(
        "TELEGRAM_EMPLOYEE_MAP",
        '{"1234567890":"EMP006"}',
    )


def test_telegram_rejects_invalid_webhook_secret(monkeypatch):
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "test-webhook-secret")

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1001,
            "message": {"text": "Hello"},
        },
        headers={
            "X-Telegram-Bot-Api-Secret-Token": "wrong-secret"
        },
    )
    assert response.status_code == 403


def test_telegram_rejects_missing_webhook_secret(monkeypatch):
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1002,
            "message": {"text": "Hello"},
        },
        headers=telegram_headers(),
    )
    assert response.status_code == 403


def test_telegram_unmapped_account_is_not_processed(monkeypatch):
    configure_telegram(monkeypatch)
    monkeypatch.setenv("TELEGRAM_EMPLOYEE_MAP", "{}")

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1003,
            "message": {
                "text": "Hello",
                "chat": {"id": 12345, "type": "private"},
                "from": {"id": 12345},
            },
        },
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Unmapped Telegram account."
    send_message.assert_awaited_once()


def test_telegram_rejects_nonexistent_employee_mapping(monkeypatch):
    configure_telegram(monkeypatch)

    monkeypatch.setenv(
        "TELEGRAM_EMPLOYEE_MAP",
        '{"1234567890":"EMP999"}',
    )

    graph_mock = Mock()
    monkeypatch.setattr(api, "graph", graph_mock)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1010,
            "message": {
                "text": "Hello",
                "chat": {"id": 1234567890, "type": "private"},
                "from": {"id": 1234567890},
            },
        },
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert (
        response.json()["message"]
        == "Invalid or inactive employee mapping."
    )

    send_message.assert_awaited_once()
    assert "invalid or inactive" in send_message.await_args.args[1].lower()
    graph_mock.invoke.assert_not_called()


def test_telegram_rejects_inactive_employee_mapping(monkeypatch):
    configure_telegram(monkeypatch)

    monkeypatch.setattr(
        api,
        "is_active_employee",
        Mock(return_value=False),
    )

    graph_mock = Mock()
    monkeypatch.setattr(api, "graph", graph_mock)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1011,
            "message": {
                "text": "Hello",
                "chat": {"id": 1234567890, "type": "private"},
                "from": {"id": 1234567890},
            },
        },
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert (
        response.json()["message"]
        == "Invalid or inactive employee mapping."
    )

    api.is_active_employee.assert_called_once_with("EMP006")
    send_message.assert_awaited_once()
    assert "invalid or inactive" in send_message.await_args.args[1].lower()
    graph_mock.invoke.assert_not_called()


def test_telegram_rejects_sender_chat_mismatch(monkeypatch):
    configure_telegram(monkeypatch)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1004,
            "message": {
                "text": "Hello",
                "chat": {"id": 1234567890, "type": "private"},
                "from": {"id": 99999},
            },
        },
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Telegram sender/chat mismatch."
    send_message.assert_not_awaited()


def test_telegram_unauthorized_callback_is_rejected(monkeypatch):
    configure_telegram(monkeypatch)

    telegram_mock = AsyncMock()
    monkeypatch.setattr(api, "telegram_call", telegram_mock)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1005,
            "callback_query": {
                "id": "callback-unauthorized",
                "data": "approve:12345",
                "from": {"id": 99999},
                "message": {
                    "message_id": 10,
                    "chat": {"id": 99999},
                },
            },
        },
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Unauthorized callback ignored."
    telegram_mock.assert_awaited_once()


def test_telegram_employee_message_sends_reply_and_approval_buttons(
    monkeypatch,
):
    configure_telegram(monkeypatch)

    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: None,
    )

    pending_action = {
        "type": "leave_approval",
        "approver_id": "EMP003",
        "employee_id": "EMP006",
        "leave_type": "Casual",
        "leave_days": 2,
        "request_id": "TEST-REQUEST-01",
    }

    fake_graph_output = {
        "__interrupt__": [
            SimpleNamespace(value={"action": pending_action})
        ],
        "messages": [
            SimpleNamespace(content="Request submitted.")
        ],
    }

    graph_mock = Mock()
    graph_mock.invoke.return_value = fake_graph_output
    monkeypatch.setattr(api, "graph", graph_mock)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1006,
            "message": {
                "text": "I need two days of casual leave.",
                "chat": {"id": 1234567890, "type": "private"},
                "from": {"id": 1234567890},
            },
        },
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert send_message.await_count == 2

    employee_notification = send_message.await_args_list[0].args
    manager_notification = send_message.await_args_list[1].args

    assert employee_notification[0] == "1234567890"
    assert "awaiting approval" in employee_notification[1].lower()

    assert manager_notification[0] == "1234567890"
    assert "Leave approval required" in manager_notification[1]

    keyboard = manager_notification[2]
    buttons = keyboard["inline_keyboard"][0]

    assert buttons[0]["text"] == "Approve"
    assert buttons[0]["callback_data"] == "approve:1234567890"
    assert buttons[1]["text"] == "Reject"
    assert buttons[1]["callback_data"] == "reject:1234567890"

    graph_mock.invoke.assert_called_once()
    graph_input = graph_mock.invoke.call_args.args[0]
    assert graph_input["authenticated_employee_id"] == "EMP006"


def test_telegram_approval_callback_resumes_graph(monkeypatch):
    configure_telegram(monkeypatch)

    pending_action = {
        "type": "leave_approval",
        "approver_id": "EMP003",
    }

    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: {"action": pending_action},
    )

    graph_mock = Mock()
    graph_mock.invoke.return_value = {
        "messages": [
            ToolMessage(
                content='{"status": "success"}',
                tool_call_id="record_leave",
            ),
            SimpleNamespace(content="Leave approved."),
        ],
        "pending_action": None,
        "structured_response": {"status": "success"},
    }
    monkeypatch.setattr(api, "graph", graph_mock)

    telegram_mock = AsyncMock()
    monkeypatch.setattr(api, "telegram_call", telegram_mock)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1007,
            "callback_query": {
                "id": "callback-authorized",
                "data": "approve:1234567890",
                "from": {"id": 1234567890},
                "message": {
                    "message_id": 55,
                    "chat": {"id": 1234567890},
                },
            },
        },
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "approve"

    graph_mock.invoke.assert_called_once()
    assert send_message.await_count == 1
    assert telegram_mock.await_count == 2

    first_call = telegram_mock.await_args_list[0]
    assert first_call.args[0] == "answerCallbackQuery"

    second_call = telegram_mock.await_args_list[1]
    assert second_call.args[0] == "editMessageText"


def test_telegram_duplicate_update_is_ignored(monkeypatch):
    configure_telegram(monkeypatch)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    payload = {
        "update_id": 9999,
        "message": {
            "text": "Hello",
            "chat": {"id": 1234567890, "type": "private"},
            "from": {"id": 1234567890},
        },
    }

    first = client.post(
        "/webhook/telegram",
        json=payload,
        headers=telegram_headers(),
    )

    second = client.post(
        "/webhook/telegram",
        json=payload,
        headers=telegram_headers(),
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["message"] == "Duplicate Telegram update ignored."
    assert send_message.await_count == 1


def test_telegram_pending_request_resends_manager_notification(monkeypatch):
    configure_telegram(monkeypatch)

    pending_action = {
        "type": "leave_approval",
        "approver_id": "EMP003",
        "employee_id": "EMP006",
        "leave_type": "Casual",
        "leave_days": 2,
        "request_id": "TEST-RETRY-01",
    }

    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: {"action": pending_action},
    )
    monkeypatch.setattr(api, "is_active_employee", Mock(return_value=True))

    graph_mock = Mock()
    monkeypatch.setattr(api, "graph", graph_mock)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    response = client.post(
        "/webhook/telegram",
        json={
            "update_id": 1012,
            "message": {
                "text": "Is my leave request pending?",
                "chat": {"id": 1234567890, "type": "private"},
                "from": {"id": 1234567890},
            },
        },
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Approval already pending."

    assert send_message.await_count == 2

    manager_call = send_message.await_args_list[0]
    assert manager_call.args[0] == "1234567890"
    assert "Leave approval required" in manager_call.args[1]
    assert "TEST-RETRY-01" in manager_call.args[1]

    keyboard = manager_call.args[2]
    buttons = keyboard["inline_keyboard"][0]
    assert buttons[0]["text"] == "Approve"
    assert buttons[0]["callback_data"] == "approve:1234567890"
    assert buttons[1]["text"] == "Reject"
    assert buttons[1]["callback_data"] == "reject:1234567890"

    employee_call = send_message.await_args_list[1]
    assert employee_call.args[0] == "1234567890"
    assert "still awaiting approval" in employee_call.args[1].lower()

    graph_mock.invoke.assert_not_called()
