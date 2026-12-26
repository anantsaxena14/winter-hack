# Shaadi Seating Solver

**Team:** IV Bits  
**Event:** WeMakeDevs Winter Hacks (in collaboration with AWS Builder Center)

Shaadi Seating Solver is a constraint-aware, optimized, explainable, and disruption-minimizing seating allocation platform designed for large Indian weddings (approximately 400 guests).

The project uses **Google OR-Tools CP-SAT**, **React + TypeScript**, and **AWS Serverless** services to simplify and optimize wedding seating arrangements.

---

## Live Demo

**Live Application:** https://main.d1qb2aqi9nou91.amplifyapp.com/

### Demo Login Credentials

Select the **Email & Password** sign-in option.

| Field | Demo Credentials |
|---|---|
| Email | `judge.demo@shaadiseating.example` |
| Password | `khz7%%u9M@HQkgg^` |

*These credentials are intended for accessing the project demonstration.*

---

## Project Demo

[Watch the Project Demo on YouTube](https://youtu.be/W1ASD8umBi0)

## Repository Structure

```text
├── frontend/          # React + TypeScript + Vite + Tailwind CSS UI
├── backend/           # AWS Lambda API handlers, Pydantic models, DynamoDB repositories
├── solver/            # Pure Python OR-Tools CP-SAT engine
├── infrastructure/    # AWS SAM template & Step Functions workflows
├── tests/             # Unit, integration, edge-case matrix, and benchmark suites
├── datasets/          # Synthetic winter wedding datasets
├── scripts/           # Helper and benchmark scripts
├── docs/              # DynamoDB access patterns & API contracts
├── ARCHITECTURE.md    # End-to-end system architecture
└── PROGRESS.md        # Phase-by-phase progress & test log
```

---

## Technologies Used

### Frontend
- React
- TypeScript
- Vite
- Tailwind CSS

### Backend & Optimization
- Python
- Google OR-Tools CP-SAT
- AWS Lambda
- Amazon DynamoDB
- AWS Step Functions
- Amazon API Gateway
- Amazon Cognito

### AWS Services
- AWS Amplify
- AWS Lambda
- Amazon DynamoDB
- AWS Step Functions
- Amazon S3
- Amazon SES
- Amazon CloudWatch
- Amazon API Gateway
- Amazon Cognito

---

## Documentation

- [Team Requirements & Step-by-Step Run Guide](docs/TEAM_SETUP_GUIDE.md)
- [Architecture Overview](ARCHITECTURE.md)
- [DynamoDB Schema & Access Patterns](docs/dynamodb-design.md)
- [API Contracts](docs/api-contracts.md)
- [Implementation Progress](PROGRESS.md)

---

## Local Development Setup

### 1. Python Environment (Solver & Backend)

Requires Python `3.12`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
```

### 2. Frontend (React + Vite)

Requires Node.js `>=20`.

```powershell
cd frontend
npm install
npm run dev
```

### 3. AWS Configuration

Use the shared **New Project** AWS environment in Sydney (`ap-southeast-2`). The repository uses `shaadi-project` as the local AWS CLI profile name.

From the repository root, create a local `.env` if you do not already have one:

```powershell
Copy-Item .env.example .env
```

Keep `.env` out of Git. Open **New Project** in the browser and launch its AWS Console. Use an authorized IAM identity for deployment.

```powershell
aws login --remote --profile shaadi-project --region ap-southeast-2
aws sts get-caller-identity --profile shaadi-project --region ap-southeast-2
```

Open the fresh sign-in link in the browser profile that has the shared project console session. Paste the verification code into the PowerShell prompt that started the login.

Before deploying, confirm that the `Account` in the CLI output matches the account shown in the **New Project** console. Confirm that the `Arn` identifies the IAM user or role authorized to deploy.

---

## Certificate

[View Certificate of Participation](https://www.wemakedevs.org/certificates/YVX42RNEBP)
<br>
[View Vyakhya's Certificate of Participation](https://www.wemakedevs.org/certificates/73E8HD5EQ2)

---

## Team IV Bits

- Anant Saxena
- Vyakhya Sharma
- Lavansh Gupta
- Komal Gangwar

---

## Acknowledgements

Thanks to **WeMakeDevs** for organizing Winter Hacks and providing us with the opportunity to explore new technologies, experiment with cloud services, and build a project as a team.
