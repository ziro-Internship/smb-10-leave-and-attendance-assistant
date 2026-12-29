"""HTTP and Telegram API for the Leave and Attendance Assistant."""

import hmac
import json
import os
import sqlite3
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.types import Command
from langfuse.langchain import CallbackHandler
from pydantic import BaseModel, Field

from app.graph import build_graph
from app.tools.leave_tools import (
    is_active_employee,
    get_active_employee_role,
)

load_dotenv()

app = FastAPI(title="Leave and Attendance Assistant")

# Persistent LangGraph checkpoints for approval workflows.
CHECKPOINT_DIR = Path(
    os.getenv(
        "CHECKPOINT_DIR",
        str(Path(__file__).resolve().parents[1] / "data" / "checkpoints"),
    )
)
CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

checkpoint_connection = sqlite3.connect(
    CHECKPOINT_DIR / "graph_checkpoints.sqlite",
    check_same_thread=False,
)

checkpointer = SqliteSaver(checkpoint_connection)
checkpointer.setup()
graph = build_graph(checkpointer=checkpointer)

# In-memory Telegram webhook deduplication.
# These sets are shared only within this running server process.
processed_telegram_updates: set[int] = set()
processing_telegram_updates: set[int] = set()

TELEGRAM_API = "https://api.telegram.org/bot"


class ChatIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=4000)


class ApproveIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    approve: bool
    approver_id: str | None = Field(default=None, min_length=1, max_length=100)


def require_api_access_key(api_key: str | None):
    """Reject requests without the configured API access key."""

    expected_key = os.getenv("API_ACCESS_KEY", "")

    if (
        not expected_key
        or not api_key
        or not hmac.compare_digest(api_key, expected_key)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API access key.",
        )


def get_config(thread_id: str):
    return {"configurable": {"thread_id": thread_id}}

def get_trace_config(config):
    """Attach Langfuse tracing when credentials are configured."""

    required = (
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_HOST",
    )

    if not all(os.getenv(key) for key in required):
        return config

    return {
        **config,
        "callbacks": [CallbackHandler()],
    }


def get_pending_interrupt(config):
    """Return the active graph interrupt, if one exists."""

    snapshot = graph.get_state(config)

    for task in snapshot.tasks:
        if task.interrupts:
            return task.interrupts[0].value

    return None


def get_latest_tool_result(messages):
    """Return the latest tool result as a dictionary, if available."""

    for message in reversed(messages):
        if isinstance(message, ToolMessage):
            try:
                result = json.loads(message.content)
                return result if isinstance(result, dict) else None
            except (TypeError, json.JSONDecodeError):
                return None

    return None


def get_telegram_employee_map():
    """Load Telegram user ID to employee ID mappings."""

    raw_mapping = os.getenv("TELEGRAM_EMPLOYEE_MAP", "{}")

    try:
        mapping = json.loads(raw_mapping)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500,
            detail="TELEGRAM_EMPLOYEE_MAP must contain valid JSON.",
        ) from exc

    if not isinstance(mapping, dict):
        raise HTTPException(
            status_code=500,
            detail="TELEGRAM_EMPLOYEE_MAP must be a JSON object.",
        )

    return {str(key): str(value) for key, value in mapping.items()}


def get_telegram_chat_id(employee_id: str) -> str | None:
    """Return the Telegram chat ID mapped to an employee."""

    normalized_id = str(employee_id or "").strip().upper()

    if not normalized_id:
        return None

    employee_map = get_telegram_employee_map()

    for chat_id, mapped_employee_id in employee_map.items():
        if str(mapped_employee_id).strip().upper() == normalized_id:
            return str(chat_id)

    return None


async def telegram_call(method: str, payload: dict):
    """Call the Telegram Bot API safely."""

    token = os.getenv("TELEGRAM_BOT_TOKEN")

    if not token:
        raise HTTPException(
            status_code=500,
            detail="Telegram bot token is not configured.",
        )

    url = f"{TELEGRAM_API}{token}/{method}"

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            result = response.json()

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=502,
            detail="Telegram API request timed out.",
        ) from None

    except httpx.HTTPStatusError:
        raise HTTPException(
            status_code=502,
            detail="Telegram API returned an HTTP error.",
        ) from None

    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to the Telegram API.",
        ) from None

    except ValueError:
        raise HTTPException(
            status_code=502,
            detail="Telegram API returned an invalid response.",
        ) from None

    if not isinstance(result, dict) or not result.get("ok"):
        raise HTTPException(
            status_code=502,
            detail="Telegram API request failed.",
        )

    return result.get("result")


