
"""The agent's state: everything it remembers while it works."""

from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], add_messages]
    pending_action: dict[str, Any] | None
    approved: bool
    approval_denied: bool
    structured_response: dict[str, Any] | None
    authenticated_employee_id: str | None
