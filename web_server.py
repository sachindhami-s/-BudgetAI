"""
web_server.py - Ultra-modern Web Application Server for Personal Budget Assistant Agent (Topic T1)
Run directly via: python web_server.py
Zero dependencies required (pure Python standard library).
"""

import copy
import json
import math
import os
import sys
import mimetypes
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote

# Import Agent Core
from tools import BudgetTools
from memory import AgentMemory, Turn
from agent import PersonalBudgetAgent

# Import Firebase Admin & Database Connection Layer (Phase 15C)
import firebase_admin
from firebase_admin import auth as fb_auth
import database
try:
    database.get_firestore_client()
except Exception as _fb_init_err:
    sys.stderr.write(f"[Warning] Firebase Admin initialization check: {_fb_init_err}\n")

PORT = 8080

PUBLIC_STATIC_DIR = os.path.realpath(os.path.dirname(__file__))

ALLOWED_STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/firebase-auth.js": ("firebase-auth.js", "text/javascript; charset=utf-8"),
}

PROHIBITED_STATIC_EXTENSIONS = (
    ".py", ".pyc", ".pyo", ".json", ".zip", ".env",
    ".pem", ".key", ".p12", ".log", ".txt", ".md", ".ipynb", ".bak", ".tmp"
)

MAX_REQUEST_BODY_BYTES = 1024 * 1024

ALLOWED_PROFILE_FIELDS = (
    "name", "role", "email", "phone", "dob",
    "location", "member_since", "currency", "default_category"
)


def get_authenticated_user(handler: BaseHTTPRequestHandler):
    """
    Extracts and verifies the Firebase ID token from the HTTP Authorization header.
    Format: 'Authorization: Bearer <ID_TOKEN>'
    Returns dict with safe user details {'uid': uid, 'email': email} if verified,
    or None if missing, malformed, expired, or invalid.
    """
    auth_header = handler.headers.get("Authorization", "")
    if not auth_header:
        return None

    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None

    token = parts[1].strip()
    if not token:
        return None

    try:
        decoded_token = fb_auth.verify_id_token(token)
        uid = decoded_token.get("uid")
        if not uid:
            return None
        return {
            "uid": uid,
            "email": decoded_token.get("email", "")
        }
    except Exception:
        return None


def _serialize_memory(memory: AgentMemory) -> dict:
    """Serializes AgentMemory turns and full context for per-user Firestore persistence."""
    serialized_turns = [
        {
            "turn_id": t.turn_id,
            "user_query": t.user_query,
            "thoughts": list(t.thoughts),
            "actions": list(t.actions),
            "observations": list(t.observations),
            "final_response": t.final_response,
        }
        for t in memory.turns[-50:]
    ]
    ctx = copy.deepcopy(memory.context) if isinstance(memory.context, dict) else {}
    raw_budget = ctx.get("monthly_budget")
    ctx["monthly_budget"] = float(raw_budget) if raw_budget is not None else None
    raw_savings = ctx.get("savings_goal")
    ctx["savings_goal"] = float(raw_savings) if raw_savings is not None else 0.0
    raw_prefs = ctx.get("user_preferences")
    ctx["user_preferences"] = copy.deepcopy(raw_prefs) if isinstance(raw_prefs, dict) else {}
    return {
        "turns": serialized_turns,
        "context": ctx,
    }


def _save_preserved_user_state(
    uid: str,
    top_updates: dict,
    context_updates: dict,
    email: str = "",
    existing_state: dict = None,
) -> None:
    """Updates target state and memory.context keys while preserving existing turns and context keys."""
    user_state = existing_state if existing_state is not None else database.get_user_state(uid, email=email)
    existing_mem = user_state.get("memory", {})
    mem_turns = (
        list(existing_mem.get("turns", []))
        if isinstance(existing_mem, dict) and isinstance(existing_mem.get("turns"), list)
        else []
    )
    mem_ctx = (
        copy.deepcopy(existing_mem.get("context", {}))
        if isinstance(existing_mem, dict) and isinstance(existing_mem.get("context"), dict)
        else {}
    )
    mem_ctx.update(copy.deepcopy(context_updates))

    payload = copy.deepcopy(top_updates)
    payload["memory"] = {
        "turns": mem_turns[-50:],
        "context": mem_ctx,
    }
    database.save_user_state(uid, payload)


