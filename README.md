# Shaadi Seating Solver

**Team:** IV Bits  
**Event:** WeMakeDevs Winter Hacks (in collaboration with AWS Builder Center)

Constraint-aware, optimized, explainable, and disruption-minimizing seating allocation platform for large Indian winter weddings (~400 guests), powered by **Google OR-Tools CP-SAT**, **React + TypeScript**, and **AWS Serverless** (Amplify, Cognito, API Gateway, Lambda, Step Functions, DynamoDB, CloudWatch).

---

## Repository Structure

```text
├── frontend/          # React + TypeScript + Vite + Tailwind CSS UI
├── backend/           # AWS Lambda API handlers, Pydantic models, DynamoDB repositories
├── solver/            # Pure Python OR-Tools CP-SAT engine (decoupled from AWS)
├── infrastructure/    # AWS SAM template & Step Functions workflows
├── tests/             # Unit, integration, edge-case matrix, and benchmark suites
├── datasets/          # Synthetic winter wedding datasets (feasible & infeasible)
├── scripts/           # Helper and benchmark scripts
├── docs/              # DynamoDB access patterns & API contracts
├── ARCHITECTURE.md    # End-to-end system architecture
└── PROGRESS.md        # Live phase-by-phase progress & test log
```

---

## Documentation

- [Architecture Overview](ARCHITECTURE.md)
- [DynamoDB Schema & Access Patterns](docs/dynamodb-design.md)
- [API Contracts](docs/api-contracts.md)
- [Implementation Progress](PROGRESS.md)

---

## Local Development Setup

### 1. Python Environment (Solver & Backend)

Requires Python `3.12`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
```

### 2. Frontend (React + Vite)

Requires Node.js `>=20`:

```powershell
cd frontend
npm install
npm run dev
```

### 3. AWS Configuration

Copy `.env.example` to `.env` (never commit `.env`), and ensure your AWS CLI profile (`shaadi-project`, region `ap-southeast-2`) is authenticated:

```powershell
aws sts get-caller-identity --profile shaadi-project
```
