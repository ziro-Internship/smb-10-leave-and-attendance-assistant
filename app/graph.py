"""The agent graph with human approval for risky tools and leave requests."""

import json
from pathlib import Path

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt

from app.llm import AgentResponse, get_llm, response_parser
from app.state import AgentState
from app.tools import NEEDS_APPROVAL, TOOLS
from app.tools.leave_tools import (
    record_leave,
    reject_leave_request,
    request_manager_approval,
)


SYSTEM_PROMPT = (
    Path(__file__).parent / "prompts" / "system.md"
).read_text(encoding="utf-8")


# The LLM must never call record_leave directly.
MODEL_TOOLS = [
    tool for tool in TOOLS
    if tool.name != "record_leave"
]

# ToolNode also excludes record_leave. The graph calls it only after approval.
EXECUTABLE_TOOLS = MODEL_TOOLS

# Telegram-authenticated employee identity must override LLM-supplied IDs.
AUTHENTICATED_EMPLOYEE_TOOLS = {
    "check_leave_rules",
    "request_manager_approval",
}

AUTHENTICATED_REQUESTER_TOOLS = {
    "get_leave_balance",
    "get_attendance_summary",
    "get_leave_history",
}


def build_graph(llm=None, checkpointer=None):
    base_model = llm or get_llm()
    model = base_model.bind_tools(MODEL_TOOLS)

    def agent(state: AgentState):
        reply = model.invoke(
            [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        )

        authenticated_employee_id = state.get(
            "authenticated_employee_id"
        )

        if reply.tool_calls:
            secured_tool_calls = []

            for call in reply.tool_calls:
                secured_call = dict(call)

                if call["name"] in AUTHENTICATED_EMPLOYEE_TOOLS:
                    secured_args = dict(call.get("args") or {})
                    secured_args["employee_id"] = authenticated_employee_id or ""
                    secured_call["args"] = secured_args

                elif call["name"] in AUTHENTICATED_REQUESTER_TOOLS:
                    secured_args = dict(call.get("args") or {})
                    secured_args["requester_id"] = authenticated_employee_id or ""
                    secured_call["args"] = secured_args

                secured_tool_calls.append(secured_call)

            reply = reply.model_copy(
                update={"tool_calls": secured_tool_calls}
            )

        return {"messages": [reply]}

    def after_agent(state: AgentState):
        last = state["messages"][-1]

        if isinstance(last, AIMessage) and last.tool_calls:
            names = [call["name"] for call in last.tool_calls]

            if "request_manager_approval" in names:
                return "leave_request"

            if "record_leave" in names:
                return "blocked_leave_record"

            return "approval"

        return "format_response"

    def format_response(state: AgentState):
        if state.get("pending_action") or state.get("approval_denied"):
            return {}

        last = state["messages"][-1]
        prior_content = str(last.content)

        structured_prompt = (
            SYSTEM_PROMPT
            + "\n\nProduce the final response as valid JSON matching these instructions:\n"
            + response_parser.get_format_instructions()
        )

        try:
            final_reply = base_model.invoke(
                [SystemMessage(content=structured_prompt), *state["messages"]]
            )
            content = str(final_reply.content)
        except Exception:
            content = prior_content

        try:
            parsed = response_parser.parse(content)
            structured = parsed.model_dump()
        except Exception:
            try:
                parsed = response_parser.parse(prior_content)
                structured = parsed.model_dump()
            except Exception:
                structured = AgentResponse(
                    status="info",
                    message=content,
                ).model_dump()

        return {"structured_response": structured}

    # ---------------- Leave request workflow ----------------

    def leave_request(state: AgentState):
        """Create a Pending request before asking for human approval."""

        calls = state["messages"][-1].tool_calls

        if len(calls) != 1:
            messages = [
                ToolMessage(
                    content=json.dumps({
                        "error": (
                            "Submit a leave request separately. "
                            "Mixed tool calls are not allowed."
                        )
                    }),
                    tool_call_id=call["id"],
                )
                for call in calls
            ]
            return {
                "messages": messages,
                "pending_action": None,
            }

        call = calls[0]

        if call["name"] != "request_manager_approval":
            return {
                "messages": [
                    ToolMessage(
                        content='{"error": "Invalid leave approval action."}',
                        tool_call_id=call["id"],
                    )
                ],
                "pending_action": None,
            }

        result = request_manager_approval.invoke(call["args"])

        if result.get("status") != "pending_approval":
            return {
                "messages": [
                    ToolMessage(
                        content=json.dumps(result, default=str),
                        tool_call_id=call["id"],
                    )
                ],
                "pending_action": None,
            }

        return {
            "pending_action": {
                "type": "leave_approval",
                "tool_call_id": call["id"],
                "request_id": result["request_id"],
                "employee_id": result["employee_id"],
                "leave_type": result["leave_type"],
                "leave_days": result["leave_days"],
                "approver_id": result["approver_id"],
                "approval_route": result["approval_route"],
            },
            "approval_denied": False,
        }

    def wait_for_leave_approval(state: AgentState):
        """Pause until a valid human approval decision is received."""

        decision = interrupt({
            "type": "leave_approval_required",
            "action": state["pending_action"],
        })

        if decision not in ("approve", "reject"):
            raise ValueError(
                "Invalid approval decision. Use 'approve' or 'reject'."
            )

        if decision == "reject":
            return {
                "approved": False,
                "approval_denied": True,
            }

        return {
            "approved": True,
            "approval_denied": False,
        }

    def after_leave_approval(state: AgentState):
        if state.get("approved"):
            return "finalize_leave"

        return "reject_leave"


    def finalize_leave(state: AgentState):
        """Record leave only after human approval and verify the result."""

        action = state["pending_action"]
        result = record_leave.invoke({
            "request_id": action["request_id"],
        })

        succeeded = (
            isinstance(result, dict)
            and result.get("status") == "success"
        )

        if not succeeded:
            result = {
                **result,
                "status": "error",
                "message": result.get(
                    "error",
                    "Leave approval could not be recorded.",
                ),
            }

        return {
            "messages": [
                ToolMessage(
                    content=json.dumps(result, default=str),
                    tool_call_id=action["tool_call_id"],
                )
            ],
            "pending_action": None,
            "approved": False,
            "approval_denied": not succeeded,
        }

    def reject_leave(state: AgentState):
        """Reject the pending request without changing its balance."""

        action = state["pending_action"]
        result = reject_leave_request(action["request_id"])

        return {
            "messages": [
                ToolMessage(
                    content=json.dumps(result, default=str),
                    tool_call_id=action["tool_call_id"],
                )
            ],
            "pending_action": None,
            "approved": False,
            "approval_denied": False,
        }

    def blocked_leave_record(state: AgentState):
        """Block direct attempts to call record_leave."""

        calls = state["messages"][-1].tool_calls

        return {
            "messages": [
                ToolMessage(
                    content=(
                        '{"error": "Leave recording is only permitted '
                        'after the human approval workflow."}'
                    ),
                    tool_call_id=call["id"],
                )
                for call in calls
            ]
        }

    # ---------------- Existing general approval workflow ----------------

    def approval(state: AgentState):
        calls = state["messages"][-1].tool_calls

        risky = [
            call for call in calls
            if call["name"] in NEEDS_APPROVAL
        ]

        if risky:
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

        if decision not in ("approve", "reject"):
            raise ValueError(
                "Invalid approval decision. Use 'approve' or 'reject'."
            )

        if decision == "reject":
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

    # ---------------- Graph construction ----------------

    graph_builder = StateGraph(AgentState)

    graph_builder.add_node("agent", agent)
    graph_builder.add_node("format_response", format_response)
    graph_builder.add_node("approval", approval)
    graph_builder.add_node("wait_for_approval", wait_for_approval)
    graph_builder.add_node("tools", ToolNode(EXECUTABLE_TOOLS))

    graph_builder.add_node("leave_request", leave_request)
    graph_builder.add_node(
        "wait_for_leave_approval",
        wait_for_leave_approval,
    )
    graph_builder.add_node("finalize_leave", finalize_leave)
    graph_builder.add_node("reject_leave", reject_leave)
    graph_builder.add_node("blocked_leave_record", blocked_leave_record)

    graph_builder.add_edge(START, "agent")

    graph_builder.add_conditional_edges(
        "agent",
        after_agent,
        [
            "approval",
            "format_response",
            "leave_request",
            "blocked_leave_record",
        ],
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

    graph_builder.add_conditional_edges(
        "leave_request",
        lambda state: (
            "wait_for_leave_approval"
            if state.get("pending_action")
            else "agent"
        ),
        ["wait_for_leave_approval", "agent"],
    )

    graph_builder.add_conditional_edges(
        "wait_for_leave_approval",
        after_leave_approval,
        ["finalize_leave", "reject_leave"],
    )

    graph_builder.add_edge("finalize_leave", "agent")
    graph_builder.add_edge("reject_leave", "agent")
    graph_builder.add_edge("blocked_leave_record", "agent")

    return graph_builder.compile(
        checkpointer=checkpointer or MemorySaver()
    )