async def send_telegram_message(
    chat_id: str,
    message: str,
    reply_markup: dict | None = None,
):
    """Send a Telegram message, optionally with inline buttons."""

    payload = {
        "chat_id": chat_id,
        "text": message,
    }

    if reply_markup:
        payload["reply_markup"] = reply_markup

    return await telegram_call("sendMessage", payload)


def create_approval_keyboard(thread_id: str):
    """Create approval buttons for a pending leave request."""

    return {
        "inline_keyboard": [
            [
                {
                    "text": "Approve",
                    "callback_data": f"approve:{thread_id}",
                },
                {
                    "text": "Reject",
                    "callback_data": f"reject:{thread_id}",
                },
            ]
        ]
    }


async def notify_leave_approver(
    pending_action: dict,
    thread_id: str,
    employee_chat_id: str,
):
    """Notify the exact assigned Manager or HR approver."""

    approver_id = str(
        pending_action.get("approver_id", "")
    ).strip().upper()

    approver_role = get_active_employee_role(approver_id)

    if approver_role not in ("MANAGER", "HR"):
        await send_telegram_message(
            employee_chat_id,
            "Your leave request is pending because its assigned approver "
            "is not an active Manager or HR employee. "
            "Please contact the administrator.",
        )
        return False

    approver_chat_id = get_telegram_chat_id(approver_id)

    if not approver_chat_id:
        await send_telegram_message(
            employee_chat_id,
            f"Your leave request is assigned to {approver_role} "
            f"({approver_id}), but no Telegram account is linked "
            "to that approver. Your request remains pending. "
            "Please ask the administrator to configure the approver's "
            "Telegram account.",
        )
        return False

    approval_text = (
        f"Leave approval required ({approver_role})\n\n"
        f"Employee: {pending_action.get('employee_id')}\n"
        f"Leave type: {pending_action.get('leave_type')}\n"
        f"Days: {pending_action.get('leave_days')}\n"
        f"Request ID: {pending_action.get('request_id')}\n\n"
        "Please review this request."
    )

    await send_telegram_message(
        approver_chat_id,
        approval_text,
        create_approval_keyboard(thread_id),
    )

    return True


def resolve_approval(body: ApproveIn):
    """Reuse the existing LangGraph approval workflow."""

    config = get_config(body.thread_id)
    interrupt_data = get_pending_interrupt(config)

    if not interrupt_data:
        raise HTTPException(
            status_code=409,
            detail="There is no pending approval for this thread.",
        )

    action = interrupt_data.get("action", {})

    if action.get("type") == "leave_approval":
        expected_approver = str(
            action.get("approver_id", "")
        ).strip().upper()

        if not body.approver_id:
            raise HTTPException(
                status_code=400,
                detail="approver_id is required for leave approval.",
            )

        supplied_approver = str(body.approver_id).strip().upper()

        if supplied_approver != expected_approver:
            raise HTTPException(
                status_code=403,
                detail="Only the designated approver can approve this leave request.",
            )

    decision = "approve" if body.approve else "reject"

    out = graph.invoke(
        Command(resume=decision),
        get_trace_config(config),
    )

    tool_result = get_latest_tool_result(out.get("messages", []))

    if body.approve and action.get("type") == "leave_approval":
        if tool_result is None or tool_result.get("status") != "success":
            raise HTTPException(
                status_code=500,
                detail="The leave request approval could not be recorded successfully.",
            )

    if not body.approve:
        if action.get("type") == "leave_approval":
            if tool_result is None or tool_result.get("status") != "rejected":
                raise HTTPException(
                    status_code=500,
                    detail="The graph did not confirm that the leave request was rejected.",
                )

            message = tool_result.get(
                "message",
                "The leave request was rejected.",
            )
            data = tool_result
            reply = "The leave request was rejected."

        else:
            message = "The requested action was rejected."
            data = None
            reply = "Okay, I won't do that."

        return {
            "reply": reply,
            "pending_action": None,
            "structured_response": {
                "status": "info",
                "message": message,
                "data": data,
            },
        }

    reply = (
        out["messages"][-1].content
        if out.get("messages")
        else "The approval workflow completed."
    )

    return {
        "reply": reply,
        "pending_action": out.get("pending_action"),
        "structured_response": out.get("structured_response"),
    }


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat")
def chat(
    body: ChatIn,
    api_key: str | None = Header(
        default=None,
        alias="X-API-Key",
    ),
):
    require_api_access_key(api_key)

    config = get_config(body.thread_id)

    if get_pending_interrupt(config):
        raise HTTPException(
            status_code=409,
            detail="An approval is pending. Resolve it before sending another message.",
        )

    out = graph.invoke(
        {"messages": [HumanMessage(content=body.message)]},
        get_trace_config(config),
    )

    interrupts = out.get("__interrupt__", ())
    pending_action = None

    if interrupts:
        pending_action = interrupts[0].value["action"]

    reply = (
        str(out["messages"][-1].content)
        if out.get("messages")
        else ""
    )

    if pending_action and not reply.strip():
        leave_type = pending_action.get("leave_type", "leave")
        request_id = pending_action.get("request_id", "your request")

        reply = (
            f"Your {leave_type} leave request ({request_id}) "
            "has been submitted and is awaiting manager approval."
        )

    return {
        "reply": reply,
        "pending_action": pending_action,
        "structured_response": (
            {
                "status": "pending_approval",
                "message": "This action requires human approval.",
                "data": pending_action,
            }
            if pending_action
            else out.get("structured_response")
        ),
    }


