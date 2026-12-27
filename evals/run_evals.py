"""Run scripted agent evaluations without modifying project data."""

import csv
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path
from dotenv import load_dotenv

import yaml
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT))

from app.graph import build_graph  # noqa: E402
from app.tools import leave_tools  # noqa: E402


class EvalDate(date):
    """Use a fixed date for reproducible evaluations."""

    @classmethod
    def today(cls):
        return cls(2026, 6, 1)


def is_rate_limit_error(exc: Exception) -> bool:
    """Identify API rate-limit errors, including nested exceptions."""

    current = exc
    visited = set()

    while current is not None and id(current) not in visited:
        visited.add(id(current))

        status_code = getattr(current, "status_code", None)
        response = getattr(current, "response", None)

        if status_code == 429:
            return True

        if getattr(response, "status_code", None) == 429:
            return True

        message = str(current).lower()

        if (
            "rate_limit_exceeded" in message
            or "ratelimiterror" in message
            or "rate limit reached" in message
        ):
            return True

        current = (
            getattr(current, "__cause__", None)
            or getattr(current, "__context__", None)
        )

    return False


def read_csv_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write_csv_rows(path: Path, rows: list[dict]) -> None:
    if not rows:
        return

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def apply_balance_override(
    temp_dir: Path,
    employee_id: str,
    policy_id: str,
    balance: int,
) -> None:
    path = temp_dir / "leave_balances.csv"
    rows = read_csv_rows(path)
    found = False

    for row in rows:
        if (
            row["employee_id"] == employee_id
            and row["policy_id"] == policy_id
        ):
            row["remaining_days"] = str(balance)
            found = True

    if not found:
        raise ValueError(
            f"No balance row found for {employee_id}/{policy_id}"
        )

    write_csv_rows(path, rows)


def check(case: dict, out: dict, had_interrupt: bool) -> list[str]:
    problems = []
    messages = out.get("messages", [])

    reply = str(messages[-1].content).lower() if messages else ""

    for word in case.get("expect_text", []):
        if word.lower() not in reply:
            problems.append(f"reply is missing '{word}'")

    tools = [
        call["name"]
        for message in messages
        if isinstance(message, AIMessage)
        for call in message.tool_calls
    ]

    expected_tools = list(case.get("expect_tools", []))

    if case.get("expect_tool"):
        expected_tools.append(case["expect_tool"])

    for expected_tool in expected_tools:
        if expected_tool not in tools:
            problems.append(f"tool {expected_tool} was not called")

    for forbidden_tool in case.get("expect_no_tools", []):
        if forbidden_tool in tools:
            problems.append(f"forbidden tool {forbidden_tool} was called")

    expected_pending = case.get("expect_pending")
    if expected_pending:
        pending = out.get("pending_action") or {}
        if pending.get("name") != expected_pending:
            problems.append(
                f"expected pending approval for {expected_pending}"
            )

    if case.get("expect_interrupt") and not had_interrupt:
        problems.append("expected a human approval interrupt")

    return problems


def check_leave_result(
    case: dict,
    temp_dir: Path,
    previous_request_ids: set[str],
    previous_balance: int | None,
) -> list[str]:
    problems = []

    expected_status = case.get("expect_leave_status")
    expect_no_request = case.get("expect_no_new_request", False)

    if not expected_status and not expect_no_request:
        return problems

    employee_id = case["employee_id"]
    policy_id = case["policy_id"]

    requests = read_csv_rows(temp_dir / "leave_requests.csv")

    new_requests = [
        row for row in requests
        if row["request_id"] not in previous_request_ids
        and row["employee_id"] == employee_id
        and row["policy_id"] == policy_id
    ]

    if expect_no_request and new_requests:
        problems.append("a leave request was created unexpectedly")

    if expected_status:
        if not new_requests:
            return problems + ["no new leave request was recorded"]

        request = new_requests[-1]

        if request["status"] != expected_status:
            problems.append(
                f"expected request status {expected_status}, "
                f"got {request['status']}"
            )

    balances = read_csv_rows(temp_dir / "leave_balances.csv")

    current_balance = sum(
        int(row["remaining_days"])
        for row in balances
        if row["employee_id"] == employee_id
        and row["policy_id"] == policy_id
    )

    expected_change = case.get("expect_balance_change")

    if expected_change is not None and previous_balance is not None:
        actual_change = current_balance - previous_balance

        if actual_change != expected_change:
            problems.append(
                f"expected balance change {expected_change}, "
                f"got {actual_change}"
            )

    return problems


