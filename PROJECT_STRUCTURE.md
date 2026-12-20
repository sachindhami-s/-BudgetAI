# Project Structure – BudgetAI

This document explains the purpose, responsibilities, and interactions of each key file in the **BudgetAI – AI-Powered Personal Finance & Budget Management Assistant** repository.

---

## Core Agentic AI Modules

### 1. `agent.py` — Plan-Act (ReAct) Reasoning Engine
Implements the autonomous agent loop and execution trace model:
- **`StepTrace` (`@dataclass`):** Captures every reasoning step (`step_number`, `thought`, `action`, `action_input`, `observation`, `is_final`, `final_answer`).
- **`PersonalBudgetAgent`:**
  - `_parse_query_intent(query)`: Uses regular expressions (`re`) to extract expense clauses, multi-item purchases, currency formats (`$`, `₹`, `Rs`, `INR`, `rupees`, `dollars`, `EUR`), monthly budgets, savings goals, category filters, and affordability questions.
  - `_is_conversation_recall_query(user_query, intent)`: Detects prompts requesting recent conversation history and responds using `memory.get_conversation_history()`.
  - `_get_general_chat_response(user_query, intent)`: Handles conversational/technical fallback queries only when no financial intent or keyword is detected.
  - `run(user_query)`: Resolves active budget/savings state (prioritizing the current query, then live `BudgetTools`, then `AgentMemory`), queues sequential tool calls, executes them via `tools.execute_tool()`, performs discretionary-fund arithmetic (`remaining_balance - savings_goal >= target_cost`) for affordability queries, and saves the completed turn to `AgentMemory`.
  - `print_trace(trace_result)`: Formats multi-step ReAct traces for terminal output.

### 2. `tools.py` — Deterministic Financial Toolset
Implements `BudgetTools`, encapsulating all ledger mutations and budget calculations with strict input validation and JSON-serialized outputs:
- **`add_expense(item, amount, category, date, payment_mode)`:** Validates positive numeric amounts, cleans fields, appends ledger entries with sequential IDs, and returns updated category and overall totals.
- **`delete_expense(expense_id)`:** Removes an expense entry by ID and returns a structured status message.
- **`get_summary(category=None)`:** Aggregates spending across all categories or filters by a specific category.
- **`set_savings_goal(amount)`:** Sets or updates the protected monthly savings goal (rejecting negative values).
- **`check_budget_status(budget=None)`:** Compares total spending against `monthly_budget`, calculates `remaining_budget` and `discretionary_funds_after_savings`, sets `is_overbudget` and `is_savings_threatened` flags, and warns when any category exceeds **35%** of the monthly budget.
- **`get_tool_definitions()` & `execute_tool(tool_name, arguments)`:** Exposes tool schemas and routes agent tool calls dynamically.

### 3. `memory.py` — Conversational & Semantic State Memory
Provides persistent multi-turn context across user interactions:
- **`Turn` (`@dataclass`):** Stores `turn_id`, `user_query`, `thoughts`, `actions`, `observations`, and `final_response`.
- **`AgentMemory`:**
  - `add_turn(...)`: Appends completed execution turns with monotonically increasing `turn_id` values preserved across the 50-turn persistence window.
  - `remember(key, value)` / `recall(key, default)`: Reads and writes persistent semantic context (`monthly_budget`, `savings_goal`, `user_preferences`, and custom remembered keys).
  - `get_conversation_history(last_n=5)`: Formats recent turns for planner context inspection.
  - `get_context_snapshot()`: Returns a JSON-serializable summary of turns and context variables for API responses and frontend dashboards.

---

## Web Server, Cloud Persistence & Authentication

