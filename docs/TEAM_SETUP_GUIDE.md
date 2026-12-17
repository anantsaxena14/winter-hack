# Team Requirements & Step-by-Step Run Guide

**Project:** Shaadi Seating Solver  
**Team:** IV Bits  
**Repository:** https://github.com/anantsaxena14/winter-hack

---

## 1. Requirements List

### A. System Tools

| Tool | Required Version | Purpose | Required for Local Run? |
| --- | --- | --- | --- |
| **Git** | Latest | Clone repository & manage branches | Yes |
| **Python (64-bit)** | `3.12` | Runs `solver/`, `backend/`, `pytest`, and `scripts/local_api.py` | Yes |
| **Node.js & npm** | Node `>= 20` (tested `v24.16.0`), npm `>= 10` | Builds and serves `frontend/` (React + Vite) | Yes |
| **AWS CLI v2** | `>= 2.44` | AWS authentication (`aws login`) and deployment | Only for AWS deployment |
| **AWS SAM CLI** | `>= 1.175` | Template validation (`sam validate --lint`) and serverless deployment | Only for AWS deployment |
| **Docker** | Optional | Containerized SAM builds (`sam build --use-container`) | Optional |

### B. Python Dependencies

Defined in [solver/requirements.txt](solver/requirements.txt), [backend/requirements.txt](backend/requirements.txt), and [requirements-dev.txt](requirements-dev.txt):

- `ortools>=9.11,<9.13` — Google OR-Tools CP-SAT mathematical optimization engine
- `pydantic>=2.10,<3.0` — Strict domain & API input validation
- `boto3>=1.35,<2.0` — AWS SDK for DynamoDB, S3, and Step Functions
- `pytest>=8.3,<9.0` & `pytest-cov>=6.0,<7.0` — Automated unit, edge-case, and integration testing

### C. Frontend Dependencies

Defined in [frontend/package.json](frontend/package.json):

- **Core UI:** `react` (`^18.3.1`), `react-dom` (`^18.3.1`), `typescript` (`^5.7.3`), `vite` (`^6.2.0`)
- **Styling & Icons:** `tailwindcss` (`^4.0.9`), `@tailwindcss/vite` (`^4.0.9`), `lucide-react` (`^0.475.0`), `motion` (`^12.4.7`)
- **State & Drag-and-Drop:** `@tanstack/react-query` (`^5.66.0`), `@dnd-kit/core` (`^6.3.1`), `@dnd-kit/utilities` (`^3.2.2`)

---

## 2. Step-by-Step Setup & Run Guide (For Every Teammate)

### Step 1: Clone the Repository

```powershell
git clone https://github.com/anantsaxena14/winter-hack.git
cd winter-hack
```

### Step 2: Set Up Python `3.12` Environment

**Windows (PowerShell):**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

**macOS / Linux:**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

### Step 3: Install Frontend Dependencies

```powershell
cd frontend
npm install
cd ..
```

### Step 4: Configure Environment Variables (Optional for Local Mode)

For local development, defaults already point to `http://127.0.0.1:3001`. If you want custom settings or AWS env vars later:

```powershell
Copy-Item .env.example .env   # On macOS/Linux: cp .env.example .env
```

> **Never commit `.env` or AWS credentials.** `.gitignore` already excludes `.env`, `.venv/`, and `node_modules/`.

### Step 5: Run the Full Stack Locally (2 Terminals)

**Terminal 1 — Start Local Backend API & CP-SAT Solver (`http://127.0.0.1:3001`):**

```powershell
# From repo root (activate .venv first or call .venv python directly)
.\.venv\Scripts\python.exe scripts/local_api.py
```

On startup, this seeds two real synthetic weddings:
- **Mehta & Kapoor Winter Reception (400 Guests)** (`winter-wedding-400`)
- **Sharma Family Sangeet (50 Guests)** (`sharma-sangeet-50`)

**Terminal 2 — Start React Frontend (`http://127.0.0.1:5173`):**

```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open **http://127.0.0.1:5173/** in your browser:
1. Click **Generate Seating Plan** on the **Dashboard** to run the real async workflow (`Validating -> Pre-check -> CP-SAT Solver -> Verifying -> Persisted`).
2. Inspect metrics in **Results** and click **Accept Plan v1**.
3. Open **Seating Planner** to drag-and-drop guests across tables (every drop validates against hard constraints in the backend).
4. Add/cancel guests in **Guests**, then choose **Incremental Reoptimize** on **Dashboard** to see preserved-seat metrics in **Results** and **History & Diffs**.

### Step 6: Run Automated Tests, Typechecks & Benchmarks

```powershell
# 1. Run all unit, edge-case, security, concurrency & integration tests
.\.venv\Scripts\pytest.exe -v

# 2. Check frontend TypeScript & production build
cd frontend
npm run typecheck
npm run build
cd ..

# 3. Optional: Run solver benchmarks (25-800 guests and incremental reoptimization)
.\.venv\Scripts\python.exe tests/benchmarks/benchmark_solver.py
.\.venv\Scripts\python.exe tests/benchmarks/benchmark_incremental.py
```

### Step 7: Connect AWS CLI (Only When Deploying / Validating SAM)

Each teammate deploying to the shared AWS project in `ap-southeast-2` should sign in via browser:

```powershell
aws login --profile shaadi-project --region ap-southeast-2
aws sts get-caller-identity --profile shaadi-project
sam validate --lint --template-file infrastructure/template.yaml --profile shaadi-project --region ap-southeast-2
```