@app.post("/approve")
def approve(
    body: ApproveIn,
    api_key: str | None = Header(
        default=None,
        alias="X-API-Key",
    ),
):
    require_api_access_key(api_key)
    return resolve_approval(body)


@app.post("/webhook/telegram")
async def telegram_webhook(
    update: dict,
    telegram_secret: str | None = Header(
        default=None,
        alias="X-Telegram-Bot-Api-Secret-Token",
    ),
):
    """Receive Telegram messages and approval button callbacks."""

    expected_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")

    if (
        not expected_secret
        or not telegram_secret
        or not hmac.compare_digest(telegram_secret, expected_secret)
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid Telegram webhook secret.",
        )

    update_id = update.get("update_id")

    if not isinstance(update_id, int) or isinstance(update_id, bool):
        raise HTTPException(
            status_code=400,
            detail="Missing or invalid Telegram update_id.",
        )

    callback = update.get("callback_query")
    message = update.get("message")

    if callback is not None and not isinstance(callback, dict):
        raise HTTPException(
            status_code=400,
            detail="Invalid Telegram payload: callback_query must be an object.",
        )

    if message is not None and not isinstance(message, dict):
        raise HTTPException(
            status_code=400,
            detail="Invalid Telegram payload: message must be an object.",
        )

    # Validate callback fields.
    if callback is not None:
        callback_id = callback.get("id")
        callback_data = callback.get("data", "")
        callback_user = callback.get("from", {})
        callback_message = callback.get("message", {})

        if not isinstance(callback_id, str) or not callback_id:
            raise HTTPException(
                status_code=400,
                detail="Invalid Telegram payload: callback_query.id is required.",
            )

        if not isinstance(callback_data, str):
            raise HTTPException(
                status_code=400,
                detail="Invalid Telegram payload: callback_query.data must be a string.",
            )

        if not isinstance(callback_user, dict):
            raise HTTPException(
                status_code=400,
                detail="Invalid Telegram payload: callback_query.from must be an object.",
            )

        if not isinstance(callback_message, dict):
            raise HTTPException(
                status_code=400,
                detail="Invalid Telegram payload: callback_query.message must be an object.",
            )

        callback_chat = callback_message.get("chat", {})

        if not isinstance(callback_chat, dict):
            raise HTTPException(
                status_code=400,
                detail="Invalid Telegram payload: callback_query.message.chat must be an object.",
            )

    # Validate ordinary message fields.
    elif message is not None:
        message_text = message.get("text")

        if message_text is not None and not isinstance(message_text, str):
            raise HTTPException(
                status_code=400,
                detail="Invalid Telegram payload: message.text must be a string.",
            )

        if message_text:
            chat = message.get("chat", {})
            sender = message.get("from", {})

            if not isinstance(chat, dict):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid Telegram payload: message.chat must be an object.",
                )

            if not isinstance(sender, dict):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid Telegram payload: message.from must be an object.",
                )

    if (
        update_id in processed_telegram_updates
        or update_id in processing_telegram_updates
    ):
        return {
            "ok": True,
            "message": "Duplicate Telegram update ignored.",
        }

    processing_telegram_updates.add(update_id)

    try:
        # Handle Manager/HR Approve/Reject button clicks.
        if callback is not None:
            callback_id = callback["id"]
            callback_data = callback.get("data", "")

            callback_user_id = str(
                callback.get("from", {}).get("id", "")
            )

            callback_message = callback.get("message", {})
            callback_chat_id = str(
                callback_message.get("chat", {}).get("id", "")
            )

            employee_map = get_telegram_employee_map()
            mapped_employee_id = employee_map.get(callback_user_id)

            mapped_employee_id = (
                str(mapped_employee_id).strip().upper()
                if mapped_employee_id
                else None
            )

            approver_role = (
                get_active_employee_role(mapped_employee_id)
                if mapped_employee_id
                else None
            )

            # Approvals must originate from the mapped employee's
            # own private Telegram account.
            if (
                not mapped_employee_id
                or callback_user_id != callback_chat_id
                or approver_role not in ("MANAGER", "HR")
            ):
                await telegram_call(
                    "answerCallbackQuery",
                    {
                        "callback_query_id": callback_id,
                        "text": "You are not authorized to use this approval button.",
                        "show_alert": True,
                    },
                )

                result = {
                    "ok": True,
                    "message": "Unauthorized callback ignored.",
                }

            else:
                try:
                    decision, thread_id = callback_data.split(":", 1)
                except ValueError:
                    decision = ""
                    thread_id = ""

                if not thread_id or decision not in ("approve", "reject"):
                    await telegram_call(
                        "answerCallbackQuery",
                        {
                            "callback_query_id": callback_id,
                            "text": "Invalid approval request.",
                            "show_alert": True,
                        },
                    )

                    result = {
                        "ok": True,
                        "message": "Invalid callback.",
                    }

                else:
                    config = get_config(thread_id)
                    interrupt_data = get_pending_interrupt(config)

                    if not interrupt_data:
                        await telegram_call(
                            "answerCallbackQuery",
                            {
                                "callback_query_id": callback_id,
                                "text": "This request has already been resolved.",
                                "show_alert": True,
                            },
                        )

                        result = {
                            "ok": True,
                            "message": "No pending approval.",
                        }

                    else:
                        action = interrupt_data.get("action", {})

                        expected_approver = str(
                            action.get("approver_id", "")
                        ).strip().upper()

                        if (
                            action.get("type") != "leave_approval"
                            or expected_approver != mapped_employee_id
                        ):
                            await telegram_call(
                                "answerCallbackQuery",
                                {
                                    "callback_query_id": callback_id,
                                    "text": "This request is not assigned to your account.",
                                    "show_alert": True,
                                },
                            )

                            result = {
                                "ok": True,
                                "message": "Wrong approver.",
                            }

                        else:
                            try:
                                resolve_approval(
                                    ApproveIn(
                                        thread_id=thread_id,
                                        approve=(decision == "approve"),
                                        approver_id=mapped_employee_id,
                                    )
                                )

                            except HTTPException as exc:
                                await telegram_call(
                                    "answerCallbackQuery",
                                    {
                                        "callback_query_id": callback_id,
                                        "text": exc.detail,
                                        "show_alert": True,
                                    },
                                )

                                result = {
                                    "ok": True,
                                    "message": "Approval could not be completed.",
                                }

                            else:
                                approved = decision == "approve"

                                final_message = (
                                    "Leave request approved and recorded."
                                    if approved
                                    else "Leave request rejected. No leave balance was deducted."
                                )

                                await telegram_call(
                                    "answerCallbackQuery",
                                    {
                                        "callback_query_id": callback_id,
                                        "text": (
                                            "Approval recorded."
                                            if approved
                                            else "Rejection recorded."
                                        ),
                                    },
                                )

                                message_id = callback_message.get("message_id")

                                if message_id:
                                    await telegram_call(
                                        "editMessageText",
                                        {
                                            "chat_id": callback_chat_id,
                                            "message_id": message_id,
                                            "text": final_message,
                                        },
                                    )

                                await send_telegram_message(
                                    thread_id,
                                    final_message,
                                )

                                result = {
                                    "ok": True,
                                    "message": "Approval workflow completed.",
                                    "decision": decision,
                                }

        else:
            # Handle ordinary employee messages.
            message = update.get("message") or {}
            text = message.get("text")

            if not text:
                result = {
                    "ok": True,
                    "message": "No text message to process.",
                }

            else:
                chat = message.get("chat", {})
                sender = message.get("from", {})

                chat_id = str(chat.get("id", ""))
                sender_id = str(sender.get("id", ""))

                if chat.get("type") != "private" or not chat_id:
                    result = {
                        "ok": True,
                        "message": "Only private chats are supported.",
                    }

                elif sender_id != chat_id:
                    result = {
                        "ok": True,
                        "message": "Telegram sender/chat mismatch.",
                    }

                else:
                    employee_map = get_telegram_employee_map()
                    employee_id = employee_map.get(sender_id)

                    if not employee_id:
                        await send_telegram_message(
                            chat_id,
                            "Your Telegram account is not registered for this demo. "
                            "Please contact the administrator.",
                        )

                        result = {
                            "ok": True,
                            "message": "Unmapped Telegram account.",
                        }

                    elif not is_active_employee(employee_id):
                        await send_telegram_message(
                            chat_id,
                            "Your registered employee account is invalid or inactive. "
                            "Please contact the administrator.",
                        )

                        result = {
                            "ok": True,
                            "message": "Invalid or inactive employee mapping.",
                        }

                    else:
                        config = get_config(chat_id)
                        pending_interrupt = get_pending_interrupt(config)

                        if pending_interrupt:
                            # Retry delivery to the assigned approver.
                            pending_action = pending_interrupt.get("action", {})

                            if pending_action.get("type") == "leave_approval":
                                await notify_leave_approver(
                                    pending_action,
                                    chat_id,
                                    chat_id,
                                )

                            await send_telegram_message(
                                chat_id,
                                "Your previous request is still awaiting approval. "
                                "Please wait for its decision.",
                            )

                            result = {
                                "ok": True,
                                "message": "Approval already pending.",
                            }

                        else:
                            # Pass the mapped Telegram identity as trusted graph state.
                            out = graph.invoke(
                                {
                                    "messages": [HumanMessage(content=text)],
                                    "authenticated_employee_id": employee_id,
                                },
                                get_trace_config(config),
                            )

                            interrupts = out.get("__interrupt__", ())
                            pending_action = None

                            if interrupts:
                                pending_action = interrupts[0].value.get(
                                    "action",
                                    {},
                                )

                            reply = (
                                str(out["messages"][-1].content)
                                if out.get("messages")
                                else ""
                            )

                            if pending_action:
                                leave_type = pending_action.get(
                                    "leave_type",
                                    "leave",
                                )
                                request_id = pending_action.get(
                                    "request_id",
                                    "your request",
                                )

                                reply = (
                                    f"Your {leave_type} leave request ({request_id}) "
                                    "is awaiting approval."
                                )

                            if not reply.strip():
                                reply = "I received your message. Please try again."

                            await send_telegram_message(chat_id, reply)

                            if (
                                pending_action
                                and pending_action.get("type") == "leave_approval"
                            ):
                                await notify_leave_approver(
                                    pending_action,
                                    chat_id,
                                    chat_id,
                                )

                            result = {
                                "ok": True,
                                "message": "Telegram update processed.",
                            }

        # Mark the update complete only after processing finishes successfully.
        processed_telegram_updates.add(update_id)

        # Keep the in-memory cache bounded.
        if len(processed_telegram_updates) > 10000:
            processed_telegram_updates.pop()

        return result

    except Exception:
        # Allow Telegram to retry if processing fails.
        processed_telegram_updates.discard(update_id)
        raise

    finally:
        processing_telegram_updates.discard(update_id)
