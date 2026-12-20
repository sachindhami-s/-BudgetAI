"""
database.py - Firestore Database Connection Layer

Initializes the Firebase Admin SDK using the local service account key
and exposes a reusable Firestore client interface.
"""

import copy
import os
from datetime import datetime
from typing import List, Dict, Any, Optional
import firebase_admin
from firebase_admin import credentials
from firebase_admin import firestore

# Path relative to database.py to ensure portability across working directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICE_ACCOUNT_PATH = os.path.join(BASE_DIR, "firebase", "serviceAccountKey_NEW.json")

_db = None

DEFAULT_USER_PREFERENCES: Dict[str, Any] = {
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
    "ai_notifications": True,
}


def _validate_uid(uid: str) -> str:
    """Validates a Firebase UID before using it in Firestore document paths."""
    clean_uid = str(uid).strip() if uid is not None else ""
    if not clean_uid or "/" in clean_uid:
        raise ValueError("Invalid Firebase UID.")
    return clean_uid


def default_user_state(email: str = "") -> Dict[str, Any]:
    """Returns clean, isolated default financial state for a real user account."""
    return {
        "monthly_budget": None,
        "savings_goal": 0.0,
        "budget_plan": {},
        "profile": {
            "name": "",
            "role": "Personal",
            "email": str(email or "").strip(),
            "phone": "",
            "dob": "",
            "location": "",
            "member_since": datetime.now().strftime("%b %Y"),
            "currency": "INR",
            "default_category": "food & dining",
        },
        "preferences": copy.deepcopy(DEFAULT_USER_PREFERENCES),
        "notifications": [],
        "memory": {
            "turns": [],
            "context": {
                "monthly_budget": None,
                "savings_goal": 0.0,
                "user_preferences": {},
            },
        },
    }


def _initialize_firebase():
    """Initializes Firebase Admin SDK safely if not already initialized."""
    try:
        firebase_admin.get_app()
    except ValueError:
        if not os.path.exists(SERVICE_ACCOUNT_PATH):
            raise FileNotFoundError(f"Service account key not found at: {SERVICE_ACCOUNT_PATH}")
        cred = credentials.Certificate(SERVICE_ACCOUNT_PATH)
        firebase_admin.initialize_app(cred)


def get_firestore_client():
    """
    Returns the Firestore client instance.
    Handles repeated imports safely so Firebase is not initialized multiple times.
    """
    global _db
    _initialize_firebase()
    if _db is None:
        _db = firestore.client()
    return _db


def save_expense(uid: str, expense: Dict[str, Any]) -> Dict[str, Any]:
    """
    Saves an expense document to Cloud Firestore under:
    users/{firebase_uid}/expenses/{expense_id}
    """
    clean_uid = _validate_uid(uid)

    db = get_firestore_client()
    expenses_ref = db.collection("users").document(clean_uid).collection("expenses")

    exp_id = expense.get("id")
    if exp_id is not None:
        exp_id_str = str(exp_id).strip()
        if not exp_id_str or "/" in exp_id_str:
            raise ValueError("Invalid expense ID.")
        doc_ref = expenses_ref.document(exp_id_str)
    else:
        doc_ref = expenses_ref.document()
        exp_id = doc_ref.id

    now_iso = datetime.now().isoformat()
    doc_data = {
        "item": str(expense.get("item", "")).strip(),
        "amount": float(expense.get("amount", 0.0)),
        "category": str(expense.get("category", "general")).strip().lower(),
        "date": str(expense.get("date", datetime.now().strftime("%d %b %Y"))),
        "payment_mode": str(expense.get("payment_mode", "Cash")).strip(),
        "created_at": str(expense.get("created_at") or now_iso),
    }
    doc_ref.set(doc_data)

    return {
        "id": int(exp_id) if str(exp_id).isdigit() else exp_id,
        **doc_data
    }


def get_expenses(uid: str) -> List[Dict[str, Any]]:
    """
    Retrieves all expenses for the specified user from Cloud Firestore:
    users/{firebase_uid}/expenses
    """
    if not uid:
        return []
    clean_uid = _validate_uid(uid)

    db = get_firestore_client()
    expenses_ref = db.collection("users").document(clean_uid).collection("expenses")
    docs = expenses_ref.stream()

    expenses = []
    for doc in docs:
        data = doc.to_dict() or {}
        doc_id = doc.id
        exp_id = int(doc_id) if doc_id.isdigit() else doc_id
        entry = {
            "id": exp_id,
            "item": data.get("item", ""),
            "amount": float(data.get("amount", 0.0)),
            "category": data.get("category", "general"),
            "date": data.get("date", ""),
            "payment_mode": data.get("payment_mode", "Cash"),
            "created_at": data.get("created_at", "")
        }
        expenses.append(entry)

    expenses.sort(key=lambda x: str(x.get("created_at", str(x.get("id", "")))))
    return expenses


