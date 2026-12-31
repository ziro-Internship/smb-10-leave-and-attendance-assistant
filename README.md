# SMB-10 – Leave & Attendance Assistant

An AI-powered leave and attendance assistant designed to help small and medium-sized businesses manage employee leave requests, policy validation, approvals, and leave balances.

Built as part of the **Ziro.digital 20-Day Agent Internship**.

## 1. Problem Statement

Many small and medium-sized businesses manage employee leave through registers, spreadsheets, and messaging applications. This creates several challenges:

- Manual tracking of leave balances.
- Difficulty checking leave policies consistently.
- Overlapping or conflicting leave requests.
- Delays in manager approvals.
- Errors and disputes during monthly salary calculations.

The SMB-10 Leave & Attendance Assistant addresses these problems through an AI-powered workflow that checks leave rules, routes requests to authorized approvers, and records leave only after the required human approval.

## 2. Key Features

- Employee leave balance checks.
- Leave policy validation.
- Holiday and working-day checks.
- Detection of overlapping leave requests.
- Configurable leave policies and approval routing.
- Human-in-the-loop manager and HR approval.
- Leave recording and balance updates.
- Employee, manager, and HR access controls.
- Telegram-based employee and manager interactions.
- Client-specific configuration for different businesses.
- Langfuse tracing for monitoring agent execution.

## 3. Users

| User | Capabilities |
|---|---|
| Employee | Submit leave requests and view personal leave information. |
| Team Manager | Review and approve or reject authorized team requests. |
| HR | Handle HR-routed requests and access authorized employee information. |

## 4. Architecture

The application uses FastAPI, LangGraph, Python-based tools, and Telegram integration.

### Architecture diagram

```mermaid
flowchart TD
    A[Employee Telegram Message] --> B[FastAPI Telegram Webhook]
    B --> C[Authenticate Telegram Identity]
    C --> D[Map User to Employee ID]
    D --> E[LangGraph Agent]

    E --> F[Understand Leave Request]
    F --> G[get_leave_balance]
    G --> H[check_leave_rules]

    H --> I{Python Policy Validation}
    I -->|Invalid| J[Return Validation Result]
    I -->|Valid| K[request_manager_approval]

    K --> L[LangGraph Human Approval Interrupt]
    L --> M[Send Telegram Approval Notification]

    M --> N{Manager Decision}
    N -->|Approve| O[Resume LangGraph Workflow]
    N -->|Reject| P[Notify Employee of Rejection]

    O --> Q[record_leave]
    Q --> R[Update CSV Leave Records and Balance]
    R --> S[Send Approval Confirmation]

    J --> T[End]
    P --> T
    S --> T
```

### Important workflow details

- The LLM interprets employee messages and helps coordinate the workflow.
- Leave policy validation and date calculations are performed by Python application tools, not delegated to the LLM prompt.
- The workflow uses LangGraph's human-in-the-loop interrupt mechanism to wait for an approval decision.
- The approval callback resumes the paused workflow.
- `record_leave` executes after approval and updates the CSV-based leave records and balances.
- Rejected requests are not recorded as approved leave.

### Core leave management tools

| Tool | Responsibility |
|---|---|
| `get_leave_balance` | Retrieves available employee leave balances. |
| `check_leave_rules` | Validates leave requests against configured policies and dates. |
| `request_manager_approval` | Routes valid requests to the appropriate approver and initiates human approval. |
| `record_leave` | Records approved leave and updates the employee's balance. |

Other tools support attendance summaries, holiday lookups, employee information, messaging, and leave history.

## 5. Telegram Integration

The project uses the Telegram Bot API with a FastAPI webhook.

