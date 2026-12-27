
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


def install_fake_send_message_graph(monkeypatch, thread_id):
    """Provide deterministic graph responses without calling an LLM."""

    pending_action = {
        "name": "send_message",
        "recipient": "Asha",
        "message": "meeting at 5",
    }

    chat_output = {
        "__interrupt__": [
            SimpleNamespace(value={"action": pending_action})
        ],
        "messages": [
            SimpleNamespace(content="Please confirm this message.")
        ],
        "pending_action": pending_action,
    }

    graph_mock = Mock()
    graph_mock.invoke.side_effect = [
        chat_output,
        {
            "messages": [
                SimpleNamespace(
                    content="Message sent to Asha: meeting at 5"
                )
            ],
            "pending_action": None,
            "structured_response": {
                "status": "success",
                "message": "Message sent.",
            },
        },
    ]

    monkeypatch.setattr(api, "graph", graph_mock)
    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        Mock(side_effect=[
            None,
            {"action": pending_action},
        ]),
    )

    return graph_mock, pending_action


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


def test_chat_and_approve(monkeypatch):
    graph_mock, pending_action = install_fake_send_message_graph(
        monkeypatch,
        "api1",
    )

    chat_response = client.post(
        "/chat",
        json={
            "thread_id": "api1",
            "message": "send Asha: meeting at 5",
        },
        headers=api_headers(),
    )

    assert chat_response.status_code == 200
    chat_data = chat_response.json()
    assert chat_data["pending_action"]["name"] == "send_message"
    assert chat_data["structured_response"]["status"] == "pending_approval"

    graph_mock.invoke.side_effect = [
        {
            "messages": [
                SimpleNamespace(
                    content="Message sent to Asha: meeting at 5"
                )
            ],
            "pending_action": None,
            "structured_response": {
                "status": "success",
                "message": "Message sent.",
            },
        }
    ]

    approve_response = client.post(
        "/approve",
        json={"thread_id": "api1", "approve": True},
        headers=api_headers(),
    )

    assert approve_response.status_code == 200
    result = approve_response.json()

    assert "Asha" in result["reply"]
    assert "meeting at 5" in result["reply"]
    assert result["pending_action"] is None
    assert graph_mock.invoke.call_count == 2


def chat_response_graph_output(pending_action):
    """Create the initial fake graph response for a send-message request."""

    return {
        "__interrupt__": [
            SimpleNamespace(value={"action": pending_action})
        ],
        "messages": [
            SimpleNamespace(content="Please confirm this message.")
        ],
        "pending_action": pending_action,
    }


def test_chat_and_reject(monkeypatch):
    pending_action = {
        "name": "send_message",
        "recipient": "Ravi",
        "message": "your order is ready",
    }

    chat_output = chat_response_graph_output(pending_action)

    reject_output = {
        "messages": [
            SimpleNamespace(content="Okay, I won't do that.")
        ],
        "pending_action": None,
    }

    graph_mock = Mock()
    graph_mock.invoke.side_effect = [
        chat_output,
        reject_output,
    ]

    monkeypatch.setattr(api, "graph", graph_mock)
    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        Mock(side_effect=[
            None,
            {"action": pending_action},
        ]),
    )

    chat_response = client.post(
        "/chat",
        json={
            "thread_id": "api_reject_1",
            "message": "send Ravi: your order is ready",
        },
        headers=api_headers(),
    )

    assert chat_response.status_code == 200
    assert chat_response.json()["pending_action"]["name"] == "send_message"

    response = client.post(
        "/approve",
        json={
            "thread_id": "api_reject_1",
            "approve": False,
        },
        headers=api_headers(),
    )

    assert response.status_code == 200
    result = response.json()

    assert result["pending_action"] is None
    assert result["structured_response"]["status"] == "info"
    assert "rejected" in result["structured_response"]["message"].lower()
    assert result["reply"] == "Okay, I won't do that."
    assert graph_mock.invoke.call_count == 2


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


# Telegram webhook tests


def telegram_headers():
    return {
        "X-Telegram-Bot-Api-Secret-Token": "test-webhook-secret"
    }


def configure_telegram(monkeypatch):
    """Configure separate Employee, Manager and HR Telegram accounts."""

    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "test-webhook-secret")
    monkeypatch.setenv(
        "TELEGRAM_EMPLOYEE_MAP",
        (
            '{"1111111111":"EMP006",'
            '"1234567890":"EMP003",'
            '"5555555555":"EMP005"}'
        ),
    )


def telegram_message(update_id, chat_id, text="Hello"):
    return {
        "update_id": update_id,
        "message": {
            "text": text,
            "chat": {"id": chat_id, "type": "private"},
            "from": {"id": chat_id},
        },
    }


