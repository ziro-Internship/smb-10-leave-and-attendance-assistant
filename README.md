
# SMB-10 – Leave & Attendance Assistant

> An AI-powered leave management assistant that helps small and medium-sized businesses simplify employee leave requests, leave balance checks, policy validation, and human approval.

Built as part of the **Ziro.digital 20-Day Agent Internship**.

## Who uses it

- **Employees:** Submit leave requests and check available leave balances.
- **Team Managers:** Review, approve, or reject assigned employee leave requests.
- **HR:** Handle policy exceptions and requests requiring HR approval.

Small and medium-sized businesses often manage leave through registers and messaging applications. This can lead to manual work, communication gaps, tracking errors, and confusion during salary calculations.

## What it does

- Check employee leave balances by leave type.
- Validate leave requests against configured company policies.
- Check leave dates, overlapping requests, holidays, notice periods, and policy limits.
- Route leave requests to the appropriate approver.
- Pause workflows until human approval is received.
- Approve or reject pending requests.
- Record approved leave and update employee leave balances.
- Notify users through a Telegram bot.

## How it works

The agent uses a workflow-based approach with human-in-the-loop approval.

1. An employee submits a leave request.
2. The agent checks the employee's leave balance.
3. Python-based validation checks leave rules, dates, and availability.
4. The request is sent to the designated approver.
5. The workflow pauses while awaiting a decision.
6. If approved, the leave is recorded and the balance is updated.
7. If rejected, the leave balance is not deducted and the employee is notified.

**Workflow:**

```text
START
  |
Employee Request
  |
Check Leave Balance
  |
Validate Leave Rules
  |
Manager / HR Approval
  |
  +---- Approved ----> Record Leave
  |                       |
  |                  Update Balance
  |                       |
  |                      END
  |
  +---- Rejected ----> Notify Employee
                          |
                         END
```

## Telegram Integration – Day 12

The project includes a Telegram bot integration using the Telegram Bot API and FastAPI webhook endpoint.