### 4. `web_server.py` — Backend HTTP Server & REST API
Pure-Python HTTP server built with `http.server` (`ThreadingHTTPServer`, `BaseHTTPRequestHandler`) and `urllib.parse`, listening on port `8080` by default:
- Serves only explicitly allowlisted public frontend files (`/`, `/index.html`, `/firebase-auth.js`), blocking direct HTTP access to Python source files, JSON keys, archives, dotfiles, and `firebase/`.
- Eliminates shared global financial state by constructing request-scoped `BudgetTools`, `AgentMemory`, and `PersonalBudgetAgent` instances per verified user (`_build_user_context()`). Keeps `initialize_sample_data()` strictly as an isolated helper for standalone demo/testing use rather than real user accounts.
- **`get_authenticated_user(handler)` & `_require_authenticated_user()`:** Extract `Authorization: Bearer <ID_TOKEN>` headers and verify Firebase ID tokens via `firebase_admin.auth.verify_id_token`, rejecting missing or invalid tokens with HTTP `401` and binding all operations strictly to the verified `uid`.
- **`_serialize_memory()` & `_save_preserved_user_state()`:** Persist `AgentMemory` turns (latest 50) and full `context` while updating budgets, savings goals, or preferences without overwriting existing turns or unrelated Firestore fields.
- **Public Auth Lifecycle Routes:** `/api/auth/status`, `/api/auth/logout`, `/api/auth/login` (local demo fallback disabled, returns HTTP `403`).
- **Protected GET Endpoints:** `/api/auth/me`, `/api/state`, `/api/budget-plan`, `/api/profile`, `/api/notifications`, `/api/preferences`.
- **Protected POST Endpoints:** `/api/chat` (runs request-scoped `agent.run()` and returns serialized `StepTrace` data), `/api/expense/add`, `/api/expense/delete`, `/api/budget/set`, `/api/savings/set`, `/api/budget-plan/set`, `/api/profile/set`, `/api/notifications/clear`, `/api/preferences`, `/api/reset` (resets only the authenticated user's data).

### 5. `database.py` — Cloud Firestore Persistence Layer
Initializes `firebase_admin` using the local service-account JSON key (`firebase/serviceAccountKey_NEW.json`, kept locally outside version control and excluded via `.gitignore`) and enforces user UID validation (`_validate_uid()`) before reading or writing Cloud Firestore:
- **Document & Subcollection Hierarchy:** Stores user profile, preferences, budget limits (`monthly_budget`, `savings_goal`, `budget_plan`), `notifications` (latest 50), and agent `memory` (`turns` and `context`) at `users/{firebase_uid}`, and per-user expenses under `users/{firebase_uid}/expenses/{expense_id}`.
- `get_firestore_client()` / `_initialize_firebase()` (raises `FileNotFoundError` cleanly if the service account key is missing).
- `default_user_state(email)` / `get_user_state(uid, email)` / `save_user_state(uid, updates)`.
- `save_expense(uid, expense)` / `get_expenses(uid)` / `delete_expense(uid, expense_id)`.
- `reset_user_data(uid, email)` (deletes only the specified user's expenses subcollection and resets `users/{firebase_uid}` to clean defaults).
- Built-in read-only connection check (`test_firestore_connection()`) and standalone CRUD test (`test_firestore_expense_crud()`).

### 6. `index.html` — Single-Page Dashboard Frontend
Self-contained responsive web UI (HTML5, CSS3, Vanilla JS) communicating with `web_server.py` and `firebase-auth.js`:
- **Authentication Gate:** Sign In, Create Account, Forgot Password, Password Reset action handling, Google Sign-In button, and Dark/Light theme toggle; waits for verified Firebase session initialization before loading workspace data (`authorizedFetch()`) and clears user state upon sign-out or account switch.
- **Nine Navigation Views:** `view-overview`, `view-expenses`, `view-analytics` (SVG donut & trend charts plus category/payment-mode breakdowns), `view-budget-plan`, `view-savings-goals`, `view-voice-assistant` (Web Speech API `SpeechRecognition` + `speechSynthesis`), `view-chat` (interactive AI chat with expandable ReAct step traces), `view-reports` (financial audit KPIs & transaction report table), and `view-settings` (profile, currency/date preferences, password update, and session controls).

### 7. `firebase-auth.js` — Firebase Web Authentication Module
ES module integrating **Firebase Web SDK v10.12.2** (`firebase-app.js` and `firebase-auth.js`):
- Configures `browserSessionPersistence` and initializes `GoogleAuthProvider`.
- Implements `signInUser`, `signUpUser`, `signInWithGoogle`, `signOutCurrentUser`, `sendUserPasswordResetEmail`, `changeUserPassword`, `confirmPasswordResetCode`, `verifyUserPasswordResetCode`, `reauthenticateCurrentUser`, `getCurrentUserToken`, and `subscribeToAuthChanges`.
- Maps Firebase auth error codes to user-friendly messages (`getFriendlyAuthErrorMessage`) and exposes `window.FirebaseAuth` for `index.html`.

---

## Testing, Demonstration & Alternative Entry Points

### 8. `test_agent.py` — Automated Unit & Integration Test Suite
Uses Python's built-in `unittest` framework (`TestPersonalBudgetAssistant`) to verify:
- Core expense logging and category summaries (`test_tools_add_expense_and_summary`).
- Savings-goal protection and overspending warnings (`test_tools_savings_goal_and_budget_check`).
- Conversational turn buffer and context recall (`test_memory_turn_history_and_recall`).
- Multi-step Plan-Act logging and summary synthesis (`test_agent_multistep_logging_and_summary`).
- Affordability decision making across budget states (`test_agent_affordability_decision_making`, `test_agent_rubric_exact_trip_affordability`).
- Cross-turn memory recall, multi-currency parsing (dollars and rupees), and postfix keyword handling (`test_agent_remembers_earlier_turns`, `test_currency_phrasings_rupees`, `test_set_budget_phrasing_and_sync`, `test_postfix_keywords_budget_and_savings`).

### 9. `demo.ipynb` — Interactive Jupyter Notebook Demonstration
Structured walkthrough demonstrating initialization of `BudgetTools`, `AgentMemory`, and `PersonalBudgetAgent`, followed by three multi-step scenarios (multi-item logging, affordability arithmetic, cross-turn memory recall with protected savings goals) and final state inspection with preserved output traces.

### 10. `app.py` — Streamlit Web Dashboard
Alternative Python-only web UI built with `streamlit` and `pandas` featuring live metric cards, overspending alerts, an expense ledger table, quick demo prompt buttons, and expandable ReAct trace panels.

### 11. `main.py` — CLI Demonstration & Interactive Shell
Command-line entry point providing both a scripted multi-goal demo (`python main.py`) and an interactive terminal loop (`python main.py --interactive`).

### 12. Repository & Configuration Files
- `requirements.txt`: Lists the external Python dependencies (`firebase-admin`, `streamlit`, `pandas`).
- `.gitignore`: Excludes Python caches, virtual environments, `.env` files, IDE files, logs, backup ZIP archives, and Firebase Admin service-account credentials.
- `README.md`: Complete project documentation, setup instructions, architecture overview, and portfolio summary.