def telegram_callback(update_id, chat_id, callback_data, callback_id):
    return {
        "update_id": update_id,
        "callback_query": {
            "id": callback_id,
            "data": callback_data,
            "from": {"id": chat_id},
            "message": {
                "message_id": 55,
                "chat": {"id": chat_id},
            },
        },
    }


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
        json=telegram_message(1003, 12345),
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
        json=telegram_message(1010, 1234567890),
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Invalid or inactive employee mapping."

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
        json=telegram_message(1011, 1111111111),
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Invalid or inactive employee mapping."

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
                "chat": {"id": 1111111111, "type": "private"},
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
        json=telegram_callback(
            1005,
            99999,
            "approve:1111111111",
            "callback-unauthorized",
        ),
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
        json=telegram_message(
            1006,
            1111111111,
            "I need two days of casual leave.",
        ),
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert send_message.await_count == 2

    employee_notification = send_message.await_args_list[0].args
    manager_notification = send_message.await_args_list[1].args

    assert employee_notification[0] == "1111111111"
    assert "awaiting approval" in employee_notification[1].lower()

    assert manager_notification[0] == "1234567890"
    assert "Leave approval required" in manager_notification[1]

    keyboard = manager_notification[2]
    buttons = keyboard["inline_keyboard"][0]

    assert buttons[0]["text"] == "Approve"
    assert buttons[0]["callback_data"] == "approve:1111111111"
    assert buttons[1]["text"] == "Reject"
    assert buttons[1]["callback_data"] == "reject:1111111111"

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
        json=telegram_callback(
            1007,
            1234567890,
            "approve:1111111111",
            "callback-manager-approved",
        ),
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "approve"

    graph_mock.invoke.assert_called_once()
    assert send_message.await_count == 1
    assert telegram_mock.await_count == 2

    assert telegram_mock.await_args_list[0].args[0] == "answerCallbackQuery"
    assert telegram_mock.await_args_list[1].args[0] == "editMessageText"


def test_telegram_hr_approval_callback_resumes_graph(monkeypatch):
    """An active HR employee can approve a request assigned to HR."""

    configure_telegram(monkeypatch)

    pending_action = {
        "type": "leave_approval",
        "approver_id": "EMP005",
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
            SimpleNamespace(content="Leave approved by HR."),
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
        json=telegram_callback(
            1013,
            5555555555,
            "approve:1111111111",
            "callback-hr-approved",
        ),
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "approve"
    graph_mock.invoke.assert_called_once()
    assert send_message.await_count == 1


def test_telegram_wrong_approver_cannot_approve_hr_request(monkeypatch):
    """A Manager cannot approve a request assigned to HR."""

    configure_telegram(monkeypatch)

    pending_action = {
        "type": "leave_approval",
        "approver_id": "EMP005",
    }

    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: {"action": pending_action},
    )

    graph_mock = Mock()
    monkeypatch.setattr(api, "graph", graph_mock)

    telegram_mock = AsyncMock()
    monkeypatch.setattr(api, "telegram_call", telegram_mock)

    response = client.post(
        "/webhook/telegram",
        json=telegram_callback(
            1014,
            1234567890,
            "approve:1111111111",
            "callback-wrong-approver",
        ),
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Wrong approver."
    graph_mock.invoke.assert_not_called()


def test_telegram_hr_receives_hr_approval_notification(monkeypatch):
    """An HR-assigned approval is sent to the mapped HR Telegram account."""

    configure_telegram(monkeypatch)

    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: None,
    )

    pending_action = {
        "type": "leave_approval",
        "approver_id": "EMP005",
        "employee_id": "EMP006",
        "leave_type": "Casual",
        "leave_days": 2,
        "request_id": "TEST-HR-REQUEST-01",
    }

    graph_mock = Mock()
    graph_mock.invoke.return_value = {
        "__interrupt__": [
            SimpleNamespace(value={"action": pending_action})
        ],
        "messages": [
            SimpleNamespace(content="Request submitted.")
        ],
    }
    monkeypatch.setattr(api, "graph", graph_mock)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    response = client.post(
        "/webhook/telegram",
        json=telegram_message(
            1015,
            1111111111,
            "I need two days of casual leave.",
        ),
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert send_message.await_count == 2

    employee_call = send_message.await_args_list[0].args
    hr_call = send_message.await_args_list[1].args

    assert employee_call[0] == "1111111111"
    assert hr_call[0] == "5555555555"
    assert "Leave approval required" in hr_call[1]
    assert "TEST-HR-REQUEST-01" in hr_call[1]

    keyboard = hr_call[2]
    buttons = keyboard["inline_keyboard"][0]

    assert buttons[0]["callback_data"] == "approve:1111111111"
    assert buttons[1]["callback_data"] == "reject:1111111111"


def test_telegram_duplicate_update_is_ignored(monkeypatch):
    configure_telegram(monkeypatch)

    monkeypatch.setattr(
        api,
        "get_pending_interrupt",
        lambda config: None,
    )

    graph_mock = Mock()
    graph_mock.invoke.return_value = {
        "messages": [
            SimpleNamespace(content="Hello! How can I help?")
        ],
        "pending_action": None,
    }
    monkeypatch.setattr(api, "graph", graph_mock)

    send_message = AsyncMock()
    monkeypatch.setattr(api, "send_telegram_message", send_message)

    payload = telegram_message(9999, 1111111111)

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
    assert graph_mock.invoke.call_count == 1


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
        json=telegram_message(
            1012,
            1111111111,
            "Is my leave request pending?",
        ),
        headers=telegram_headers(),
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Approval already pending."
    assert send_message.await_count == 2

    manager_call = send_message.await_args_list[0].args
    assert manager_call[0] == "1234567890"
    assert "Leave approval required" in manager_call[1]
    assert "TEST-RETRY-01" in manager_call[1]

    keyboard = manager_call[2]
    buttons = keyboard["inline_keyboard"][0]
    assert buttons[0]["text"] == "Approve"
    assert buttons[0]["callback_data"] == "approve:1111111111"
    assert buttons[1]["text"] == "Reject"
    assert buttons[1]["callback_data"] == "reject:1111111111"

    employee_call = send_message.await_args_list[1].args
    assert employee_call[0] == "1111111111"
    assert "still awaiting approval" in employee_call[1].lower()

    graph_mock.invoke.assert_not_called()
