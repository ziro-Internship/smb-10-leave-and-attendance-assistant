from langchain_core.messages import HumanMessage

from app.graph import build_graph
from app.llm import OfflineLLM
from app.tools.business_tools import (
    check_holiday,
    search_holidays,
    search_leave_policy,
)


def test_search_sick_leave_policy():
    result = search_leave_policy.invoke({"query": "Sick"})

    assert result[0]["leave_type"] == "Sick"
    assert result[0]["annual_limit"] == 10
    assert result[0]["requires_approval"] is True
    assert result[0]["sandwich_rule"] is False
    assert result[0]["max_consecutive"] == 5
    assert result[0]["notice_days"] == 0
    assert result[0]["carry_forward_max"] == 0


def test_search_casual_leave_policy():
    result = search_leave_policy.invoke({"query": "Casual"})

    assert result[0]["annual_limit"] == 12
    assert result[0]["sandwich_rule"] is True
    assert result[0]["max_consecutive"] == 3
    assert result[0]["notice_days"] == 2


def test_missing_policy_information_is_not_invented():
    result = search_leave_policy.invoke({"query": "Maternity"})

    assert result[0]["message"] == "No matching leave policies found."

def test_search_republic_day_holidays():
    result = search_holidays.invoke({"query": "Republic Day"})

    assert len(result) == 2
    assert all(item["holiday_name"] == "Republic Day" for item in result)


def test_ugadi_is_not_in_available_holiday_data():
    result = search_holidays.invoke({"query": "Ugadi"})

    assert result[0]["message"] == "No matching company holidays found."


def test_check_exact_holiday_date():
    result = check_holiday.invoke({"holiday_date": "2026-01-26"})

    assert result["is_holiday"] is True
    assert result["holiday_name"] == "Republic Day"


def test_memory_retains_messages_in_same_thread():
    graph = build_graph(OfflineLLM())
    config = {"configurable": {"thread_id": "day10-memory-test"}}

    graph.invoke(
        {"messages": [HumanMessage(content="My name is Ravi.")]},
        config,
    )

    result = graph.invoke(
        {"messages": [HumanMessage(content="I need leave on Friday.")]},
        config,
    )

    human_messages = [
        message.content
        for message in result["messages"]
        if isinstance(message, HumanMessage)
    ]

    assert "My name is Ravi." in human_messages
    assert "I need leave on Friday." in human_messages