Telegram bot: [@LeaveFlowAssistantBot](https://t.me/LeaveFlowAssistantBot)

Implemented capabilities:

- Receive employee messages through Telegram.
- Map Telegram user identities to employee IDs.
- Process employee leave requests.
- Send manager approval notifications with inline Approve and Reject buttons.
- Resume the LangGraph workflow after the manager's decision.
- Send the final result to the employee.

### End-to-end verification

A two-account Telegram workflow was tested:

1. An employee submitted a leave request.
2. The request was validated against the leave rules.
3. The designated manager received an approval notification.
4. The manager selected Approve.
5. The workflow resumed and recorded the approved leave.
6. The employee's leave balance was updated.
7. A confirmation was sent through Telegram.

The automated Telegram tests use mocked Telegram API calls. The live two-account workflow was also tested separately.

**Demo limitation:** The Telegram integration demonstrates the employee-to-manager approval flow. It should not be treated as a complete production identity-management or HR approval deployment. HR-routed requests require an appropriately configured HR Telegram account.

## 6. Client Configuration

Business-specific settings are maintained in:

`config/client.yaml`

The configuration supports:

- Business name, location, timezone, and currency.
- Supported employee languages.
- Leave balance year.
- Annual leave limits and carry-forward settings.
- Sandwich leave rules.
- Maximum consecutive leave days.
- Advance notice requirements.
- Working weekdays and weekend rules.
- State-specific holiday calendars.
- Default and fallback approvers.

Supported weekend rules include:

- `all_saturdays_sundays_off`
- `second_fourth_saturdays_off`
- `all_saturdays_working`

### Second-client adoption test

A second sample client, **Maharashtra Demo Services**, was created to verify the configuration-based adoption approach.

Its separate datasets are maintained under:

`data/client2/`

The configuration swap verified the second client's business profile, data directory, holiday file, leave policies, and Saturday calendar settings without changing Python application code.

The original Telangana configuration was restored after testing.

Refer to [ADOPTION.md](ADOPTION.md) for the onboarding guide and documented swap-test results.

## 7. Technology Stack

- Python 3.12
- LangChain
- LangGraph
- FastAPI
- Pydantic
- Telegram Bot API
- HTTPX
- Pandas and CSV-based synthetic datasets
- Pytest
- Langfuse
- Docker and Docker Compose

## 8. Quickstart Guide

### Prerequisites

- Python 3.12
- Git
- Docker Desktop (for Docker deployment)
- Telegram bot credentials for Telegram integration
- An API key for the configured LLM provider

### Clone the repository

```bash
git clone https://github.com/ziro-Internship/smb-10-leave-and-attendance-assistant.git
cd smb-10-leave-and-attendance-assistant
```

### Install dependencies

For Windows, if using the internship parent-folder virtual environment:

```cmd
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Configure environment variables

Create a local environment file from the example:

```cmd
copy .env.example .env
```

Configure the required credentials and model settings in `.env`.

| Variable | Purpose |
|---|---|
| `LLM_MODEL` | Configured LLM provider and model |
| `GROQ_API_KEY` | Groq authentication, if using Groq |
| `GOOGLE_API_KEY` | Google authentication, if using Google models |
| `OPENAI_API_KEY` | OpenAI authentication, if using OpenAI models |
| `API_ACCESS_KEY` | Protects API chat and approval endpoints |
| `TELEGRAM_BOT_TOKEN` | Telegram bot authentication |
| `TELEGRAM_WEBHOOK_SECRET` | Telegram webhook verification |
| `TELEGRAM_EMPLOYEE_MAP` | Maps Telegram user IDs to employee IDs |
| `MANAGER_CHAT_ID` | Configured manager notification destination |

Only configure the credentials required by your selected integrations.

**Security:** Never commit `.env`, API keys, Telegram tokens, webhook secrets, or private employee information. Use `.env.example` as the safe template.

### Run locally

```cmd
..\.venv\Scripts\python.exe -m uvicorn app.api:app --reload
```

The API is available at:

- API: `http://127.0.0.1:8000`
- Health: `http://127.0.0.1:8000/health`
- Swagger documentation: `http://127.0.0.1:8000/docs`

The local `/chat` and `/approve` endpoints require the configured API access key.

Telegram webhook delivery requires a publicly accessible HTTPS endpoint.

### Synthetic data

Synthetic datasets are included in the `data/` directory.

The project uses CSV files for:

- `employees.csv`
- `leave_policies.csv`
- `leave_balances.csv`
- `leave_requests.csv`
- `attendance_records.csv`
- `holidays.csv`

Client-specific datasets can be maintained in separate directories, as demonstrated by `data/client2/`.

### Docker deployment

Build and start the application:

```bash
docker compose up --build
```

Docker Compose provides the application deployment configuration and a named volume for local checkpoint persistence.

Stop the application:

```bash
docker compose down
```

## 9. Tests and Evaluations

Run the automated test suite:

```cmd
..\.venv\Scripts\python.exe -m pytest -q
```

The original Telangana configuration was restored and the test suite completed with:

**94 tests passed.**

The second-client configuration swap was also tested. Some existing tests depend on the original Telegram employee fixtures and holiday data, so the full original test suite was not reported as passing under the Maharashtra configuration.

Evaluation documentation is available in:

- `EVALS.md`
- `evals/`

## 10. Deployment

The application has been deployed using Docker to Render.

- **Live application:** https://smb-10-leave-and-attendance-assistant.onrender.com
- **API documentation:** https://smb-10-leave-and-attendance-assistant.onrender.com/docs
- **Health endpoint:** https://smb-10-leave-and-attendance-assistant.onrender.com/health

The Render free service may sleep after inactivity and its local filesystem is ephemeral. Do not assume CSV mutations or local checkpoint data will persist across restarts or redeployments.

## 11. Repository Structure

| Path | Purpose |
|---|---|
| `app/` | FastAPI application, LangGraph workflow, state, and tools |
| `app/tools/` | Leave, attendance, holiday, and business tools |
| `app/prompts/` | Agent prompts |
| `config/client.yaml` | Active client configuration |
| `data/` | Original synthetic client datasets |
| `data/client2/` | Second-client sample datasets |
| `tests/` | Automated tests |
| `evals/` | Agent evaluation scenarios and reports |
| `Dockerfile` | Container build configuration |
| `docker-compose.yml` | Local Docker deployment |
| `ADOPTION.md` | Client onboarding and swap-test documentation |
| `EVALS.md` | Evaluation documentation |

## 12. Security and Responsible Use

- Keep client datasets separate.
- Never commit credentials or secrets.
- Use synthetic employee data for development and demonstrations.
- Enforce employee and manager access restrictions.
- Use trusted authenticated identities for employee operations.
- Require human approval before recording approved leave.
- Do not treat a demonstration messaging setup as production-grade identity management.

## 13. Project Information

- **Project ID:** SMB-10
- **Project:** Leave & Attendance Assistant
- **Category:** Small & Medium Businesses
- **Internship:** Ziro.digital 20-Day Agent Internship
- **Messaging integration:** Telegram
- **Workflow framework:** LangGraph