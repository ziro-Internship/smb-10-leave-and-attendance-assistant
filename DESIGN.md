# SMB-10 – Leave & Attendance Assistant
## Agent Design – Day 5

## 1. Overview

The SMB-10 Leave & Attendance Assistant is designed to help employees check leave balances, understand leave policies, check attendance records, and submit leave requests.

Managers review and approve or reject leave requests. HR handles policy exceptions.

The planned user interface is WhatsApp. The agent workflow is designed using LangGraph, with Python tools handling structured data operations and human approval for important decisions.

The LLM interprets natural-language messages, including English, Telugu, and Hindi, identifies the user's intent, and prepares responses. It does not perform business calculations or make approval decisions.

## 2. LangGraph Architecture

```mermaid
flowchart TD
    A([START]) --> B[Receive Employee Message]
    B --> C[Identify User and Request]
    C --> D{Route by Request Type}

    D -->|Check Balance| E[Get Leave Balance]
    D -->|Check Rules| F[Get Leave Policy]
    D -->|Check Attendance| G[Get Attendance Records]
    D -->|Apply Leave| H[Python: check_leave_rules]

    E --> I[Prepare Response]
    F --> I
    G --> I

    H --> J{Validation Passed?}
    J -->|No| K[Explain Validation Errors]
    K --> I

    J -->|Yes| L[Create Pending Leave Request]
    L --> M[LangGraph interrupt: Pause for Manager Approval]

    M --> N[Manager Reviews Request via Planned WhatsApp Interface]
    N --> O[Webhook Callback: Receive Manager Decision]
    O --> P[Resume LangGraph Workflow]

    P --> Q{Manager Decision}
    Q -->|Approved| R[Record Approved Leave]
    Q -->|Rejected| S[Record Rejection]

    R --> T[Update Leave Balance using Python]
    T --> U[Notify Employee]
    S --> U

    D -->|Policy Exception| V[Pause for HR Review]
    V --> W{HR Decision}
    W -->|Approved| L
    W -->|Rejected| I

    I --> X([END])
    U --> X
```

## 3. LangGraph State

The graph state stores information shared between nodes during a conversation.

| State Key | Description |
|---|---|
| messages | Conversation history |
| employee_id | ID of the requesting employee |
| user_role | Employee, Manager, or HR |
| request_type | Balance check, policy check, attendance check, or leave application |
| leave_type | Type of leave requested |
| start_date | Requested leave start date |
| end_date | Requested leave end date |
| leave_balance | Available leave balance |
| validation_errors | Errors found during validation |
| request_id | Unique leave request identifier |
| approval_status | Pending, Approved, or Rejected |
| manager_id | Manager responsible for the request |
| manager_decision | Decision received from the authorized manager |
| hr_review_required | Indicates whether HR review is needed |
| agent_response | Final response to the user |

## 4. Tools

| Tool | Purpose | Human Approval |
|---|---|---|
| get_employee_details | Retrieve employee information | No |
| get_leave_balance | Retrieve available leave balance | No |
| get_leave_rules | Retrieve applicable leave policies | No |
| get_holidays | Retrieve company holidays | No |
| check_leave_rules | Python tool to validate dates, balances, holidays, and overlapping requests | No |
| create_leave_request | Create a pending leave request | No |
| request_manager_approval | Pause the workflow and request manager review | Yes |
| record_approval_decision | Record the authorized manager's decision | Manager |
| update_leave_balance | Update balance after approval using Python | Only after approval |
| get_attendance_records | Retrieve attendance information | No |

## 5. Conditional Routing

The graph uses conditional routing to select the next node based on the user's request and validation results.

- Balance inquiry → Retrieve the employee's available leave balance.
- Policy inquiry → Retrieve applicable leave rules.
- Attendance inquiry → Retrieve attendance records.
- Leave application → Use the Python check_leave_rules tool.
- Invalid request → Return validation errors to the employee.
- Valid request → Create a pending request and pause for manager approval.
- Manager approval → Record the approved leave and update the balance.
- Manager rejection → Record the rejection without deducting leave balance.
- Policy exception → Route the case to HR for review.

## 6. Human Approval and Interrupt Flow

### Manager Approval

Every valid leave request must wait for an authorized manager's decision before it becomes approved.

The planned Human-in-the-Loop workflow uses LangGraph's interrupt mechanism:

1. The agent validates the leave request and creates a pending request.
2. LangGraph uses `interrupt` to pause execution and wait for human input.
3. The manager receives the approval request through the planned WhatsApp interface.
4. The manager approves or rejects the request.
5. A webhook callback receives the manager's decision.
6. The LangGraph workflow resumes with the decision.
7. The system records the decision and updates the leave balance only if approved.

The agent must never approve leave automatically.

### HR Review

HR reviews policy exceptions, such as requests that require special consideration outside normal leave rules.

The workflow must wait for an authorized HR decision before proceeding with an exception.

## 7. Python Logic and LLM Responsibilities

### Python Tools

Pure Python functions handle all deterministic business logic, including:

- Validating leave start and end dates.
- Checking available leave balances.
- Checking company holidays.
- Detecting overlapping leave requests.
- Calculating leave days according to applicable policies.
- Updating leave balances after manager approval.

The `check_leave_rules` tool performs leave validation. The LLM must not calculate leave balances or independently decide whether a request satisfies company policy.

### LLM Responsibilities

The LLM is responsible for:

- Understanding natural-language messages.
- Identifying user intent.
- Extracting requested leave details from messages.
- Supporting multilingual inputs such as English, Telugu, and Hindi.
- Formulating clear responses using results returned by Python tools.

The LLM must not approve or reject leave requests or invent business data.

## 8. Role-Based Access

| Role | Access |
|---|---|
| Employee | View own leave balance, policies, attendance, and requests |
| Manager | Review and decide on authorized team leave requests |
| HR | Manage leave policies and review policy exceptions |

Users must not access records outside their authorized permissions.

## 9. What the Agent Must Never Do

- Never invent employee records, leave balances, or company policies.
- Never approve or reject a leave request without an authorized human decision.
- Never deduct leave balance for pending or rejected requests.
- Never allow an employee to view another employee's private records.
- Never allow a manager to review requests outside their authorized team.
- Never bypass leave validation rules.
- Never allow the LLM to independently calculate leave balances or leave days.
- Never expose API keys, credentials, or confidential information.
- Never treat synthetic sample data as real employee data.

## 10. Data Sources

The initial development and testing use six synthetic CSV datasets:

- employees.csv
- leave_policies.csv
- holidays.csv
- leave_balances.csv
- leave_requests.csv
- attendance_records.csv

These datasets support employee lookup, leave balance checks, policy validation, request management, and attendance queries.

All sample records are fictional.

## 11. Design Summary

LangGraph manages the conversation workflow, shared state, conditional routing, and human approval using interrupts.

Python tools handle structured data operations, date validation, leave calculations, and balance updates. The LLM interprets natural-language messages and prepares responses without making business decisions.

Manager and HR approval ensure that authorized humans remain responsible for important leave decisions.

The planned WhatsApp-based assistant aims to provide a reliable and transparent leave management workflow for small and medium-sized businesses.
