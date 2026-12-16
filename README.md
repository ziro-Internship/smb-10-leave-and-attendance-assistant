# SMB-10 · Leave & Attendance Assistant

> An AI-powered leave management assistant that helps small and medium-sized businesses simplify employee leave requests, balance checks, and manager approvals.

Built as part of the **Ziro.digital 20-Day Agent Internship**.

## Who uses it

- **Employees:** Apply for leave and check their available leave balances.
- **Team Managers:** Review, approve, or reject employee leave requests.
- **HR:** Manage leave policies and handle policy exceptions.

Small and medium-sized businesses often manage leave through registers and WhatsApp messages. This can lead to manual work, communication gaps, tracking errors, and confusion during salary calculations.

## What it does

- Check employee leave balances by leave type.
- Validate leave requests against company policies.
- Check leave dates, overlapping requests, holidays, and policy limits.
- Send leave requests to managers for approval.
- Allow managers to approve or reject requests.
- Record approved leave and update employee leave balances.

These are the planned capabilities of the agent and will be implemented during the internship.

## How it works

The agent will use a workflow-based approach with human-in-the-loop approval.

1. An employee submits a leave request.
2. The agent checks the employee's leave balance.
3. Python-based validation checks the leave rules and dates.
4. The request is sent to the authorized manager for approval.
5. The agent waits for the manager's decision.
6. If approved, the leave is recorded and the balance is updated.
7. If rejected, the request is not recorded as approved, and the employee is notified.

**Planned workflow:**

```text
START -> Employee Request -> Check Balance -> Validate Rules
      -> Manager Approval
           -> Approved -> Record Leave -> Update Balance -> END
           -> Rejected -> Notify Employee -> END
```

## Planned User Interface

A WhatsApp-based interface is planned for employees and managers using the WhatsApp Cloud API. Integration will be developed during the project.

## Technology Stack

- Python
- LangGraph
- LangChain
- FastAPI
- PostgreSQL
- WhatsApp Cloud API (planned integration)

## Run it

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

```cmd
copy .env.example .env
```

Add the required configuration when needed. Never commit `.env` or API keys.

### 4. Run the starter tests

```cmd
..\.venv\Scripts\python.exe -m pytest -q
```

Additional run instructions will be updated as the agent is developed.

## Tests and evals

Run the starter tests:

```cmd
..\.venv\Scripts\python.exe -m pytest -q
```

Run the evaluation script:

```cmd
..\.venv\Scripts\python.exe evals/run_evals.py
```

Evaluation workflows will be expanded during the relevant internship stages.

## Deploy

Deployment using Docker Compose is planned for a later stage.

```bash
docker compose up --build
```

Live demo: To be added

Demo video: To be added

## Repo map

| Path | What | Day |
|---|---|---|
| `PROBLEM.md` | Users, pain, user stories | 2 |
| `DATA_SCHEMA.md` | Tables, fields, sample rows | 3 |
| `scripts/generate_data.py`, `data/`, `DATA_CARD.md` | Synthetic data | 4 |
| `DESIGN.md` | Graph diagram, state, tools, approvals | 5 |
| `app/tools/` + `tests/` | Tools with tests | 6–7 |
| `app/prompts/`, `app/llm.py` | Prompts and model | 8 |
| `app/graph.py`, `app/state.py` | The agent graph | 9–11 |
| `app/api.py` | Channel / API | 12 |
| `EVALS.md`, `evals/` | Test conversations and pass rate | 14–15 |
| `Dockerfile`, `docker-compose.yml` | Deployment | 16 |
| `ADOPTION.md`, `config/client.yaml` | Adoption kit | 17 |

## Rules

- Never commit `.env`, API keys, or real people's data.
- Use synthetic employee and leave data for development and testing.
- Employees must only access their own leave information.
- Managers must only access authorized team requests.
- Every leave request requires manager approval.
- HR approval is required for policy exceptions.
- Risky or important actions must wait for the required human approval.

## Project Details

- **Project ID:** SMB-10
- **Category:** Small & Medium Businesses
- **Agent:** Leave & Attendance Assistant
- **Internship:** Ziro.digital 20-Day Agent Internship
