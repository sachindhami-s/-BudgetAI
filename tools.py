"""
tools.py - Core Financial Tools for Personal Budget Assistant (Topic T1)

Implements:
1. add_expense(item, amount, category): Logs an expense into the ledger.
2. get_summary(category): Retrieves category totals or overall budget summary.
3. set_savings_goal(amount): Sets the user's monthly savings target (Group of 3 Add-on).
4. check_budget_status(budget): Evaluates spending vs budget and flags overspent categories.
5. delete_expense(expense_id): Removes an expense from the ledger by its ID.
"""

import json
from datetime import datetime
from typing import Dict, Any, List, Optional


class BudgetTools:
    """Encapsulates budget management tools and maintains the ledger state."""

    def __init__(self):
        self.expenses: List[Dict[str, Any]] = []
        self.savings_goal: float = 0.0
        self.monthly_budget: Optional[float] = None

    def add_expense(
        self,
        item: str,
        amount: float,
        category: str = "general",
        date: Optional[str] = None,
        payment_mode: str = "Cash"
    ) -> str:
        """
        Logs an expense item with its cost and category.

        Args:
            item: Name/description of the expense (e.g., 'textbook', 'pizza').
            amount: Cost of the item (must be positive).
            category: Category of expense (e.g., 'food & dining', 'transport', 'entertainment').
            date: Optional date string (e.g., '25 May 2025'). Defaults to today.
            payment_mode: Payment method (e.g., 'UPI', 'Cash', 'Card'). Defaults to 'Cash'.

        Returns:
            JSON string confirming the logged expense and updated category total.
        """
        try:
            amt = float(amount)
            if amt <= 0:
                return json.dumps({"status": "error", "message": "Expense amount must be greater than zero."})
        except (ValueError, TypeError):
            return json.dumps({"status": "error", "message": f"Invalid amount '{amount}'. Must be a valid number."})

        clean_item = str(item).strip()
        clean_category = str(category).strip().lower() if category else "general"
        expense_date = date if date else datetime.now().strftime("%d %b %Y")
        clean_payment = str(payment_mode).strip() if payment_mode else "Cash"

        expense_entry = {
            "id": len(self.expenses) + 1,
            "item": clean_item,
            "amount": amt,
            "category": clean_category,
            "date": expense_date,
            "payment_mode": clean_payment
        }
        self.expenses.append(expense_entry)

        cat_total = sum(e["amount"] for e in self.expenses if e["category"] == clean_category)
        overall_total = sum(e["amount"] for e in self.expenses)

        return json.dumps({
            "status": "success",
            "message": f"Logged expense: '{clean_item}' for ₹{amt:.2f} under [{clean_category}].",
            "entry": expense_entry,
            "category_total": round(cat_total, 2),
            "total_expenses": round(overall_total, 2)
        })

    def delete_expense(self, expense_id: int) -> str:
        """
        Removes an expense from the ledger by its ID.

        Args:
            expense_id: The numeric ID of the expense to delete.

        Returns:
            JSON string confirming deletion or reporting an error.
        """
        original_len = len(self.expenses)
        self.expenses = [e for e in self.expenses if e["id"] != int(expense_id)]
        if len(self.expenses) < original_len:
            return json.dumps({"status": "success", "message": f"Expense #{expense_id} deleted successfully."})
        return json.dumps({"status": "error", "message": f"Expense #{expense_id} not found."})

    def get_summary(self, category: Optional[str] = None) -> str:
        """
        Retrieves total expenses, optionally filtered by a specific category.

        Args:
            category: (Optional) Category to filter by. If None or 'all', returns summary across all categories.

        Returns:
            JSON string containing spent amount, category breakdowns, and list of items.
        """
        if not self.expenses:
            return json.dumps({
                "status": "success",
                "total_spent": 0.0,
                "categories": {},
                "items_count": 0,
                "items": [],
                "message": "No expenses logged yet."
            })

        if category and category.lower() not in ("all", "none", "", "null"):
            target_cat = category.strip().lower()
            matching = [e for e in self.expenses if e["category"] == target_cat]
            total_spent = sum(e["amount"] for e in matching)
            return json.dumps({
                "status": "success",
                "filter_category": target_cat,
                "total_spent": round(total_spent, 2),
                "items_count": len(matching),
                "items": matching
            })

        category_breakdown: Dict[str, float] = {}
        for e in self.expenses:
            cat = e["category"]
            category_breakdown[cat] = round(category_breakdown.get(cat, 0.0) + e["amount"], 2)

        total_spent = round(sum(e["amount"] for e in self.expenses), 2)
        return json.dumps({
            "status": "success",
            "total_spent": total_spent,
            "categories": category_breakdown,
            "items_count": len(self.expenses),
            "items": self.expenses
        })

    def set_savings_goal(self, amount: float) -> str:
        """
        Sets or updates the user's target monthly savings goal.

        Args:
            amount: Target savings amount.

        Returns:
            JSON string confirming the savings goal.
        """
        try:
            amt = float(amount)
            if amt < 0:
                return json.dumps({"status": "error", "message": "Savings goal cannot be negative."})
            self.savings_goal = amt
            return json.dumps({
                "status": "success",
                "savings_goal": round(self.savings_goal, 2),
                "message": f"Monthly savings goal successfully set to ₹{self.savings_goal:.2f}."
            })
        except (ValueError, TypeError):
            return json.dumps({"status": "error", "message": f"Invalid savings goal amount: '{amount}'."})

    def check_budget_status(self, budget: Optional[float] = None) -> str:
        """
        Compares total spending against a given or pre-set monthly budget and checks savings goal safety.

        Args:
            budget: Monthly budget limit. If None, uses existing budget if set.

        Returns:
            JSON string with remaining balance, savings goal safety, and overspending warnings.
        """
        if budget is not None:
            try:
                self.monthly_budget = float(budget)
            except (ValueError, TypeError):
                return json.dumps({"status": "error", "message": f"Invalid budget amount: '{budget}'."})

        if self.monthly_budget is None:
            return json.dumps({
                "status": "warning",
                "message": "No monthly budget specified. Please provide a budget amount to check status."
            })

        total_spent = sum(e["amount"] for e in self.expenses)
        remaining = self.monthly_budget - total_spent
        safe_to_spend = remaining - self.savings_goal

        category_breakdown: Dict[str, float] = {}
        for e in self.expenses:
            cat = e["category"]
            category_breakdown[cat] = category_breakdown.get(cat, 0.0) + e["amount"]

        # Check for category overspending (flag any category exceeding 35% of total budget)
        category_warnings = []
        for cat, amt in category_breakdown.items():
            if amt > (self.monthly_budget * 0.35):
                pct = (amt / self.monthly_budget) * 100
                category_warnings.append(
                    f"Category [{cat.upper()}] is overspent/heavy at ₹{amt:.2f} ({pct:.1f}% of total budget)."
                )

        is_overbudget = remaining < 0
        is_savings_threatened = remaining < self.savings_goal

        warning_status = "HEALTHY: Within safe budget limits."
        if is_overbudget:
            warning_status = "CRITICAL: Total monthly budget exceeded!"
        elif is_savings_threatened:
            warning_status = "WARNING: Spending cuts into target savings goal."
        elif category_warnings:
            warning_status = f"WARNING: Category overspending detected in {len(category_warnings)} category(s)."

        return json.dumps({
            "status": "success",
            "monthly_budget": round(self.monthly_budget, 2),
            "total_spent": round(total_spent, 2),
            "remaining_budget": round(remaining, 2),
            "savings_goal": round(self.savings_goal, 2),
            "discretionary_funds_after_savings": round(safe_to_spend, 2),
            "is_overbudget": is_overbudget,
            "is_savings_threatened": is_savings_threatened,
            "heavy_categories": [cat for cat, amt in category_breakdown.items() if amt > (self.monthly_budget * 0.35)],
            "category_warnings": category_warnings,
            "warning": warning_status
        })

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Returns tool schema definitions for the agent."""
        return [
            {
                "name": "add_expense",
                "description": "Log an expense with item name, cost, and optional category (e.g. food & dining, transport, entertainment).",
                "parameters": {
                    "item": {"type": "string", "description": "Name or description of the expense item."},
                    "amount": {"type": "number", "description": "Cost in rupees."},
                    "category": {"type": "string", "description": "Expense category (e.g. food & dining, transport, entertainment, shopping, bills & utilities, general)."}
                }
            },
            {
                "name": "get_summary",
                "description": "Get total expenses and breakdown by category, or filter by a specific category.",
                "parameters": {
                    "category": {"type": "string", "description": "Optional category to filter by (or 'all')."}
                }
            },
            {
                "name": "set_savings_goal",
                "description": "Set the user's desired monthly savings target amount.",
                "parameters": {
                    "amount": {"type": "number", "description": "Target monthly savings amount."}
                }
            },
            {
                "name": "check_budget_status",
                "description": "Check current spending against a monthly budget, remaining balance, and savings goal safety.",
                "parameters": {
                    "budget": {"type": "number", "description": "User's monthly budget limit."}
                }
            }
        ]

    def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """Executes a tool by name with provided arguments."""
        if tool_name == "add_expense":
            return self.add_expense(
                item=arguments.get("item", "unnamed item"),
                amount=arguments.get("amount", 0.0),
                category=arguments.get("category", "general")
            )
        elif tool_name == "get_summary":
            return self.get_summary(category=arguments.get("category"))
        elif tool_name == "set_savings_goal":
            return self.set_savings_goal(amount=arguments.get("amount", 0.0))
        elif tool_name == "check_budget_status":
            return self.check_budget_status(budget=arguments.get("budget"))
        else:
            return json.dumps({"status": "error", "message": f"Unknown tool '{tool_name}'."})