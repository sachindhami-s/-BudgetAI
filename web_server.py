"""
web_server.py - Ultra-modern Web Application Server for Personal Budget Assistant Agent (Topic T1)
Run directly via: python web_server.py
Zero dependencies required (pure Python standard library).
"""

import json
import os
import sys
import mimetypes
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote

# Import Agent Core
from tools import BudgetTools
from memory import AgentMemory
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

# ---------------------------------------------------------------------------
# Global Agent + Budget State
# ---------------------------------------------------------------------------
tools_instance = BudgetTools()
memory_instance = AgentMemory()
agent_instance = PersonalBudgetAgent(tools=tools_instance, memory=memory_instance)

# Per-category budget allocations  {category_key: budget_amount}
budget_plan: dict = {}

# User profile
profile: dict = {
    "name": "Sachin",
    "role": "Student",
    "email": "sachin@example.com",
    "phone": "+91 98765-43210",
    "dob": "15 Jan 2003",
    "location": "New Delhi, India",
    "member_since": "May 2025",
    "currency": "INR",
    "default_category": "food & dining"
}

# ---------------------------------------------------------------------------
# Session Authentication State (Phase 13B)
# ---------------------------------------------------------------------------
authenticated: bool = False
authenticated_user: dict = None

# Default session preferences
DEFAULT_PREFERENCES: dict = {
    "currency": "INR",
    "date_format": "DD/MM/YYYY",
    "theme": "Dark",
    "ai_assistant": True,
    "voice_assistant": True,
    "speech_responses": True,
    "react_reasoning": True,
    "budget_alerts": True,
    "savings_alerts": True,
    "expense_alerts": True,
    "ai_notifications": True
}

# Current session preferences
preferences: dict = DEFAULT_PREFERENCES.copy()

# Notification feed
notifications: list = [
    {"id": 1, "type": "alert",   "title": "Budget Alert",          "message": "You've spent 82% of your Food & Dining budget.",         "time": "2m ago",  "read": False},
    {"id": 2, "type": "expense", "title": "Expense Added",         "message": "Pizza - \u20b9450 has been added successfully.",           "time": "12m ago", "read": False},
    {"id": 3, "type": "savings", "title": "Savings Reminder",      "message": "Don't forget to save for your goal this month.",          "time": "1h ago",  "read": False},
    {"id": 4, "type": "goal",    "title": "Goal Progress",         "message": "You have completed 50% of your \u20b95,000 savings goal!", "time": "3h ago",  "read": True},
    {"id": 5, "type": "report",  "title": "Monthly Summary Ready", "message": "Your monthly summary is ready to download.",              "time": "5h ago",  "read": True},
    {"id": 6, "type": "tip",     "title": "Tip of the Day",        "message": "Try tracking every expense for smarter saving!",          "time": "7h ago",  "read": True},
    {"id": 7, "type": "alert",   "title": "Budget Alert",          "message": "Transport budget is running low.",                        "time": "1d ago",  "read": True},
    {"id": 8, "type": "system",  "title": "System Update",         "message": "We've updated our terms and privacy policy.",            "time": "2d ago",  "read": True},
]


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


def initialize_sample_data():
    """Pre-load demo expenses, budget, and savings goal matching the dashboard images."""
    global tools_instance, budget_plan

    tools_instance.monthly_budget = 10000.0
    tools_instance.savings_goal = 5000.0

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
        tools_instance.add_expense(**exp)

    budget_plan = {
        "food & dining":    3000,
        "transport":        1500,
        "entertainment":    1000,
        "shopping":         1500,
        "bills & utilities":2000,
        "others":           1000,
    }


# Boot sample data
initialize_sample_data()


