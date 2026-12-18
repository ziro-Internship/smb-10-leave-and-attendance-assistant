
# SMB-10 – Leave & Attendance Assistant
## Agent Design – Day 5

## 1. Overview

The SMB-10 Leave & Attendance Assistant is designed to help employees check leave balances, understand leave policies, and submit leave requests.

Managers review and approve or reject requests. HR handles policy exceptions.

The planned user interface is WhatsApp. The agent workflow is designed using LangGraph, with Python tools handling structured data operations and human approval for important decisions.

## 2. LangGraph Architecture

```mermaid
flowchart TD
    A([START]) --> B[Receive Employee Message]
    B --> C[Identify User and Request]
    C --> D{Route by Request Type}

    D -->|Check Balance| E[Get Leave Balance]
    D -->|Check Rules| F[Get Leave Policy]
    D -->|Check Attendance| G[Get Attendance Records]
    D -->|Apply Leave| H[Validate Leave Request]

    E --> I[Prepare Response]
    F --> I
    G --> I

    H --> J{Validation Passed?}
    J -->|No| K[Explain Validation Errors]
    K --> I

    J -->|Yes| L[Create Pending Leave Request]
    L --> M[Human Approval: Manager]

    M --> N{Manager Decision}
    N -->|Approved| O[Record Approved Leave]
    N -->|Rejected| P[Record Rejection]

    O --> Q[Update Leave Balance]
    Q --> R[Notify Employee]

    P --> R

    D -->|Policy Exception| S[Human Review: HR]
    S --> T{HR Decision}
    T -->|Approved| L
    T -->|Rejected| I

    I --> U([END])
    R --> U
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
| hr_review_required | Indicates whether HR review is needed |
| agent_response | Final response to the user |

## 4. Tools

| Tool | Purpose | Human Approval |
|---|---|---|
| get_employee_details | Retrieve employee information | No |
| get_leave_balance | Check available leave balance | No |
| get_leave_rules | Retrieve applicable leave policies | No |
| get_holidays | Check company holidays | No |
| validate_leave_request | Validate dates, balances, holidays, and overlaps | No |
| create_leave_request | Create a pending leave request | No |
| request_manager_approval | Send a request for manager review | Yes |
| record_approval_decision | Record the manager's decision | Manager |
| update_leave_balance | Update balance after approval | Only after approval |
| get_attendance_records | Retrieve attendance information | No |

## 5. Conditional Routing

The graph uses conditional routing to select the next node based on the request and validation result.

- Balance inquiry → Retrieve the employee's available leave balance.
- Policy inquiry → Retrieve applicable leave rules.
- Attendance inquiry → Retrieve attendance records.
- Leave application → Validate the requested dates and available balance.
- Invalid request → Return validation errors to the employee.
- Valid request → Create a pending request and wait for manager approval.
- Manager approval → Record the approved leave and update the balance.
- Manager rejection → Record the rejection without deducting leave balance.
- Policy exception → Route the case to HR for review.

## 6. Human Approval Points

### Manager Approval

Every valid leave request must wait for a manager's decision before it becomes approved.

The manager can:
- Approve the leave request.
- Reject the leave request.

The agent must not approve leave automatically.

### HR Review

HR reviews policy exceptions, such as requests that require special consideration outside normal leave rules.

The agent must wait for an authorized HR decision before proceeding with an exception.

## 7. Role-Based Access

| Role | Access |
|---|---|
| Employee | View own leave balance, policies, attendance, and requests |
| Manager | Review and decide on authorized team leave requests |
| HR | Manage leave policies and review policy exceptions |

Users must not access records outside their authorized permissions.

## 8. What the Agent Must Never Do

- Never invent employee records, leave balances, or company policies.
- Never approve or reject a leave request without an authorized human decision.
- Never deduct leave balance for pending or rejected requests.
- Never allow an employee to view another employee's private records.
- Never allow a manager to review requests outside their authorized team.
- Never bypass leave validation rules.
- Never expose API keys, credentials, or confidential information.
- Never treat synthetic sample data as real employee data.

## 9. Data Sources

The initial development and testing use six synthetic CSV datasets:

- employees.csv
- leave_policies.csv
- holidays.csv
- leave_balances.csv
- leave_requests.csv
- attendance_records.csv

These datasets support employee lookup, leave balance checks, policy validation, request management, and attendance queries.

All sample records are fictional.

## 10. Design Summary

LangGraph manages the conversation workflow, state, and conditional routing. Python tools perform structured data operations and validation. Human approval ensures that managers and HR remain responsible for important leave decisions.

The design aims to provide a reliable and transparent leave management workflow for small and medium-sized businesses.