def _build_user_context(uid: str, email: str = ""):
    """
    Loads isolated, request-scoped BudgetTools, AgentMemory, PersonalBudgetAgent,
    and persisted user state strictly for the verified Firebase UID.
    """
    user_state = database.get_user_state(uid, email=email)
    user_expenses = database.get_expenses(uid)

    mem_data = user_state.get("memory", {})
    stored_ctx = mem_data.get("context", {}) if isinstance(mem_data, dict) else {}

    tools = BudgetTools()
    tools.expenses = user_expenses

    raw_budget = user_state.get("monthly_budget")
    if raw_budget is not None:
        tools.monthly_budget = float(raw_budget)
    elif stored_ctx.get("monthly_budget") is not None:
        tools.monthly_budget = float(stored_ctx.get("monthly_budget"))
    else:
        tools.monthly_budget = None

    raw_savings = user_state.get("savings_goal")
    if raw_savings is not None:
        tools.savings_goal = float(raw_savings)
    elif stored_ctx.get("savings_goal") is not None:
        tools.savings_goal = float(stored_ctx.get("savings_goal"))
    else:
        tools.savings_goal = 0.0

    persisted_prefs = user_state.get("preferences", {})
    mem_prefs = stored_ctx.get("user_preferences", {})
    merged_prefs = copy.deepcopy(mem_prefs) if isinstance(mem_prefs, dict) else {}
    if isinstance(persisted_prefs, dict):
        merged_prefs.update(copy.deepcopy(persisted_prefs))

    hydrated_ctx = copy.deepcopy(stored_ctx) if isinstance(stored_ctx, dict) else {}
    hydrated_ctx["monthly_budget"] = tools.monthly_budget
    hydrated_ctx["savings_goal"] = tools.savings_goal
    hydrated_ctx["user_preferences"] = merged_prefs

    memory = AgentMemory()
    memory.context = hydrated_ctx
    for t_dict in mem_data.get("turns", []):
        memory.turns.append(
            Turn(
                turn_id=int(t_dict.get("turn_id", len(memory.turns) + 1)),
                user_query=str(t_dict.get("user_query", "")),
                thoughts=list(t_dict.get("thoughts", [])),
                actions=list(t_dict.get("actions", [])),
                observations=list(t_dict.get("observations", [])),
                final_response=str(t_dict.get("final_response", "")),
            )
        )

    agent = PersonalBudgetAgent(tools=tools, memory=memory)
    return user_state, tools, memory, agent


def initialize_sample_data():
    """
    Builds an isolated sample demo dataset exclusively for standalone demo/testing
    workflows. Never attached to global server state or real user accounts.
    """
    demo_tools = BudgetTools()
    demo_tools.monthly_budget = 10000.0
    demo_tools.savings_goal = 5000.0

    sample_expenses = [
        {"item": "Pizza",               "amount": 450,  "category": "food & dining",    "date": "25 May 2025", "payment_mode": "UPI"},
        {"item": "Metro Card Recharge", "amount": 150,  "category": "transport",        "date": "25 May 2025", "payment_mode": "Card"},
        {"item": "Movie Ticket",        "amount": 300,  "category": "entertainment",    "date": "24 May 2025", "payment_mode": "UPI"},
        {"item": "Grocery Shopping",    "amount": 600,  "category": "food & dining",    "date": "24 May 2025", "payment_mode": "Cash"},
        {"item": "Amazon Order",        "amount": 350,  "category": "shopping",         "date": "23 May 2025", "payment_mode": "Card"},
        {"item": "Electricity Bill",    "amount": 320,  "category": "bills & utilities","date": "23 May 2025", "payment_mode": "UPI"},
        {"item": "Coffee",              "amount": 150,  "category": "food & dining",    "date": "22 May 2025", "payment_mode": "Cash"},
        {"item": "Cab Ride",            "amount": 450,  "category": "transport",        "date": "22 May 2025", "payment_mode": "UPI"},
        {"item": "Netflix Subscription","amount": 150,  "category": "entertainment",    "date": "21 May 2025", "payment_mode": "Card"},
        {"item": "Miscellaneous",       "amount": 320,  "category": "others",           "date": "21 May 2025", "payment_mode": "Cash"},
    ]
    for exp in sample_expenses:
        demo_tools.add_expense(**exp)

    demo_budget_plan = {
        "food & dining":    3000,
        "transport":        1500,
        "entertainment":    1000,
        "shopping":         1500,
        "bills & utilities":2000,
        "others":           1000,
    }
    return demo_tools, demo_budget_plan


