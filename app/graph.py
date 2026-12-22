"""The agent graph with human approval for risky tools."""

from pathlib import Path

from langchain_core.messages import AIMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt

from app.llm import AgentResponse, get_llm, response_parser
from app.state import AgentState
from app.tools import NEEDS_APPROVAL, TOOLS


SYSTEM_PROMPT = (
    Path(__file__).parent / "prompts" / "system.md"
).read_text(encoding="utf-8")


def build_graph(llm=None, checkpointer=None):
    base_model = llm or get_llm()
    model = base_model.bind_tools(TOOLS)

    def agent(state: AgentState):
        reply = model.invoke(
            [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        )
        return {"messages": [reply]}

    def after_agent(state: AgentState):
        last = state["messages"][-1]

        if isinstance(last, AIMessage) and last.tool_calls:
            return "approval"

        return "format_response"

    def format_response(state: AgentState):
        if state.get("pending_action") or state.get("approval_denied"):
            return {}

        last = state["messages"][-1]
        prior_content = (
            last.content if isinstance(last, AIMessage) else str(last.content)
        )

        structured_prompt = (
            SYSTEM_PROMPT
            + "\n\nProduce the final response as valid JSON matching these instructions:\n"
            + response_parser.get_format_instructions()
        )

        final_model = base_model
        try:
            final_reply = final_model.invoke(
                [SystemMessage(content=structured_prompt), *state["messages"]]
            )
            content = str(final_reply.content)
        except Exception:
            content = str(prior_content)

        try:
            parsed = response_parser.parse(str(content))
            structured = parsed.model_dump()
        except Exception:
            try:
                parsed = response_parser.parse(str(prior_content))
                structured = parsed.model_dump()
            except Exception:
                structured = AgentResponse(
                    status="info",
                    message=str(content),
                ).model_dump()

        return {"structured_response": structured}

    def approval(state: AgentState):
        calls = state["messages"][-1].tool_calls

        risky = [
            call for call in calls
            if call["name"] in NEEDS_APPROVAL
        ]

        if risky:
            # If there are multiple calls, disclose the entire batch.
            # Approval of the batch authorizes all calls in that message.
            if len(calls) > 1:
                pending_action = {
                    "id": "approval_batch",
                    "name": "multiple_tool_calls",
                    "args": {
                        "actions": [
                            {
                                "name": call["name"],
                                "args": call["args"],
                            }
                            for call in calls
                        ]
                    },
                }
            else:
                pending_action = risky[0]

            return {
                "pending_action": pending_action,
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
    graph_builder.add_node("format_response", format_response)
    graph_builder.add_node("approval", approval)
    graph_builder.add_node("wait_for_approval", wait_for_approval)
    graph_builder.add_node("tools", ToolNode(TOOLS))

    graph_builder.add_edge(START, "agent")

    graph_builder.add_conditional_edges(
        "agent",
        after_agent,
        ["approval", "format_response"],
    )

    graph_builder.add_edge("format_response", END)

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
