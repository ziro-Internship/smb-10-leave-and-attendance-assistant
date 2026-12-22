
"""Picks the language model (Day 8).

With LLM_MODEL set (see .env.example) the real model is used. Without it,
OfflineLLM runs a tiny rule-based stand-in so the graph, tests and evals
work with no API key.
"""

import os
import re
import uuid
from typing import Literal

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field


class OfflineLLM:
    """Rule-based stand-in for an LLM. Good enough to test the wiring, not to ship."""

    def bind_tools(self, _tools):
        return self

    def invoke(self, messages: list[BaseMessage]) -> AIMessage:
        last = messages[-1]

        if isinstance(last, ToolMessage):
            return AIMessage(
                content=f"Here is what I found: {last.content}"
            )

        text = last.content if isinstance(last, HumanMessage) else ""
        text = text if isinstance(text, str) else str(text)

        # Handle employee leave-balance questions.
        employee = re.search(r"\bEMP\d+\b", text, re.I)

        if re.search(
            r"\bleave\s+balance\b|\bbalance\s+of\s+leave\b",
            text,
            re.I,
        ):
            if employee:
                return _call(
                    "get_leave_balance",
                    {"employee_id": employee.group(0).upper()},
                )

            return AIMessage(
                content=(
                    "Please provide your employee ID so I can check "
                    "your leave balance."
                )
            )

        # Handle record lookup requests.
        found = re.search(
            r"(?:find|look ?up|search)\s+(.+)",
            text,
            re.I,
        )

        if found:
            return _call(
                "lookup_record",
                {"query": found.group(1).strip(" .?!")},
            )

        # Handle message requests.
        sent = re.search(
            r"(?:send|message)\s+(\w+)\s*[:,-]\s*(.+)",
            text,
            re.I,
        )

        if sent:
            return _call(
                "send_message",
                {
                    "to": sent.group(1),
                    "text": sent.group(2).strip(),
                },
            )

        return AIMessage(
            content=(
                "I can check leave balances, look up records "
                "('find <name or city>'), or send a message "
                "('send <name>: <text>')."
            )
        )


class AgentResponse(BaseModel):
    """Structured response returned by the Leave and Attendance Assistant."""

    status: Literal[
        "success",
        "error",
        "pending_approval",
        "info",
    ] = Field(description="Status of the assistant's response")

    message: str = Field(
        description="A clear response written in simple English"
    )

    data: dict | list | None = Field(
        default=None,
        description="Optional structured information from a tool",
    )


response_parser = PydanticOutputParser(
    pydantic_object=AgentResponse
)


def _call(name: str, args: dict) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": name,
                "args": args,
                "id": f"call_{uuid.uuid4().hex[:8]}",
            }
        ],
    )


def get_llm():
    model = os.getenv("LLM_MODEL", "").strip()

    if not model:
        return OfflineLLM()

    from langchain.chat_models import init_chat_model

    return init_chat_model(model, temperature=0)