# ---------------------------------------------------------------------------
# HTTP Request Handler
# ---------------------------------------------------------------------------
class BudgetAgentHTTPRequestHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        sys.stderr.write(f"[HTTP] {self.command} {self.path} - {args[0]}\n")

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
            if not authenticated:
                self._send_json({
                    "status": "success",
                    "authenticated": False
                })
            else:
                user_info = authenticated_user if authenticated_user else {
                    "name": profile.get("name", "Sachin"),
                    "role": profile.get("role", "Student"),
                    "email": profile.get("email", ""),
                    "phone": profile.get("phone", "+91 98765-43210"),
                    "location": profile.get("location", "New Delhi, India")
                }
                self._send_json({
                    "status": "success",
                    "authenticated": True,
                    "user": user_info
                })
            return

        # --- Strict Firebase Auth Enforcement for all protected /api/* GET routes ---
        if path.startswith("/api/"):
            auth_user = self._require_authenticated_user()
            if not auth_user:
                return

            # --- /api/auth/me (Phase 15C: Secure Firebase User Identity Bridge) ---
            if path == "/api/auth/me":
                self._send_json({
                    "authenticated": True,
                    "uid": auth_user["uid"],
                    "email": auth_user.get("email", "")
                }, status=200)
                return

            # --- /api/state ---
            if path == "/api/state":
                try:
                    user_expenses = database.get_expenses(auth_user["uid"])
                    tools_instance.expenses = user_expenses
                except Exception as fs_err:
                    sys.stderr.write(f"[Firestore] Error loading state for {auth_user['uid']}: {fs_err}\n")
                    self._send_json({"error": "Database service unavailable."}, status=500)
                    return

                summary_raw = tools_instance.get_summary()
                summary = json.loads(summary_raw)
                status_raw = tools_instance.check_budget_status()
                status_json = json.loads(status_raw)
                mem_snapshot = memory_instance.get_context_snapshot()

                state = {
                    "monthly_budget": tools_instance.monthly_budget,
                    "savings_goal":   tools_instance.savings_goal,
                    "total_spent":    summary.get("total_spent", 0.0),
                    "categories":     summary.get("categories", {}),
                    "expenses":       tools_instance.expenses,
                    "budget_status":  status_json,
                    "memory":         mem_snapshot,
                    "registered_tools": [t["name"] for t in tools_instance.get_tool_definitions()]
                }
                self._send_json(state)
                return

            # --- /api/budget-plan ---
            if path == "/api/budget-plan":
                self._send_json({"status": "success", "budget_plan": budget_plan})
                return

            # --- /api/profile ---
            if path == "/api/profile":
                self._send_json({"status": "success", "profile": profile})
                return

            # --- /api/notifications ---
            if path == "/api/notifications":
                self._send_json({"status": "success", "notifications": notifications})
                return

            # --- /api/preferences ---
            if path == "/api/preferences":
                self._send_json({"status": "success", "preferences": preferences})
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
        global tools_instance, memory_instance, agent_instance, budget_plan, profile, notifications, preferences, authenticated, authenticated_user

        parsed = urlparse(self.path)
        path = parsed.path
        content_length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"

        try:
            body = json.loads(raw_body)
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
            authenticated = False
            authenticated_user = None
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

        # --- /api/chat ---
        if path == "/api/chat":
            user_message = body.get("message", "").strip()
            if not user_message:
                self._send_json({"error": "Empty message"}, status=400)
                return

            result = agent_instance.run(user_message)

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

            summary    = json.loads(tools_instance.get_summary())
            status_json = json.loads(tools_instance.check_budget_status())

            self._send_json({
                "status":      "success",
                "response":    result["response"],
                "steps_taken": result["steps_taken"],
                "trace":       serializable_trace,
                "state": {
                    "monthly_budget": tools_instance.monthly_budget,
                    "savings_goal":   tools_instance.savings_goal,
                    "total_spent":    summary.get("total_spent", 0.0),
                    "categories":     summary.get("categories", {}),
                    "expenses":       tools_instance.expenses,
                    "budget_status":  status_json
                }
            })
            return

        # --- /api/expense/add ---
        if path == "/api/expense/add":
            item         = body.get("item", "").strip()
            amount       = body.get("amount", 0)
            category     = body.get("category", "general")
            date         = body.get("date", datetime.now().strftime("%d %b %Y"))
            payment_mode = body.get("payment_mode", "Cash")

            if not item:
                self._send_json({"error": "Item name is required"}, status=400)
                return

            uid = auth_user["uid"]
            try:
                current_expenses = database.get_expenses(uid)
                tools_instance.expenses = current_expenses

                result = tools_instance.add_expense(item=item, amount=amount, category=category,
                                                    date=date, payment_mode=payment_mode)
                result_data = json.loads(result)

                if result_data.get("status") == "success":
                    entry = result_data.get("entry", {})
                    max_id = max([e.get("id", 0) for e in current_expenses if isinstance(e.get("id"), int)] + [0]) + 1
                    entry["id"] = max_id
                    tools_instance.expenses[-1]["id"] = max_id
                    result_data["entry"]["id"] = max_id

                    database.save_expense(uid, entry)

                    notifications.insert(0, {
                        "id":      len(notifications) + 1,
                        "type":    "expense",
                        "title":   "Expense Added",
                        "message": f"{item} - \u20b9{float(amount):.0f} added successfully.",
                        "time":    "just now",
                        "read":    False
                    })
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

            uid = auth_user["uid"]
            try:
                deleted = database.delete_expense(uid, expense_id)
                if not deleted:
                    self._send_json({"status": "error", "error": f"Expense #{expense_id} not found."}, status=404)
                    return
                tools_instance.expenses = [e for e in tools_instance.expenses if str(e.get("id")) != str(expense_id)]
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
                tools_instance.monthly_budget = float(amount)
                self._send_json({"status": "success", "monthly_budget": tools_instance.monthly_budget,
                                 "message": f"Monthly budget set to \u20b9{tools_instance.monthly_budget:.2f}"})
            except (ValueError, TypeError):
                self._send_json({"error": "Invalid amount"}, status=400)
            return

        # --- /api/savings/set ---
        if path == "/api/savings/set":
            amount = body.get("amount")
            if amount is None:
                self._send_json({"error": "Amount is required"}, status=400)
                return
            result = json.loads(tools_instance.set_savings_goal(amount))
            self._send_json(result)
            return

        # --- /api/budget-plan/set ---
        if path == "/api/budget-plan/set":
            new_plan = body.get("plan", {})
            if not isinstance(new_plan, dict):
                self._send_json({"error": "plan must be an object"}, status=400)
                return
            budget_plan.update({k.lower(): float(v) for k, v in new_plan.items()})
            self._send_json({"status": "success", "budget_plan": budget_plan})
            return

        # --- /api/profile/set ---
        if path == "/api/profile/set":
            updates = body.get("profile", {})
            if not isinstance(updates, dict):
                self._send_json({"error": "profile must be an object"}, status=400)
                return
            profile.update(updates)
            if authenticated and authenticated_user:
                for k in ("name", "role", "email", "phone", "location"):
                    if k in profile:
                        authenticated_user[k] = profile[k]
            self._send_json({"status": "success", "profile": profile})
            return

        # --- /api/notifications/clear ---
        if path == "/api/notifications/clear":
            for n in notifications:
                n["read"] = True
            self._send_json({"status": "success", "message": "All notifications marked as read."})
            return

        # --- /api/preferences ---
        if path == "/api/preferences":
            input_prefs = body.get("preferences") if isinstance(body.get("preferences"), dict) else body
            if not isinstance(input_prefs, dict):
                self._send_json({"error": "preferences must be an object"}, status=400)
                return

            valid_currencies = {"INR", "USD"}
            valid_date_formats = {"DD/MM/YYYY", "YYYY-MM-DD", "MM/DD/YYYY"}

            if "currency" in input_prefs:
                c_val = str(input_prefs["currency"]).strip().upper()
                if c_val in valid_currencies:
                    preferences["currency"] = c_val

            if "date_format" in input_prefs:
                df_val = str(input_prefs["date_format"]).strip()
                if df_val in valid_date_formats:
                    preferences["date_format"] = df_val

            if "theme" in input_prefs:
                t_val = str(input_prefs["theme"]).strip()
                if t_val.lower() == "dark":
                    preferences["theme"] = "Dark"

            bool_fields = [
                "ai_assistant", "voice_assistant", "speech_responses",
                "react_reasoning", "budget_alerts", "savings_alerts",
                "expense_alerts", "ai_notifications"
            ]
            for bf in bool_fields:
                if bf in input_prefs and isinstance(input_prefs[bf], bool):
                    preferences[bf] = input_prefs[bf]

            self._send_json({"status": "success", "preferences": preferences})
            return

        # --- /api/reset ---
        if path == "/api/reset":
            tools_instance  = BudgetTools()
            memory_instance = AgentMemory()
            agent_instance  = PersonalBudgetAgent(tools=tools_instance, memory=memory_instance)
            budget_plan.clear()
            preferences = DEFAULT_PREFERENCES.copy()
            initialize_sample_data()
            self._send_json({"status": "success", "message": "Agent and ledger reset to sample data."})
            return

        self.send_error(404, "Endpoint not found")


# ---------------------------------------------------------------------------
# Server entry point
# ---------------------------------------------------------------------------
def run_server(port=PORT):
    server_address = ("", port)
    httpd = HTTPServer(server_address, BudgetAgentHTTPRequestHandler)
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
