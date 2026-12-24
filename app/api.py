"""HTTP API for the Leave and Attendance Assistant."""

import json

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.graph import build_graph

load_dotenv()

app = FastAPI(title="Leave and Attendance Assistant")
graph = build_graph()


class ChatIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=4000)


class ApproveIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    approve: bool
    approver_id: str | None = Field(default=None, min_length=1, max_length=100)


def get_config(thread_id: str):
    return {"configurable": {"thread_id": thread_id}}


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


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat")
def chat(body: ChatIn):
    config = get_config(body.thread_id)

    if get_pending_interrupt(config):
        raise HTTPException(
            status_code=409,
            detail="An approval is pending. Resolve it before sending another message.",
        )

    out = graph.invoke(
        {"messages": [HumanMessage(content=body.message)]},
        config,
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
def approve(body: ApproveIn):
    config = get_config(body.thread_id)

    interrupt_data = get_pending_interrupt(config)

    if not interrupt_data:
        raise HTTPException(
            status_code=409,
            detail="There is no pending approval for this thread.",
        )

    action = interrupt_data.get("action", {})

    if action.get("type") == "leave_approval":
        expected_approver = action.get("approver_id")

        if not body.approver_id:
            raise HTTPException(
                status_code=400,
                detail="approver_id is required for leave approval.",
            )

        if body.approver_id != expected_approver:
            raise HTTPException(
                status_code=403,
                detail="Only the designated approver can approve this leave request.",
            )

    decision = "approve" if body.approve else "reject"

    out = graph.invoke(
        Command(resume=decision),
        config,
    )

    tool_result = get_latest_tool_result(out.get("messages", []))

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
