# BudgetAI – AI-Powered Personal Finance & Budget Management Assistant

**BudgetAI** is a full-stack, agentic AI personal finance assistant built with Python, a Plan-Act (ReAct) reasoning engine, an interactive single-page web dashboard, and Firebase Authentication & Cloud Firestore persistence. Rather than acting as a stateless chatbot that guesses financial numbers, BudgetAI plans multi-step tool executions, validates ledger data, protects user-defined savings goals, and surfaces transparent reasoning traces alongside live analytics.

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Features & Functionalities](#features--functionalities)
- [Agentic AI Architecture & ReAct Workflow](#agentic-ai-architecture--react-workflow)
- [Python Tools & Conversational Memory](#python-tools--conversational-memory)
- [Frontend & Backend Architecture](#frontend--backend-architecture)
- [Firebase Authentication & Cloud Persistence](#firebase-authentication--cloud-persistence)
- [Technology Stack](#technology-stack)
- [Project Folder Structure](#project-folder-structure)
- [Installation & Setup (Windows)](#installation--setup-windows)
- [Running the Application Locally](#running-the-application-locally)
- [Testing Instructions](#testing-instructions)
- [Screenshots](#screenshots)
- [Future Enhancements](#future-enhancements)
- [Author](#author)

---

## Problem Statement

Most simple budgeting scripts and generic LLM chat interfaces struggle with two critical issues in personal finance management:

1. **Lack of Grounded Arithmetic & Multi-Step Reasoning:** Conversational chatbots frequently hallucinate balances or answer affordability questions (e.g., *"Can I afford a weekend trip?"*) without consulting an up-to-date expense ledger or deducting protected savings targets.
2. **Fragmented Context Across Turns:** Users often state their monthly budget, log multiple expenses across mixed formats/currencies in a single sentence, set a savings threshold, and then ask follow-up questions later in the session. Without structured state and conversational memory, financial constraints are lost between turns.

---

## Project Objectives

- Implement a genuine **agentic Plan-Act (ReAct) workflow** in Python (`Thought -> Action -> Observation -> Synthesis -> Decision`) that invokes deterministic financial tools before answering queries.
- Maintain **two-layer memory** combining a turn-by-turn conversation log with a persistent semantic key-value context store for monthly budgets and savings goals.
- Enforce **savings goal protection** and **category-level overspending detection** (flagging categories exceeding 35% of the monthly budget).
- Deliver a responsive, multi-view **web dashboard** with live analytics, voice interaction, and transparent step-trace inspection.
- Secure multi-user expense storage using **Firebase Authentication** and **Cloud Firestore** via server-side ID token verification.

---

## Features & Functionalities

- **Autonomous ReAct Financial Agent:** Parses multi-item expenses, budget limits, savings targets, category queries, and affordability questions across currencies (`$`, `₹`, `Rs`, `INR`, `EUR`) and executes sequential tool calls.
- **Step-by-Step Trace Inspection:** Displays the agent's internal `Thought`, `Action`, `Input`, `Observation`, and `Final Answer` steps directly in the web chat, Streamlit UI, and CLI.
- **Multi-View Web Dashboard (`index.html`):**
  - **Overview:** Live KPI cards (Monthly Budget, Total Spent, Remaining Budget, Savings Target, Discretionary Funds) and recent activity.
  - **Expenses:** Add, inspect, filter, delete, and export transactions (with date, category, and payment mode such as `UPI`, `Card`, `Cash`).
  - **Analytics:** Live SVG category donut chart, payment mode distribution, budget utilization progress bar, and automated insights.
  - **Budget Plan:** Monthly budget control, per-category spending allocation tracking, and Firestore-backed budget plan support.
  - **Savings Goals:** Configure protected savings targets and monitor discretionary safety buffers.
  - **Chat with AI & Voice Assistant:** Natural language agent chat with conversation history recall plus browser voice input/output via Web Speech API (`SpeechRecognition` and `speechSynthesis`).
  - **Reports & Settings:** Financial audit tables, profile management, preferences (`INR`/`USD`, date format, Dark/Light theme, password update), and notification center.
- **Multiple Execution Interfaces:** Full HTTP web application (`web_server.py`), Streamlit interface (`app.py`), interactive/demo CLI (`main.py`), and Jupyter notebook walkthrough (`demo.ipynb`).

---

## Agentic AI Architecture & ReAct Workflow

The core intelligence in `agent.py` (`PersonalBudgetAgent`) operates through a deterministic **Plan-Act (ReAct) Loop** capped at `max_steps = 8`:

```text
User Query
   │
   ▼
[1. Intent & Entity Extraction] ──► _parse_query_intent() (Regex + Currency Normalization)
   │
   ├──► Non-financial query? ─────► _get_general_chat_response() ──► Direct Response
   │
   ▼ Financial query
[2. State Priority Resolution] ───► Current Query > Live BudgetTools > AgentMemory Recall
   │
   ▼
[3. Action Planning] ─────────────► Queue tools: add_expense / set_savings_goal /
   │                                check_budget_status / get_summary
   ▼
[4. Iterative Execution Loop] ────► For each planned action:
   │                                  Thought ─► Action ─► tools.execute_tool() ─► Observation
   │                                  (Recorded as StepTrace dataclass)
   ▼
[5. Arithmetic Synthesis & Decision]
   │  remaining = monthly_budget - total_spent
   │  discretionary = remaining - savings_goal
   │  can_afford = discretionary >= target_cost
   │
   ▼
[6. Memory Persistence] ──────────► memory.add_turn(...) + Final Response + Full Trace
```

Every affordability question explicitly inspects live ledger totals and subtracts the protected `savings_goal` from remaining funds before issuing an **Approved (`YES`)** or **Denied (`NO`)** decision with exact cushion or shortfall figures.

---

## Python Tools & Conversational Memory

### Financial Toolset (`tools.py` – `BudgetTools`)

`BudgetTools` exposes schema-defined tools (`get_tool_definitions()`) and dispatches calls dynamically through `execute_tool(tool_name, arguments)`:

| Tool Method | Purpose | Key Validations & Outputs |
|---|---|---|
| `add_expense(item, amount, category, date, payment_mode)` | Logs a transaction to the ledger | Coerces and validates positive `float` amounts, normalizes categories, returns JSON with updated category & overall totals |
| `delete_expense(expense_id)` | Removes an expense by numeric ID | Filters ledger safely and confirms deletion status in JSON |
| `get_summary(category=None)` | Computes overall or category-filtered spending | Aggregates per-category totals, item counts, and matching entries |
| `set_savings_goal(amount)` | Sets a protected monthly savings target | Rejects negative amounts and persists target for affordability checks |
| `check_budget_status(budget=None)` | Evaluates financial health against limits | Computes `remaining_budget`, `discretionary_funds_after_savings`, `is_overbudget`, `is_savings_threatened`, and flags categories exceeding **35%** of total budget |

### Two-Layer Conversational Memory (`memory.py` – `AgentMemory`)

- **Turn-by-Turn Execution Log (`turns: List[Turn]`):** Uses the `Turn` dataclass to store `turn_id`, `user_query`, `thoughts`, `actions`, `observations`, and `final_response`.
- **Semantic Key-Value Context Store (`context: Dict[str, Any]`):** Persists `monthly_budget`, `savings_goal`, and `user_preferences` via `remember(key, value)` and `recall(key, default)`.
- **Context Snapshots & History Formatting:** `get_conversation_history(last_n)` summarizes recent turns, while `get_context_snapshot()` provides structured memory telemetry for the `/api/state` endpoint and UI inspection.

---

## Frontend & Backend Architecture

### Backend (`web_server.py` & `database.py`)

Built on Python's standard-library `http.server` (`ThreadingHTTPServer`, `BaseHTTPRequestHandler`) and `urllib.parse`, `web_server.py` serves public frontend files via an explicit allowlist (`/`, `/index.html`, `/firebase-auth.js`, rejecting `.py`, `.json`, `.env`, `.zip`, `.git/`, and `firebase/` paths) and exposes JSON REST endpoints on port `8080`:

- **Public Lifecycle Endpoints:** `/api/auth/status`, `/api/auth/logout`, and `/api/auth/login` (local password fallback disabled with HTTP `403`; Firebase Authentication required).
- **Protected GET Endpoints (Firebase ID Token Required):** `/api/auth/me`, `/api/state`, `/api/budget-plan`, `/api/profile`, `/api/notifications`, `/api/preferences`.
- **Protected POST Endpoints (Firebase ID Token Required):** `/api/chat`, `/api/expense/add`, `/api/expense/delete`, `/api/budget/set`, `/api/savings/set`, `/api/budget-plan/set`, `/api/profile/set`, `/api/notifications/clear`, `/api/preferences`, `/api/reset`.

Every protected `/api/*` request validates the `Authorization: Bearer <ID_TOKEN>` header through `get_authenticated_user()`, derives `uid` strictly from the verified Firebase ID token, and instantiates request-scoped `BudgetTools`, `AgentMemory`, and `PersonalBudgetAgent` objects (`_build_user_context()`). No shared global financial state or automatic sample data is injected into authenticated user accounts.

All user-specific data is persisted per Firebase UID in Cloud Firestore via `database.py`:

- **`users/{firebase_uid}`:** Stores `monthly_budget`, `savings_goal`, `budget_plan`, `profile`, `preferences`, `notifications`, and `memory` (recent conversation turns up to 50 and persisted context variables).
- **`users/{firebase_uid}/expenses/{expense_id}`:** Stores isolated per-user expense documents.
- **`POST /api/reset`:** Resets only the currently authenticated user's Firestore expenses and state back to clean defaults.

### Frontend (`index.html` & `firebase-auth.js`)

`index.html` implements a single-page application in HTML5, CSS3, and vanilla JavaScript ES modules featuring CSS-variable theming (`dark`/`light`), an authentication gate, responsive cards, dynamic SVG visualizations, Web Speech API voice commands, and Bearer-token authenticated API calls (`authorizedFetch()`). On sign-out or account switch, user-specific frontend state is cleared before loading the active user's persisted Firestore workspace.

---

## Firebase Authentication & Cloud Persistence

BudgetAI integrates **Firebase Authentication (Web SDK v10.12.2 ESM)** in `firebase-auth.js` with **Firebase Admin SDK** verification in `web_server.py` and `database.py`:

1. **Client Sign-In & Session Control (`firebase-auth.js`):**
   - Email & Password Sign-In / Sign-Up (`signInWithEmailAndPassword`, `createUserWithEmailAndPassword`)
   - Google OAuth Sign-In (`GoogleAuthProvider`, `signInWithPopup`)
   - Password Reset & In-App Password Change (`sendPasswordResetEmail`, `confirmPasswordReset`, `reauthenticateWithCredential`, `updatePassword`)
   - Awaits `setPersistence(auth, browserSessionPersistence)` and `auth.authStateReady()` before triggering workspace initialization.
2. **Backend Token Bridge & Strict Isolation (`/api/auth/me` & `get_authenticated_user`):**
   - The frontend obtains a short-lived ID token via `auth.currentUser.getIdToken()` and attaches it to every protected request (`Authorization: Bearer <ID_TOKEN>`).
   - `web_server.py` verifies the token via `firebase_admin.auth.verify_id_token(token)` (returning HTTP `401` on missing, malformed, expired, or invalid tokens) and isolates all Cloud Firestore reads and writes to the verified `uid`.

> **Security Note:** Never commit `firebase/serviceAccountKey*.json` or any Firebase Admin private key to version control. Always keep private credentials local and excluded via `.gitignore`.

---

## Technology Stack

| Layer | Technologies Used |
|---|---|
| **Language** | Python 3.x |
| **Agentic Core** | Custom Plan-Act (ReAct) Engine (`agent.py`, `tools.py`, `memory.py`) |
| **Backend Web Server** | Python `http.server` (`ThreadingHTTPServer`), `json`, `urllib.parse` |
| **Cloud Auth & Database** | Firebase Auth Web SDK v10.12.2, `firebase-admin` (Auth + Cloud Firestore) |
| **Frontend UI** | HTML5, CSS3, Vanilla JavaScript (ES Modules), Web Speech API, Google Fonts (`Inter`, `Outfit`) |
| **Alternative UIs & Notebook** | Streamlit, Pandas (`app.py`), CLI (`main.py`), Jupyter Notebook (`demo.ipynb`) |
| **Testing** | Python `unittest` (`test_agent.py`) |

---

## Project Folder Structure

```text
personalbudgetagentsubmission/
├── agent.py                # PersonalBudgetAgent ReAct loop, StepTrace, intent parser
├── tools.py                # BudgetTools class & financial tool definitions
├── memory.py               # AgentMemory & Turn dataclass for multi-turn state
├── database.py             # Firebase Admin & Cloud Firestore CRUD operations
├── web_server.py           # Threaded HTTP REST API, Firebase token guard & static allowlist (port 8080)
├── index.html              # Multi-view web dashboard SPA & interactive client UI
├── firebase-auth.js        # Firebase Web SDK v10 authentication & token bridge
├── app.py                  # Interactive Streamlit dashboard UI
├── main.py                 # Terminal demonstration & interactive CLI runner
├── test_agent.py           # Automated unittest suite for tools, memory & agent
├── demo.ipynb              # Jupyter notebook demonstrating multi-step agent goals
├── requirements.txt        # Python package dependencies
├── PROJECT_STRUCTURE.md    # Detailed file-by-file architectural documentation
├── .gitignore              # Git exclusions for secrets, caches, logs & backups
├── README.md               # Project documentation
└── firebase/               # Local directory for Firebase Admin service-account JSON (gitignored)
```

---

## Installation & Setup (Windows)

### Prerequisites

- **Python 3.10+** installed and added to PATH
- **Google Chrome** (or any modern browser)
- *(Optional for Firestore sync)* A Firebase project with Cloud Firestore & Authentication enabled, plus your own downloaded Firebase Admin service account JSON key

### Step-by-Step Setup (PowerShell)

1. **Clone the repository and enter the project folder:**
   ```powershell
   git clone <your-repository-url>
   cd personalbudgetagentsubmission
   ```

2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. **Install required Python dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Configure Firebase Admin Credentials (Required for Web Dashboard Persistence):**
   - Download your Firebase Admin SDK private key from **Firebase Console → Project Settings → Service Accounts**.
   - Place the key locally at `firebase\serviceAccountKey_NEW.json` (this path is automatically ignored by `.gitignore`).
   - All protected web API endpoints require valid Firebase Authentication and Cloud Firestore access (returning HTTP `401` when unauthenticated and HTTP `500` if Firestore credentials are unavailable). The offline CLI (`main.py`), Streamlit UI (`app.py`), and unit tests (`test_agent.py`) run standalone without Firebase credentials.

---

## Running the Application Locally

### 1. Full Web Application (Recommended)

Start the Python HTTP server:

```powershell
python web_server.py
```

By default, the server starts on port `8080` (you can pass a custom port such as `python web_server.py 8081`). Open **Google Chrome** and navigate to:

```text
http://localhost:8080
```

### 2. Streamlit Web UI

```powershell
streamlit run app.py
```

### 3. Terminal Demo & Interactive CLI

Run the scripted multi-step demonstration:

```powershell
python main.py
```

Or launch an interactive terminal chat session:

```powershell
python main.py --interactive
```

### 4. Jupyter Notebook Walkthrough

```powershell
jupyter notebook demo.ipynb
```

---

## Testing Instructions

Run the complete automated `unittest` suite covering tool validation, savings-goal alerts, cross-turn memory recall, currency parsing, and ReAct affordability decisions:

```powershell
python -m unittest -v test_agent.py
```

To verify Python syntax across all modules:

```powershell
python -m py_compile agent.py tools.py memory.py database.py web_server.py app.py main.py test_agent.py
```

To verify your local Firebase Admin & Cloud Firestore connectivity safely without modifying stored records (requires local service account key):

```powershell
python -c "import database; database.test_firestore_connection()"
```

---

## Screenshots

> Add captured screenshots to `docs/screenshots/` and link them below before final portfolio showcase.

| Dashboard Overview | AI Agent Chat & ReAct Trace |
|---|---|
| ![Overview Dashboard](docs/screenshots/overview-dashboard.png) | ![AI Chat and ReAct Trace](docs/screenshots/ai-chat-react-trace.png) |

| Spending Analytics & Budget Plan | Voice Assistant & Authentication |
|---|---|
| ![Spending Analytics](docs/screenshots/spending-analytics.png) | ![Firebase Authentication](docs/screenshots/firebase-authentication.png) |

---

## Future Enhancements

- **LLM Provider Pluggability:** Connect optional LLM backends (OpenAI / Gemini / GitHub Models) behind a clean planner interface while keeping deterministic tool validation as guardrails.
- **Interactive Category Budget Allocation Editor UI:** Add frontend category limit editing controls wired to the existing `/api/budget-plan` and `/api/budget-plan/set` endpoints.
- **CSV / PDF Report Export:** Add client-side CSV and formatted report download triggers in Reports.
- **Recurring Bills & Scheduled Alerts:** Support automated recurring transactions (rent, subscriptions) and proactive bill reminders.
- **Receipt OCR Parsing:** Extract item names, dates, and totals from uploaded receipt images into `add_expense`.
- **Automated CI Workflow:** Add GitHub Actions to run `unittest` and `py_compile` checks on every push and pull request.

---

## Author

**Sachin Singh Dhami**  
*Built as part of CSE476 (Agentic AI and Intelligent Automation) — Personal Budget Assistant (Topic T1)*
