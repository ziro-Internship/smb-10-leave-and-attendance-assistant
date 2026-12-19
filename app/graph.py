
"""The agent graph with human approval for risky tools."""

from pathlib import Path

from langchain_core.messages import AIMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt

from app.llm import get_llm
from app.state import AgentState
from app.tools import NEEDS_APPROVAL, TOOLS


SYSTEM_PROMPT = (
    Path(__file__).parent / "prompts" / "system.md"
).read_text(encoding="utf-8")


def build_graph(llm=None, checkpointer=None):
    model = (llm or get_llm()).bind_tools(TOOLS)

    def agent(state: AgentState):
        reply = model.invoke(
            [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        )
        return {"messages": [reply]}

    def after_agent(state: AgentState):
        last = state["messages"][-1]

        if isinstance(last, AIMessage) and last.tool_calls:
            return "approval"

        return END

    def approval(state: AgentState):
        calls = state["messages"][-1].tool_calls

        risky = [
            call for call in calls
            if call["name"] in NEEDS_APPROVAL
        ]

        # Support manual approval through graph.update_state().
        if state.get("approved"):
            return {
                "pending_action": None,
                "approved": False,
                "approval_denied": False,
            }

        if risky:
            return {
                "pending_action": risky[0],
                "approval_denied": False,
            }

        return {
            "pending_action": None,
            "approval_denied": False,
        }

    def after_approval(state: AgentState):
        if state.get("pending_action"):
            return "wait_for_approval"

        return "tools"

    def wait_for_approval(state: AgentState):
        decision = interrupt({
            "type": "approval_required",
            "action": state["pending_action"],
        })

        if decision != "approve":
            return {
                "pending_action": None,
                "approval_denied": True,
            }

        return {
            "pending_action": None,
            "approved": False,
            "approval_denied": False,
        }

    def after_wait(state: AgentState):
        if state.get("approval_denied"):
            return END

        return "tools"

    graph_builder = StateGraph(AgentState)

    graph_builder.add_node("agent", agent)
    graph_builder.add_node("approval", approval)
    graph_builder.add_node("wait_for_approval", wait_for_approval)
    graph_builder.add_node("tools", ToolNode(TOOLS))

    graph_builder.add_edge(START, "agent")

    graph_builder.add_conditional_edges(
        "agent",
        after_agent,
        ["approval", END],
    )

    graph_builder.add_conditional_edges(
        "approval",
        after_approval,
        ["wait_for_approval", "tools"],
    )

    graph_builder.add_conditional_edges(
        "wait_for_approval",
        after_wait,
        ["tools", END],
    )

    graph_builder.add_edge("tools", "agent")

    return graph_builder.compile(
        checkpointer=checkpointer or MemorySaver()
    )
