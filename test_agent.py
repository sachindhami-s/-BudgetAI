"""
test_agent.py - Unit and Integration Tests for Personal Budget Assistant Agent
Verifies tools, memory persistence, plan-act loops, and affordability decisions.
"""

import unittest
import json
from tools import BudgetTools
from memory import AgentMemory
from agent import PersonalBudgetAgent


class TestPersonalBudgetAssistant(unittest.TestCase):

    def setUp(self):
        self.tools = BudgetTools()
        self.memory = AgentMemory()
        self.agent = PersonalBudgetAgent(tools=self.tools, memory=self.memory)

    def test_tools_add_expense_and_summary(self):
        """Test core tools add_expense and get_summary."""
        res1 = json.loads(self.tools.add_expense("textbook", 45.0, "books"))
        self.assertEqual(res1["status"], "success")
        self.assertEqual(res1["total_expenses"], 45.0)

        res2 = json.loads(self.tools.add_expense("pizza", 20.0, "food"))
        self.assertEqual(res2["status"], "success")
        self.assertEqual(res2["total_expenses"], 65.0)

        # Test summary for specific category
        books_summary = json.loads(self.tools.get_summary("books"))
        self.assertEqual(books_summary["total_spent"], 45.0)
        self.assertEqual(books_summary["items_count"], 1)

        # Test overall summary
        overall = json.loads(self.tools.get_summary())
        self.assertEqual(overall["total_spent"], 65.0)
        self.assertEqual(overall["categories"]["books"], 45.0)
        self.assertEqual(overall["categories"]["food"], 20.0)

    def test_tools_savings_goal_and_budget_check(self):
        """Test group-of-3 add-on: savings goal and budget warnings."""
        self.tools.add_expense("rent", 300.0, "housing")
        self.tools.set_savings_goal(150.0)

        # Budget of 500: spent 300, remaining 200, savings 150 -> safe
        status_safe = json.loads(self.tools.check_budget_status(500.0))
        self.assertEqual(status_safe["remaining_budget"], 200.0)
        self.assertEqual(status_safe["discretionary_funds_after_savings"], 50.0)
        self.assertFalse(status_safe["is_overbudget"])
        self.assertFalse(status_safe["is_savings_threatened"])

        # Add more expenses: cuts into savings
        self.tools.add_expense("party", 80.0, "entertainment")
        status_threatened = json.loads(self.tools.check_budget_status(500.0))
        self.assertEqual(status_threatened["remaining_budget"], 120.0)
        self.assertTrue(status_threatened["is_savings_threatened"])
        self.assertIn("WARNING", status_threatened["warning"])

    def test_memory_turn_history_and_recall(self):
        """Test conversational memory across turns."""
        self.memory.remember("monthly_budget", 600.0)
        self.assertEqual(self.memory.recall("monthly_budget"), 600.0)

        # Add turn
        self.memory.add_turn(
            user_query="Log $50 for groceries",
            thoughts=["Plan to log groceries"],
            actions=[{"tool": "add_expense", "input": {"item": "groceries", "amount": 50.0}}],
            observations=["Logged groceries for $50.00"],
            final_response="Done logging groceries."
        )

        self.assertEqual(len(self.memory.turns), 1)
        history = self.memory.get_conversation_history()
        self.assertIn("groceries", history)
        self.assertIn("add_expense", history)

    def test_agent_multistep_logging_and_summary(self):
        """Verify Agent executes a multi-step plan for logging multiple expenses."""
        query = "I bought a $45 textbook and $20 pizza. Give me the summary."
        result = self.agent.run(query)

        # Must take more than one step
        self.assertGreater(result["steps_taken"], 1)
        self.assertIn("Summary", result["response"])
        self.assertEqual(self.tools.get_summary("books") != "", True)

    def test_agent_affordability_decision_making(self):
        """Verify Agent makes an active decision: 'Can I afford a $200 trip?' with budget & subtractions."""
        # Setup: Log previous expense
        self.tools.add_expense("textbook", 50.0, "books")

        # Query: Budget is 500, user asks if they can afford a 200 trip
        query = "My monthly budget is $500. Can I afford a $200 weekend trip?"
        result = self.agent.run(query)

        self.assertIn("YES", result["response"])
        self.assertIn("200.00", result["response"])
        self.assertGreater(result["steps_taken"], 1)

        # Now add heavy expense: $300 concert
        self.tools.add_expense("concert VIP", 300.0, "entertainment")

        # Now total spent is 350. Remaining is 150. A 200 trip should now be DENIED (NO)
        query2 = "Can I afford a $200 trip now?"
        result2 = self.agent.run(query2)

        self.assertIn("NO", result2["response"])
        self.assertIn("prevent overspending", result2["response"].lower())

    def test_agent_remembers_earlier_turns(self):
        """Verify agent reads back and uses earlier turns in the conversation."""
        # Turn 1: State budget
        self.agent.run("My monthly budget is $800 and set savings goal of $200.")
        self.assertEqual(self.memory.recall("monthly_budget"), 800.0)

        # Turn 2: Log food
        self.agent.run("I spent $60 on dinner and $40 on lunch.")

        # Turn 3: Ask what was spent on food without restating budget
        res3 = self.agent.run("How much did I spend on food so far?")
        self.assertIn("100.00", res3["response"])
        self.assertIn("FOOD", res3["response"])

    def test_agent_rubric_exact_trip_affordability(self):
        """Verify exact prompt from PDF rubric: 'can I afford a 2000 trip?'."""
        self.agent.run("My monthly budget is 1500")
        res_fail = self.agent.run("can I afford a 2000 trip?")
        self.assertIn("NO", res_fail["response"])
        self.assertIn("2000.00", res_fail["response"])

        # With adequate budget
        tools2 = BudgetTools()
        mem2 = AgentMemory()
        agent2 = PersonalBudgetAgent(tools=tools2, memory=mem2)
        agent2.run("My monthly budget is 3000")
        res_pass = agent2.run("can I afford a 2000 trip?")
        self.assertIn("YES", res_pass["response"])
        self.assertIn("2000.00", res_pass["response"])

    def test_currency_phrasings_rupees(self):
        """Verify queries with rupee, rupees, rs, and symbols."""
        res1 = self.agent.run("Monthly budget is rupee 1000")
        self.assertEqual(self.agent.tools.monthly_budget, 1000.0)
        self.assertIn("1000.00", res1["response"])

        res2 = self.agent.run("I spent 150 rupees on dinner")
        self.assertEqual(self.agent.tools.expenses[-1]["amount"], 150.0)

    def test_set_budget_phrasing_and_sync(self):
        """Verify explicit budget commands like 'Set my budget to ₹25,000' update live budget and ReAct state."""
        self.tools.add_expense("rent", 15000.0, "housing")
        self.tools.add_expense("groceries", 4150.0, "food")
        self.assertEqual(sum(e["amount"] for e in self.tools.expenses), 19150.0)

        # 1. Update budget via 'Set my budget to ₹25,000'
        res = self.agent.run("Set my budget to ₹25,000")
        self.assertEqual(self.agent.tools.monthly_budget, 25000.0)
        self.assertEqual(self.memory.recall("monthly_budget"), 25000.0)
        self.assertIn("5850.00", res["response"])

        # 2. Check remaining budget query on next turn
        res2 = self.agent.run("How much budget do I have remaining?")
        self.assertIn("5850.00", res2["response"])

        # 3. Check affordability query using updated budget
        res3 = self.agent.run("Can I afford a ₹3,000 purchase?")
        self.assertIn("YES", res3["response"])
        self.assertIn("25000.00", res3["response"])

    def test_postfix_keywords_budget_and_savings(self):
        """Verify queries like '10000 budget', '200 spend', '2000 saving'."""
        tools = BudgetTools()
        mem = AgentMemory()
        agent = PersonalBudgetAgent(tools=tools, memory=mem)

        # 1. Budget set via '10000 budget'
        agent.run("10000 budget")
        self.assertEqual(tools.monthly_budget, 10000.0)

        # 2. Expense logged via '200 spend'
        agent.run("200 spend")
        self.assertEqual(len(tools.expenses), 1)
        self.assertEqual(tools.expenses[0]["amount"], 200.0)

        # 3. Savings goal set via '2000 saving'
        res3 = agent.run("2000 saving")
        self.assertEqual(tools.savings_goal, 2000.0)
        self.assertEqual(len(tools.expenses), 1) # Must NOT add 'saving' as an expense!
        self.assertIn("2000.00", res3["response"])


if __name__ == "__main__":
    unittest.main()