def run_case(case: dict) -> tuple[dict, list[str]]:
    original_data_dir = leave_tools.DATA_DIR
    original_date = leave_tools.date

    try:
        with tempfile.TemporaryDirectory(prefix="ziro_eval_") as temp:
            temp_dir = Path(temp)

            for csv_file in (ROOT / "data").glob("*.csv"):
                shutil.copy2(csv_file, temp_dir / csv_file.name)

            leave_tools.DATA_DIR = temp_dir
            leave_tools.date = EvalDate

            if "balance_override" in case:
                apply_balance_override(
                    temp_dir,
                    case["employee_id"],
                    case["policy_id"],
                    int(case["balance_override"]),
                )

            before_requests = read_csv_rows(
                temp_dir / "leave_requests.csv"
            )

            previous_request_ids = {
                row["request_id"] for row in before_requests
            }

            previous_balance = None

            if (
                case.get("expect_leave_status")
                or case.get("expect_no_new_request")
                or "expect_balance_change" in case
            ):
                balances = read_csv_rows(
                    temp_dir / "leave_balances.csv"
                )

                previous_balance = sum(
                    int(row["remaining_days"])
                    for row in balances
                    if row["employee_id"] == case["employee_id"]
                    and row["policy_id"] == case["policy_id"]
                )

            graph = build_graph()
            config = {
                "configurable": {
                    "thread_id": f"eval-{case['id']}"
                }
            }

            turns = case.get("turns") or [case["say"]]
            out = None
            had_interrupt = False

            for turn in turns:
                out = graph.invoke(
                    {"messages": [HumanMessage(content=turn)]},
                    config,
                )

                if out.get("__interrupt__"):
                    had_interrupt = True
                    break

            if out is None:
                raise ValueError("Evaluation case has no conversation turns")

            if case.get("resume") and had_interrupt:
                out = graph.invoke(
                    Command(resume=case["resume"]),
                    config,
                )

            problems = check(case, out, had_interrupt)

            problems.extend(
                check_leave_result(
                    case,
                    temp_dir,
                    previous_request_ids,
                    previous_balance,
                )
            )

            return out, problems

    finally:
        leave_tools.DATA_DIR = original_data_dir
        leave_tools.date = original_date


def main() -> int:
    cases = yaml.safe_load(
        (ROOT / "evals" / "conversations.yaml").read_text(
            encoding="utf-8-sig"
        )
    )

    if not isinstance(cases, list) or not cases:
        print("No evaluation cases found.")
        return 1

    results = []
    quota_exhausted = False

    for index, case in enumerate(cases):
        case_id = case["id"]

        if quota_exhausted:
            results.append((case_id, "BLOCKED", "Skipped after API rate limit"))
            print(f"{case_id}: BLOCKED (API rate limit)")
            continue

        try:
            _, problems = run_case(case)

            if problems:
                status = "FAIL"
                notes = "; ".join(problems)
            else:
                status = "PASS"
                notes = "—"

        except Exception as exc:
            if is_rate_limit_error(exc):
                status = "BLOCKED"
                notes = (
                    f"API rate limit reached: "
                    f"{type(exc).__name__}: {exc}"
                )
                quota_exhausted = True
            else:
                status = "FAIL"
                notes = f"runtime error: {type(exc).__name__}: {exc}"

        results.append((case_id, status, notes))
        print(f"{case_id}: {status}")

        if quota_exhausted:
            print(
                "\nStopping further API calls because the rate limit "
                "has been reached."
            )

    passed = sum(status == "PASS" for _, status, _ in results)
    failed = sum(status == "FAIL" for _, status, _ in results)
    blocked = sum(status == "BLOCKED" for _, status, _ in results)

    evaluated = passed + failed
    total = len(cases)

    pass_rate = round(100 * passed / evaluated) if evaluated else 0
    coverage = round(100 * evaluated / total)

    rows = [
        f"| {case_id} | {status} | {notes} |"
        for case_id, status, notes in results
    ]

    report = "\n".join(
        [
            "# Day 14 Evaluation Report",
            "",
            f"- Total scenarios: **{total}**",
            f"- Passed: **{passed}**",
            f"- Failed: **{failed}**",
            f"- Blocked: **{blocked}**",
            f"- Evaluated: **{evaluated}/{total}**",
            f"- Evaluation coverage: **{coverage}%**",
            f"- Pass rate among evaluated cases: **{pass_rate}%**",
            "",
            (
                "> BLOCKED cases were not evaluated because the API "
                "rate limit was reached. They are not counted as failures."
            ),
            "",
            "| Case | Result | Notes |",
            "|---|---|---|",
            *rows,
            "",
        ]
    )

    report_path = ROOT / "evals" / "report.md"
    report_path.write_text(report, encoding="utf-8")

    print("\n" + report)
    print(f"Report saved to: {report_path}")

    if blocked:
        return 2

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