# ---------------------------------------------------------------------------
# HTTP Request Handler
# ---------------------------------------------------------------------------
class BudgetAgentHTTPRequestHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        try:
            msg = format % args
        except Exception:
            msg = " ".join(str(a) for a in args) if args else str(format)
        sys.stderr.write(f"[HTTP] {self.command} {self.path} - {msg}\n")
        sys.stderr.flush()

    def _send_json(self, data, status=200):
        body = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type",   "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin",  "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin",  "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.end_headers()

    def _require_authenticated_user(self):
        """Enforces Firebase ID token verification for protected API endpoints."""
        user = get_authenticated_user(self)
        if not user:
            self._send_json({
                "status": "error",
                "authenticated": False,
                "error": "Unauthorized"
            }, status=401)
            return None
        return user

    def _is_prohibited_static_path(self, decoded_path: str) -> bool:
        """Identifies traversal attempts and sensitive/non-public paths."""
        lower_path = decoded_path.lower()
        segments = [seg for seg in lower_path.split("/") if seg]
        if ".." in segments or any(seg.startswith(".") for seg in segments):
            return True
        if segments and segments[0] == "firebase":
            return True
        if "serviceaccount" in lower_path:
            return True
        if lower_path.endswith(PROHIBITED_STATIC_EXTENSIONS):
            return True
        candidate = os.path.realpath(os.path.join(PUBLIC_STATIC_DIR, decoded_path.lstrip("/")))
        return os.path.exists(candidate)

    # ------------------------------------------------------------------
    # GET handlers
    # ------------------------------------------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        # --- /api/auth/status (Phase 13B) ---
        if path == "/api/auth/status":
            self._send_json({
                "status": "success",
                "authenticated": False
            })
            return

        # --- Strict Firebase Auth Enforcement for all protected /api/* GET routes ---
        if path.startswith("/api/"):
            auth_user = self._require_authenticated_user()
            if not auth_user:
                return

            uid = auth_user["uid"]
            email = auth_user.get("email", "")

            # --- /api/auth/me (Phase 15C: Secure Firebase User Identity Bridge) ---
            if path == "/api/auth/me":
                self._send_json({
                    "authenticated": True,
                    "uid": uid,
                    "email": email
                }, status=200)
                return

            # --- /api/state ---
            if path == "/api/state":
                try:
                    user_state, tools, memory, _ = _build_user_context(uid, email=email)
                except Exception as fs_err:
                    sys.stderr.write(f"[Firestore] Error loading state for {uid}: {fs_err}\n")
                    self._send_json({"error": "Database service unavailable."}, status=500)
                    return

                summary_raw = tools.get_summary()
                summary = json.loads(summary_raw)
                status_raw = tools.check_budget_status()
                status_json = json.loads(status_raw)
                mem_snapshot = memory.get_context_snapshot()

                state = {
                    "monthly_budget": tools.monthly_budget,
                    "savings_goal":   tools.savings_goal,
                    "total_spent":    summary.get("total_spent", 0.0),
                    "categories":     summary.get("categories", {}),
                    "expenses":       tools.expenses,
                    "budget_status":  status_json,
                    "budget_plan":    user_state.get("budget_plan", {}),
                    "memory":         mem_snapshot,
                    "registered_tools": [t["name"] for t in tools.get_tool_definitions()]
                }
                self._send_json(state)
                return

            # --- /api/budget-plan ---
            if path == "/api/budget-plan":
                try:
                    user_state = database.get_user_state(uid, email=email)
                except Exception as fs_err:
                    sys.stderr.write(f"[Firestore] Error loading budget plan for {uid}: {fs_err}\n")
                    self._send_json({"error": "Database service unavailable."}, status=500)
                    return
                self._send_json({"status": "success", "budget_plan": user_state.get("budget_plan", {})})
                return

            # --- /api/profile ---
            if path == "/api/profile":
                try:
                    user_state = database.get_user_state(uid, email=email)
                except Exception as fs_err:
                    sys.stderr.write(f"[Firestore] Error loading profile for {uid}: {fs_err}\n")
                    self._send_json({"error": "Database service unavailable."}, status=500)
                    return
                self._send_json({"status": "success", "profile": user_state.get("profile", {})})
                return

            # --- /api/notifications ---
            if path == "/api/notifications":
                try:
                    user_state = database.get_user_state(uid, email=email)
                except Exception as fs_err:
                    sys.stderr.write(f"[Firestore] Error loading notifications for {uid}: {fs_err}\n")
                    self._send_json({"error": "Database service unavailable."}, status=500)
                    return
                self._send_json({"status": "success", "notifications": user_state.get("notifications", [])})
                return

            # --- /api/preferences ---
            if path == "/api/preferences":
                try:
                    user_state = database.get_user_state(uid, email=email)
                except Exception as fs_err:
                    sys.stderr.write(f"[Firestore] Error loading preferences for {uid}: {fs_err}\n")
                    self._send_json({"error": "Database service unavailable."}, status=500)
                    return
                self._send_json({"status": "success", "preferences": user_state.get("preferences", {})})
                return

            self._send_json({"error": "Endpoint not found"}, status=404)
            return

        # --- Explicit Public Frontend Allowlist (Phase 16A) ---
        decoded_path = unquote(path).replace("\\", "/")
        if ".." not in [seg for seg in decoded_path.split("/") if seg] and decoded_path in ALLOWED_STATIC_FILES:
            filename, content_type = ALLOWED_STATIC_FILES[decoded_path]
            file_path = os.path.realpath(os.path.join(PUBLIC_STATIC_DIR, filename))
            if os.path.commonpath([PUBLIC_STATIC_DIR, file_path]) == PUBLIC_STATIC_DIR and os.path.isfile(file_path):
                with open(file_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(content)
            else:
                self.send_error(404, f"{filename} not found")
            return

        if self._is_prohibited_static_path(decoded_path):
            self.send_error(403, "Forbidden")
            return

        self.send_error(404, "Not Found")

    # ------------------------------------------------------------------
    # POST handlers
    # ------------------------------------------------------------------
    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            content_length = int(self.headers.get("Content-Length", 0))
        except (ValueError, TypeError):
            self._send_json({"error": "Invalid Content-Length header"}, status=400)
            return

        if content_length < 0 or content_length > MAX_REQUEST_BODY_BYTES:
            self._send_json({"error": "Request body too large or invalid"}, status=400)
            return

        raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"

        try:
            body = json.loads(raw_body)
            if not isinstance(body, dict):
                body = {}
        except Exception:
            body = {}

        # --- /api/auth/login (Disabled: Firebase Authentication required) ---
        if path == "/api/auth/login":
            self._send_json({
                "status": "error",
                "authenticated": False,
                "message": "Local demo password login is disabled. Please sign in with Firebase Authentication."
            }, status=403)
            return

        # --- /api/auth/logout (Phase 13B) ---
        if path == "/api/auth/logout":
            self._send_json({
                "status": "success",
                "authenticated": False,
                "message": "Logged out successfully"
            })
            return

        # --- Strict Firebase Auth Enforcement for all protected /api/* POST routes ---
        if path.startswith("/api/"):
            auth_user = self._require_authenticated_user()
            if not auth_user:
                return
        else:
            self.send_error(404, "Endpoint not found")
            return

        uid = auth_user["uid"]
        email = auth_user.get("email", "")

        # --- /api/chat ---
        if path == "/api/chat":
            user_message = str(body.get("message", "")).strip()
            if not user_message:
                self._send_json({"error": "Empty message"}, status=400)
                return

            try:
                user_state, tools, memory, agent = _build_user_context(uid, email=email)
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error loading chat context for {uid}: {fs_err}\n")
                self._send_json({"error": "Database service unavailable."}, status=500)
                return

            initial_count = len(tools.expenses)
            result = agent.run(user_message)

            try:
                new_expenses = tools.expenses[initial_count:]
                if new_expenses:
                    next_id = max([e.get("id", 0) for e in tools.expenses[:initial_count] if isinstance(e.get("id"), int)] + [0]) + 1
                    user_notifs = list(user_state.get("notifications", []))
                    for exp in new_expenses:
                        exp["id"] = next_id
                        next_id += 1
                        database.save_expense(uid, exp)
                        user_notifs.insert(0, {
                            "id":      len(user_notifs) + 1,
                            "type":    "expense",
                            "title":   "Expense Added",
                            "message": f"{exp.get('item', '')} - \u20b9{float(exp.get('amount', 0)):.0f} added successfully.",
                            "time":    "just now",
                            "read":    False,
                        })
                    user_state["notifications"] = user_notifs[:50]

                database.save_user_state(uid, {
                    "monthly_budget": tools.monthly_budget,
                    "savings_goal": float(tools.savings_goal) if tools.savings_goal is not None else 0.0,
                    "notifications": user_state.get("notifications", []),
                    "memory": _serialize_memory(memory),
                })
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error saving chat state for {uid}: {fs_err}\n")
                self._send_json({"status": "error", "error": "Database service unavailable. Could not persist chat updates."}, status=500)
                return

            serializable_trace = []
            for t in result["trace"]:
                serializable_trace.append({
                    "step_number":  t.step_number,
                    "thought":      t.thought,
                    "action":       t.action,
                    "action_input": t.action_input,
                    "observation":  t.observation,
                    "is_final":     t.is_final,
                    "final_answer": t.final_answer
                })

            summary    = json.loads(tools.get_summary())
            status_json = json.loads(tools.check_budget_status())

            self._send_json({
                "status":      "success",
                "response":    result["response"],
                "steps_taken": result["steps_taken"],
                "trace":       serializable_trace,
                "state": {
                    "monthly_budget": tools.monthly_budget,
                    "savings_goal":   tools.savings_goal,
                    "total_spent":    summary.get("total_spent", 0.0),
                    "categories":     summary.get("categories", {}),
                    "expenses":       tools.expenses,
                    "budget_status":  status_json,
                    "budget_plan":    user_state.get("budget_plan", {})
                }
            })
            return

        # --- /api/expense/add ---
        if path == "/api/expense/add":
            item         = str(body.get("item", "")).strip()
            amount       = body.get("amount", 0)
            category     = body.get("category", "general")
            date         = body.get("date", datetime.now().strftime("%d %b %Y"))
            payment_mode = body.get("payment_mode", "Cash")

            if not item:
                self._send_json({"error": "Item name is required"}, status=400)
                return

            try:
                amt_val = float(amount)
                if not math.isfinite(amt_val) or amt_val <= 0:
                    self._send_json({"status": "error", "error": "Expense amount must be a positive finite number."}, status=400)
                    return
            except (ValueError, TypeError):
                self._send_json({"status": "error", "error": "Invalid expense amount."}, status=400)
                return

            try:
                user_state, tools, _, _ = _build_user_context(uid, email=email)
                existing_count = len(tools.expenses)

                result = tools.add_expense(item=item, amount=amt_val, category=category,
                                           date=date, payment_mode=payment_mode)
                result_data = json.loads(result)

                if result_data.get("status") == "success":
                    entry = result_data.get("entry", {})
                    max_id = max([e.get("id", 0) for e in tools.expenses[:existing_count] if isinstance(e.get("id"), int)] + [0]) + 1
                    entry["id"] = max_id
                    tools.expenses[-1]["id"] = max_id
                    result_data["entry"]["id"] = max_id

                    database.save_expense(uid, entry)

                    user_notifs = list(user_state.get("notifications", []))
                    user_notifs.insert(0, {
                        "id":      len(user_notifs) + 1,
                        "type":    "expense",
                        "title":   "Expense Added",
                        "message": f"{item} - \u20b9{amt_val:.0f} added successfully.",
                        "time":    "just now",
                        "read":    False
                    })
                    database.save_user_state(uid, {"notifications": user_notifs[:50]})
                self._send_json(result_data)
                return
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error saving expense for {uid}: {fs_err}\n")
                self._send_json({"status": "error", "error": "Database service unavailable. Could not persist expense."}, status=500)
                return

        # --- /api/expense/delete ---
        if path == "/api/expense/delete":
            expense_id = body.get("id")
            if expense_id is None:
                self._send_json({"error": "Expense ID is required"}, status=400)
                return

            try:
                deleted = database.delete_expense(uid, expense_id)
                if not deleted:
                    self._send_json({"status": "error", "error": f"Expense #{expense_id} not found."}, status=404)
                    return
                self._send_json({"status": "success", "message": f"Expense #{expense_id} deleted successfully."})
                return
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error deleting expense for {uid}: {fs_err}\n")
                self._send_json({"status": "error", "error": "Database service unavailable."}, status=500)
                return

        # --- /api/budget/set ---
        if path == "/api/budget/set":
            amount = body.get("amount")
            if amount is None:
                self._send_json({"error": "Amount is required"}, status=400)
                return
            try:
                budget_val = float(amount)
                if not math.isfinite(budget_val) or budget_val <= 0:
                    self._send_json({"error": "Budget amount must be a positive finite number"}, status=400)
                    return
                _save_preserved_user_state(
                    uid,
                    {"monthly_budget": budget_val},
                    {"monthly_budget": budget_val},
                    email=email,
                )
                self._send_json({"status": "success", "monthly_budget": budget_val,
                                 "message": f"Monthly budget set to \u20b9{budget_val:.2f}"})
            except (ValueError, TypeError):
                self._send_json({"error": "Invalid amount"}, status=400)
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error saving budget for {uid}: {fs_err}\n")
                self._send_json({"error": "Database service unavailable."}, status=500)
            return

        # --- /api/savings/set ---
        if path == "/api/savings/set":
            amount = body.get("amount")
            if amount is None:
                self._send_json({"error": "Amount is required"}, status=400)
                return
            try:
                sav_val = float(amount)
                if not math.isfinite(sav_val) or sav_val < 0:
                    self._send_json({"status": "error", "error": "Savings goal must be a non-negative finite number."}, status=400)
                    return
            except (ValueError, TypeError):
                self._send_json({"status": "error", "error": "Invalid savings goal amount."}, status=400)
                return

            tools = BudgetTools()
            result = json.loads(tools.set_savings_goal(sav_val))
            if result.get("status") == "success":
                try:
                    _save_preserved_user_state(
                        uid,
                        {"savings_goal": tools.savings_goal},
                        {"savings_goal": tools.savings_goal},
                        email=email,
                    )
                except Exception as fs_err:
                    sys.stderr.write(f"[Firestore] Error saving savings goal for {uid}: {fs_err}\n")
                    self._send_json({"status": "error", "error": "Database service unavailable."}, status=500)
                    return
            self._send_json(result)
            return

        # --- /api/budget-plan/set ---
        if path == "/api/budget-plan/set":
            new_plan = body.get("plan", {})
            if not isinstance(new_plan, dict):
                self._send_json({"error": "plan must be an object"}, status=400)
                return
            try:
                parsed_plan = {}
                for k, v in new_plan.items():
                    fv = float(v)
                    if not math.isfinite(fv) or fv < 0:
                        raise ValueError("Invalid allocation")
                    parsed_plan[str(k).strip().lower()] = fv
                user_state = database.get_user_state(uid, email=email)
                updated_plan = dict(user_state.get("budget_plan", {}))
                updated_plan.update(parsed_plan)
                database.save_user_state(uid, {"budget_plan": updated_plan})
                self._send_json({"status": "success", "budget_plan": updated_plan})
            except (ValueError, TypeError):
                self._send_json({"error": "All plan allocations must be non-negative finite numbers"}, status=400)
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error saving budget plan for {uid}: {fs_err}\n")
                self._send_json({"error": "Database service unavailable."}, status=500)
            return

        # --- /api/profile/set ---
        if path == "/api/profile/set":
            updates = body.get("profile", {})
            if not isinstance(updates, dict):
                self._send_json({"error": "profile must be an object"}, status=400)
                return
            try:
                user_state = database.get_user_state(uid, email=email)
                user_profile = dict(user_state.get("profile", {}))
                for k in ALLOWED_PROFILE_FIELDS:
                    if k in updates and updates[k] is not None:
                        user_profile[k] = str(updates[k]).strip()
                database.save_user_state(uid, {"profile": user_profile})
                self._send_json({"status": "success", "profile": user_profile})
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error saving profile for {uid}: {fs_err}\n")
                self._send_json({"error": "Database service unavailable."}, status=500)
            return

        # --- /api/notifications/clear ---
        if path == "/api/notifications/clear":
            try:
                user_state = database.get_user_state(uid, email=email)
                user_notifs = list(user_state.get("notifications", []))
                for n in user_notifs:
                    if isinstance(n, dict):
                        n["read"] = True
                database.save_user_state(uid, {"notifications": user_notifs})
                self._send_json({"status": "success", "message": "All notifications marked as read."})
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error clearing notifications for {uid}: {fs_err}\n")
                self._send_json({"error": "Database service unavailable."}, status=500)
            return

        # --- /api/preferences ---
        if path == "/api/preferences":
            input_prefs = body.get("preferences") if isinstance(body.get("preferences"), dict) else body
            if not isinstance(input_prefs, dict):
                self._send_json({"error": "preferences must be an object"}, status=400)
                return

            try:
                user_state = database.get_user_state(uid, email=email)
                user_prefs = dict(user_state.get("preferences", {}))

                valid_currencies = {"INR", "USD"}
                valid_date_formats = {"DD/MM/YYYY", "YYYY-MM-DD", "MM/DD/YYYY"}

                if "currency" in input_prefs:
                    c_val = str(input_prefs["currency"]).strip().upper()
                    if c_val in valid_currencies:
                        user_prefs["currency"] = c_val

                if "date_format" in input_prefs:
                    df_val = str(input_prefs["date_format"]).strip()
                    if df_val in valid_date_formats:
                        user_prefs["date_format"] = df_val

                if "theme" in input_prefs:
                    t_val = str(input_prefs["theme"]).strip().lower()
                    if t_val in ("dark", "light"):
                        user_prefs["theme"] = t_val.capitalize()

                bool_fields = [
                    "ai_assistant", "voice_assistant", "speech_responses",
                    "react_reasoning", "budget_alerts", "savings_alerts",
                    "expense_alerts", "ai_notifications"
                ]
                for bf in bool_fields:
                    if bf in input_prefs and isinstance(input_prefs[bf], bool):
                        user_prefs[bf] = input_prefs[bf]

                _save_preserved_user_state(
                    uid,
                    {"preferences": user_prefs},
                    {"user_preferences": dict(user_prefs)},
                    email=email,
                    existing_state=user_state,
                )
                self._send_json({"status": "success", "preferences": user_prefs})
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error saving preferences for {uid}: {fs_err}\n")
                self._send_json({"error": "Database service unavailable."}, status=500)
            return

        # --- /api/reset ---
        if path == "/api/reset":
            try:
                database.reset_user_data(uid, email=email)
                self._send_json({"status": "success", "message": "Your financial data and conversational memory have been reset."})
            except Exception as fs_err:
                sys.stderr.write(f"[Firestore] Error resetting data for {uid}: {fs_err}\n")
                self._send_json({"error": "Database service unavailable."}, status=500)
            return

        self.send_error(404, "Endpoint not found")


# ---------------------------------------------------------------------------
# Server entry point
# ---------------------------------------------------------------------------
def run_server(port=PORT):
    server_address = ("", port)
    httpd = ThreadingHTTPServer(server_address, BudgetAgentHTTPRequestHandler)
    httpd.daemon_threads = True
    print("\n==================================================================")
    print(f">> Personal Budget Assistant Web App running at: http://localhost:{port}")
    print(f"   Open your browser and navigate to: http://localhost:{port}")
    print("==================================================================\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nWeb server stopped.")
        httpd.server_close()


if __name__ == "__main__":
    port_to_use = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else PORT
    run_server(port_to_use)