Telegram bot: [@LeaveFlowAssistantBot](https://t.me/LeaveFlowAssistantBot)

Implemented capabilities:

- Receive employee messages through a Telegram webhook.
- Map registered Telegram accounts to employee IDs.
- Pass the mapped employee identity into the agent workflow.
- Send leave approval notifications with inline Approve and Reject buttons.
- Process approval callbacks through the existing LangGraph approval workflow.
- Verify incoming webhook requests using a Telegram webhook secret.
- Ignore duplicate Telegram update IDs during the lifetime of the running server.
- Protect the local `/chat` and `/approve` API endpoints with an API access key.

### Live integration verification

A live Telegram end-to-end test was successfully completed on **25 December 2026** using a public HTTPS ngrok tunnel.

The test verified:

- Telegram message delivery to the FastAPI webhook.
- Employee identity mapping to `EMP006`.
- Leave request creation.
- Manager approval through an inline Telegram button.
- Successful leave recording and balance deduction.
- Final approval response delivered through Telegram.

The automated Telegram tests use mocked Telegram API calls. The live test is separate from the automated test suite.

### Important demo limitations

The current Telegram configuration is a **single-account demonstration**. The same Telegram account is used to demonstrate the employee and manager sides of the workflow.

The configured demo represents the employee as `EMP006` and the manager as `EMP003`. This does not provide independent manager authentication or production-grade role separation.

HR-routed requests assigned to `EMP005` remain pending because a separate HR Telegram approval account has not been configured.

Duplicate update tracking is currently in memory. It resets when the server restarts and is not a persistent production idempotency mechanism.

The ngrok URL used for the live test is temporary. A stable public HTTPS deployment is still required for production use.

## Technology Stack

- Python
- LangChain
- LangGraph
- FastAPI
- Pydantic
- Telegram Bot API
- HTTPX
- CSV-based synthetic data for development and testing
- Pytest

## Run it locally

### 1. Python environment (Windows)

The virtual environment is maintained in the parent internship folder.

From the repository root, use its Python executable directly:

```cmd
..\.venv\Scripts\python.exe
```

### 2. Install dependencies

```cmd
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Configure environment variables

Create your local environment file:

```cmd
copy .env.example .env
```

Configure the required values in `.env`.

| Variable | Purpose |
|---|---|
| `LLM_MODEL` | LLM provider and model |
| `GOOGLE_API_KEY` | Google model authentication, if used |
| `OPENAI_API_KEY` | OpenAI model authentication, if used |
| `GROQ_API_KEY` | Groq model authentication, if used |
| `API_ACCESS_KEY` | Protects local `/chat` and `/approve` endpoints |
| `TELEGRAM_BOT_TOKEN` | Telegram bot authentication |
| `TELEGRAM_WEBHOOK_SECRET` | Validates incoming Telegram webhook requests |
| `TELEGRAM_EMPLOYEE_MAP` | Maps Telegram user IDs to employee IDs |
| `MANAGER_CHAT_ID` | Telegram chat receiving demo approval notifications |

Keep all real credentials in `.env`. Never commit `.env`, API keys, bot tokens, webhook secrets, or real employee data.

### 4. Run the API

```cmd
..\.venv\Scripts\python.exe -m uvicorn app.api:app --reload
```

The local API runs at:

```text
http://127.0.0.1:8000
```

Health endpoint:

```text
http://127.0.0.1:8000/health
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

The `/chat` and `/approve` endpoints require the `X-API-Key` request header. The Telegram webhook uses the `X-Telegram-Bot-Api-Secret-Token` header supplied by Telegram.

A publicly accessible HTTPS endpoint is required for Telegram to deliver webhook updates.

## Tests and evaluations

Run the complete test suite:

```cmd
..\.venv\Scripts\python.exe -m pytest -q
```

Run the evaluation script:

```cmd
..\.venv\Scripts\python.exe evals/run_evals.py
```

The complete automated test suite passed **62 tests** at the Day 12 development checkpoint.

The automated Telegram tests use mocked Telegram API calls. A separate live Telegram end-to-end test was also successfully completed, as described above.

## Deployment

Docker Compose deployment is planned for a later internship stage.

```bash
docker compose up --build
```

- Live demo: To be added
- Demo video: To be added

## Repository Structure

| Path | Purpose | Internship Day |
|---|---|---|
| `PROBLEM.md` | Users, problem, and user stories | 2 |
| `DATA_SCHEMA.md` | Data tables and fields | 3 |
| `scripts/generate_data.py`, `data/`, `DATA_CARD.md` | Synthetic data | 4 |
| `DESIGN.md` | Graph design, state, tools, and approvals | 5 |
| `app/tools/` and `tests/` | Agent tools and tests | 6–7 |
| `app/prompts/`, `app/llm.py` | Prompts and model configuration | 8 |
| `app/graph.py`, `app/state.py` | LangGraph agent workflow and state | 9–11 |
| `app/api.py` | FastAPI endpoints and Telegram integration | 12 |
| `EVALS.md`, `evals/` | Test conversations and evaluations | 14–15 |
| `Dockerfile`, `docker-compose.yml` | Deployment | 16 |
| `ADOPTION.md`, `config/client.yaml` | Adoption kit | 17 |

## Development and Security Rules

- Never commit `.env`, API keys, bot tokens, or webhook secrets.
- Use synthetic employee and leave data for development and testing.
- Employees must only access their own leave information.
- Managers must only access authorized team requests.
- Every leave request requires the appropriate human approval.
- HR approval is required for policy exceptions.
- Risky or important actions must wait for the required human approval.
- Do not treat the single-account Telegram demo as production-grade manager authentication.

## Project Details

- **Project ID:** SMB-10
- **Category:** Small & Medium Businesses
- **Agent:** Leave & Attendance Assistant
- **Internship:** Ziro.digital 20-Day Agent Internship
