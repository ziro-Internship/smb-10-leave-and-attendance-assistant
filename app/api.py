"""HTTP API for your agent (Day 12). Run: uvicorn app.api:app --reload"""

from dotenv import load_dotenv
from fastapi import FastAPI
from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.graph import build_graph

load_dotenv()

app = FastAPI(title="Agent API")
graph = build_graph()


class ChatIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=4000)


class ApproveIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    approve: bool


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat")
def chat(body: ChatIn):
    config = {
        "configurable": {
            "thread_id": body.thread_id
        }
    }

    out = graph.invoke(
        {"messages": [HumanMessage(content=body.message)]},
        config,
    )

    interrupts = out.get("__interrupt__", ())
    pending_action = None

    if interrupts:
        pending_action = interrupts[0].value["action"]

    return {
        "reply": out["messages"][-1].content,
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
    config = {
        "configurable": {
            "thread_id": body.thread_id
        }
    }

    decision = "approve" if body.approve else "reject"

    out = graph.invoke(
        Command(resume=decision),
        config,
    )

    if not body.approve:
        return {
            "reply": "Okay, I won't do that.",
            "pending_action": None,
            "structured_response": {
                "status": "info",
                "message": "The requested action was rejected.",
                "data": None,
            },
        }

    # Return the actual tool result after approval.
    tool_result = next(
        (
            message for message in reversed(out["messages"])
            if isinstance(message, ToolMessage)
        ),
        None,
    )

    reply = (
        tool_result.content
        if tool_result
        else out["messages"][-1].content
    )

    return {
        "reply": reply,
        "pending_action": out.get("pending_action"),
        "structured_response": out.get("structured_response"),
    }