def delete_expense(uid: str, expense_id: Any) -> bool:
    """
    Deletes an expense document from Cloud Firestore for the authenticated user:
    users/{firebase_uid}/expenses/{expense_id}
    Returns True if deleted, False if not found or unauthorized.
    """
    if not uid or expense_id is None:
        return False
    clean_uid = _validate_uid(uid)
    exp_id_str = str(expense_id).strip()
    if not exp_id_str or "/" in exp_id_str:
        return False

    db = get_firestore_client()
    expenses_ref = db.collection("users").document(clean_uid).collection("expenses")

    doc_ref = expenses_ref.document(exp_id_str)
    doc = doc_ref.get()
    if doc.exists:
        doc_ref.delete()
        return True

    alt_id = str(int(exp_id_str)) if exp_id_str.isdigit() else None
    if alt_id and alt_id != exp_id_str:
        doc_ref = expenses_ref.document(alt_id)
        if doc_ref.get().exists:
            doc_ref.delete()
            return True

    return False


def get_user_state(uid: str, email: str = "") -> Dict[str, Any]:
    """
    Retrieves user-specific financial metadata from Cloud Firestore under:
    users/{firebase_uid}
    Returns clean defaults for fields not yet configured by the user.
    """
    clean_uid = _validate_uid(uid)
    state = default_user_state(email=email)

    db = get_firestore_client()
    doc = db.collection("users").document(clean_uid).get()
    data = (doc.to_dict() or {}) if doc.exists else {}

    if "monthly_budget" in data:
        mb = data.get("monthly_budget")
        state["monthly_budget"] = float(mb) if mb is not None else None
    if "savings_goal" in data and data.get("savings_goal") is not None:
        state["savings_goal"] = float(data.get("savings_goal"))
    if isinstance(data.get("budget_plan"), dict):
        state["budget_plan"] = {
            str(k).lower(): float(v) for k, v in data["budget_plan"].items()
        }
    if isinstance(data.get("profile"), dict):
        state["profile"].update(data["profile"])
    if email and not state["profile"].get("email"):
        state["profile"]["email"] = str(email).strip()
    if isinstance(data.get("preferences"), dict):
        state["preferences"].update(data["preferences"])
    if isinstance(data.get("notifications"), list):
        state["notifications"] = list(data["notifications"])[:50]
    if isinstance(data.get("memory"), dict):
        mem = data["memory"]
        if isinstance(mem.get("turns"), list):
            state["memory"]["turns"] = list(mem["turns"])[-50:]
        if isinstance(mem.get("context"), dict):
            state["memory"]["context"].update(mem["context"])

    return state


def save_user_state(uid: str, updates: Dict[str, Any]) -> None:
    """
    Persists partial or full user-specific financial state under:
    users/{firebase_uid}
    """
    clean_uid = _validate_uid(uid)
    payload = copy.deepcopy(updates)
    if "notifications" in payload and isinstance(payload["notifications"], list):
        payload["notifications"] = payload["notifications"][:50]
    if "memory" in payload and isinstance(payload["memory"], dict):
        turns = payload["memory"].get("turns")
        if isinstance(turns, list):
            payload["memory"]["turns"] = turns[-50:]
    payload["updated_at"] = datetime.now().isoformat()

    db = get_firestore_client()
    db.collection("users").document(clean_uid).set(payload, merge=True)


def reset_user_data(uid: str, email: str = "") -> Dict[str, Any]:
    """
    Resets only the specified authenticated user's Firestore expenses and state
    back to clean, empty defaults (without injecting sample data).
    """
    clean_uid = _validate_uid(uid)
    db = get_firestore_client()
    user_ref = db.collection("users").document(clean_uid)

    for doc in user_ref.collection("expenses").stream():
        doc.reference.delete()

    clean_state = default_user_state(email=email)
    user_ref.set({**clean_state, "updated_at": datetime.now().isoformat()})
    return clean_state


def test_firestore_connection() -> bool:
    """
    Performs a harmless Firestore operation that confirms the client can
    communicate with the project without creating any application data.
    Does not create any collections or documents.
    """
    try:
        db = get_firestore_client()
        collections = list(db.collections())
        print(f"[Firestore] Connection successful. Accessible collections count: {len(collections)}")
        return True
    except Exception as err:
        print(f"[Firestore] Connection failed: {err}")
        return False


def test_firestore_expense_crud() -> bool:
    """Tests saving, retrieving, and deleting a test expense document in Firestore."""
    test_uid = "test_verification_user_123"
    test_exp = {
        "item": "Test Validation Item",
        "amount": 120.0,
        "category": "test",
        "date": "07 Sep 2026",
        "payment_mode": "UPI"
    }
    try:
        saved = save_expense(test_uid, test_exp)
        exp_id = saved["id"]
        fetched = get_expenses(test_uid)
        assert any(str(e.get("id")) == str(exp_id) for e in fetched), "Saved expense not found in get_expenses"
        deleted = delete_expense(test_uid, exp_id)
        assert deleted, "Failed to delete test expense"
        print("[Firestore] Expense CRUD test passed successfully.")
        return True
    except Exception as e:
        print(f"[Firestore] Expense CRUD test failed: {e}")
        return False


if __name__ == "__main__":
    print("Testing Firestore database connection...")
    success = test_firestore_connection()
    if success:
        print("Testing Firestore expense CRUD operations...")
        crud_success = test_firestore_expense_crud()
        if crud_success:
            print("All Firestore database tests completed successfully.")
        else:
            print("Firestore CRUD test failed.")
    else:
        print("Firestore test failed.")
