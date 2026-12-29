import csv

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

import app.tools.leave_tools as leave_tools
from app.graph import build_graph
from app.llm import OfflineLLM


def run(graph, thread, text, authenticated_employee_id=None):
    state = {"messages": [HumanMessage(content=text)]}

    if authenticated_employee_id:
        state["authenticated_employee_id"] = authenticated_employee_id

    return graph.invoke(
        state,
        {"configurable": {"thread_id": thread}},
    )

def test_lookup_runs_end_to_end():
    out = run(build_graph(OfflineLLM()), "t1", "find Hyderabad")

    assert "Here is what I found" in out["messages"][-1].content
    assert not out.get("pending_action")


def test_risky_tool_waits_for_approval():
    graph = build_graph(OfflineLLM())
    config = {"configurable": {"thread_id": "t2"}}

    out = graph.invoke(
        {"messages": [HumanMessage(content="send Ravi: your order is ready")]},
        config,
    )

    assert out["pending_action"]["name"] == "send_message"

    out = graph.invoke(Command(resume="approve"), config)

    assert not out.get("pending_action")
    assert any(
        isinstance(message, ToolMessage)
        and "(demo) message to Ravi" in str(message.content)
        for message in out["messages"]
    )


def test_plain_question_gets_an_answer():
    out = run(build_graph(OfflineLLM()), "t3", "hello")

    assert out["messages"][-1].content


def test_structured_response_parses_valid_json():
    class JsonLLM(OfflineLLM):
        def invoke(self, messages):
            return AIMessage(
                content=(
                    '{"status":"success",'
                    '"message":"Leave balance retrieved",'
                    '"data":{"remaining_days":9}}'
                )
            )

    out = run(build_graph(JsonLLM()), "t4", "check my leave balance")

    assert out["structured_response"]["status"] == "success"
    assert out["structured_response"]["message"] == "Leave balance retrieved"
    assert out["structured_response"]["data"]["remaining_days"] == 9


def test_multiple_risky_tool_calls_require_batch_approval():
    class MultiToolLLM:
        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            if any(isinstance(message, ToolMessage) for message in messages):
                return AIMessage(
                    content="The approved actions were completed."
                )

            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "send_message",
                        "args": {"to": "Ravi", "text": "First message"},
                        "id": "call_first",
                    },
                    {
                        "name": "send_message",
                        "args": {"to": "Asha", "text": "Second message"},
                        "id": "call_second",
                    },
                ],
            )

    graph = build_graph(MultiToolLLM())
    config = {"configurable": {"thread_id": "batch1"}}

    out = graph.invoke(
        {"messages": [HumanMessage(content="Send two messages")]},
        config,
    )

    pending = out["pending_action"]

    assert pending["name"] == "multiple_tool_calls"
    assert len(pending["args"]["actions"]) == 2

    # Nothing executes before approval.
    assert not any(
        isinstance(message, ToolMessage)
        for message in out["messages"]
    )

    out = graph.invoke(Command(resume="approve"), config)

    executed = [
        message
        for message in out["messages"]
        if isinstance(message, ToolMessage)
    ]

    assert len(executed) == 2


def test_leave_balance_runs_through_graph(tmp_path, monkeypatch):
    # Use isolated sample data instead of the live employee CSV.
    (tmp_path / "employees.csv").write_text(
        "employee_id,role,manager_id,is_active\n"
        "EMP006,Employee,EMP003,true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    with (tmp_path / "leave_balances.csv").open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "employee_id",
                "policy_id",
                "year",
                "total_days",
                "used_days",
                "remaining_days",
            ],
        )
        writer.writeheader()
        writer.writerows([
            {
                "employee_id": "EMP006",
                "policy_id": "POL001",
                "year": "2026",
                "total_days": "12",
                "used_days": "3",
                "remaining_days": "9",
            },
            {
                "employee_id": "EMP006",
                "policy_id": "POL002",
                "year": "2026",
                "total_days": "10",
                "used_days": "0",
                "remaining_days": "10",
            },
            {
                "employee_id": "EMP006",
                "policy_id": "POL003",
                "year": "2026",
                "total_days": "15",
                "used_days": "0",
                "remaining_days": "15",
            },
        ])

    with (tmp_path / "leave_policies.csv").open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["policy_id", "leave_type"],
        )
        writer.writeheader()
        writer.writerows([
            {"policy_id": "POL001", "leave_type": "Casual"},
            {"policy_id": "POL002", "leave_type": "Sick"},
            {"policy_id": "POL003", "leave_type": "Earned"},
        ])

    graph = build_graph(OfflineLLM())

    out = run(
        graph,
        "leave_balance1",
        "What is my leave balance for EMP006?",
        authenticated_employee_id="EMP006",
    )

    final_message = out["messages"][-1].content

    assert "Casual" in final_message
    assert "9" in final_message
    assert not out.get("pending_action")
