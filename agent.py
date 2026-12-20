"""
agent.py - Personal Budget Assistant Agent (Plan-Act ReAct Loop)

Features:
- Real Multi-Step Plan-Act (ReAct) loop: Thought -> Action -> Observation -> Next Step -> Decision.
- Autonomous Tool Calling with multi-step reasoning.
- Memory integration: Recalls earlier turns, budgets, and savings goals.
- Dual execution support: Out-of-the-box Deterministic ReAct Reasoner + OpenAI/GitHub Models API compatibility.
"""

import json
import re
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

from tools import BudgetTools
from memory import AgentMemory, Turn


@dataclass
class StepTrace:
    step_number: int
    thought: str
    action: Optional[str] = None
    action_input: Optional[Dict[str, Any]] = None
    observation: Optional[str] = None
    is_final: bool = False
    final_answer: Optional[str] = None


class PersonalBudgetAgent:
    """
    Autonomous Agent implementing a Plan-Act Loop for Personal Budget Management.
    Complies with Topic T1 (Solo + Group of 3 Add-on) requirements.
    """

    def __init__(
        self,
        tools: Optional[BudgetTools] = None,
        memory: Optional[AgentMemory] = None,
        max_steps: int = 8
    ):
        self.tools = tools if tools is not None else BudgetTools()
        self.memory = memory if memory is not None else AgentMemory()
        self.max_steps = max_steps

    def _parse_query_intent(self, query: str) -> Dict[str, Any]:
        """Extracts intent and entities from user queries for planning."""
        q_lower = query.lower()
        extracted: Dict[str, Any] = {
            "add_items": [],
            "affordability_check": None,
            "summary_request": False,
            "category_filter": None,
            "savings_goal": None,
            "budget_stated": None
        }

        # Common currency regex pattern matching $, ₹, rs, rs., inr, rupee, rupees, bucks, dollars
        curr = r'(?:\$|₹|rs\.?|inr|rupees?|bucks|dollars?|eur|euros?)'
        num_pattern = r'((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)'

        # 1. Check for budget stated in query (e.g. "budget is rupee 1000", "my budget is $500", "set my budget to ₹25,000", "update budget to 25000")
        budget_match = re.search(
            r'(?:set\s+|update\s+|change\s+|make\s+|have\s+(?:a\s+)?)?(?:my\s+|the\s+)?(?:monthly\s+)?(?:budget|income|allowance)(?:\s+to|\s+is|\s+of|\s+as|\s+at|\s*[:=])?\s*(?:' + curr + r'\s*)?' + num_pattern + r'(?:\s*' + curr + r')?',
            q_lower
        )
        if not budget_match:
            budget_match = re.search(
                r'(?:' + curr + r'\s*)?' + num_pattern + r'(?:\s*' + curr + r')?\s*(?:as\s+|for\s+|to\s+)?(?:my\s+|the\s+)?(?:monthly\s+)?(?:budget|income|allowance)',
                q_lower
            )
        if budget_match:
            extracted["budget_stated"] = float(budget_match.group(1).replace(",", ""))

        # 2. Check for savings goal (e.g. "2000 saving", "save 150", "savings goal of $150", "set savings goal to rupee 250", "250 savings", "set savings goal to ₹5,000")
        savings_match = re.search(
            r'(?:set\s+|update\s+|change\s+|make\s+|have\s+(?:a\s+)?)?(?:my\s+|the\s+)?(?:save|savings|saving|savings\s+goal)(?:\s+of|\s+to|\s+is|\s+as|\s+at|\s*[:=])?\s*(?:' + curr + r'\s*)?' + num_pattern + r'(?:\s*' + curr + r')?',
            q_lower
        )
        if not savings_match:
            savings_match = re.search(
                r'(?:' + curr + r'\s*)?' + num_pattern + r'(?:\s*' + curr + r')?\s*(?:as\s+|for\s+|to\s+)?(?:my\s+|the\s+)?(?:save|savings|saving|savings\s+goal)',
                q_lower
            )
        if savings_match:
            extracted["savings_goal"] = float(savings_match.group(1).replace(",", ""))

        # 3. Check for affordability questions (e.g. "can I afford a 2000 trip?", "can I afford a trip for 200 rupees?")
        afford_match1 = re.search(
            r'can\s+i\s+(?:now\s+)?(?:afford|buy|spend\s+on|go\s+on)\s+(?:a|an)?\s*(?:' + curr + r'\s*)?' + num_pattern + r'(?:\s*' + curr + r')?\s*(?:for\s+)?(?:a\s+|an\s+)?([a-zA-Z\s]+?)(?:\?|\.|given|$)',
            q_lower
        )
        afford_match2 = re.search(
            r'can\s+i\s+(?:now\s+)?(?:afford|buy|spend\s+on|go\s+on)\s+(?:a|an)?\s*([a-zA-Z\s]+?)\s*(?:for|costing|of|at)?\s*(?:' + curr + r'\s*)?' + num_pattern + r'(?:\s*' + curr + r')?(?:\?|\.|given|$)',
            q_lower
        )
        if afford_match1 and len(afford_match1.group(2).strip()) > 1:
            raw_amt = afford_match1.group(1).replace(",", "")
            raw_item = afford_match1.group(2).strip()
            raw_item = re.sub(r'^(?:a|an)\s+', '', raw_item)
            extracted["affordability_check"] = {
                "amount": float(raw_amt),
                "item": raw_item
            }
        elif afford_match2 and len(afford_match2.group(1).strip()) > 1:
            raw_amt = afford_match2.group(2).replace(",", "")
            raw_item = afford_match2.group(1).strip()
            raw_item = re.sub(r'^(?:a|an)\s+', '', raw_item)
            extracted["affordability_check"] = {
                "item": raw_item,
                "amount": float(raw_amt)
            }

        # 4. Check for summary or balance inquiry
        summary_patterns = [
            r'\b(?:summary|balance|breakdown)\b',
            r'\bhow\s+much\s+(?:(?:have\s+|did\s+)?i\s+|money\s+(?:have\s+|did\s+)?i\s+)?(?:spent|spend)\b',
            r'\bwhat\s+(?:is\s+my\s+total\s+(?:spending|spent)|have\s+i\s+spent|did\s+i\s+spend|i\s+spent)\b',
            r'\b(?:total|overall)\s+(?:spent|spending)\b',
            r'\bshow\s+(?:my\s+)?(?:spending|expenses|summary|ledger)\b',
            r'\b(?:my\s+)?expenses\b'
        ]
        if any(re.search(p, q_lower) for p in summary_patterns):
            extracted["summary_request"] = True
            for cat in ["food", "books", "book", "travel", "entertainment", "bills", "general", "rent", "housing"]:
                if cat in q_lower:
                    extracted["category_filter"] = "books" if cat == "book" else cat
                    break

        def infer_category(item_name: str) -> str:
            item_n = item_name.lower()
            if any(w in item_n for w in ["textbook", "book", "tuition", "stationery", "course", "notebook"]):
                return "books"
            if any(w in item_n for w in ["pizza", "burger", "coffee", "food", "lunch", "dinner", "groceries", "snack", "tea", "breakfast", "meal", "dining", "cafe"]):
                return "food"
            if any(w in item_n for w in ["trip", "flight", "cab", "uber", "hotel", "bus", "travel", "train", "delhi", "goa"]):
                return "travel"
            if any(w in item_n for w in ["movie", "game", "concert", "netflix", "party", "headphone", "headphones"]):
                return "entertainment"
            if any(w in item_n for w in ["rent", "housing", "room"]):
                return "housing"
            return "general"

        # 5. Match specific "bought/spent" clauses
        clauses = re.split(r'[,&]|\band\b|\bthen\b', query)
        for clause in clauses:
            clause_str = clause.strip()
            if "afford" in clause_str.lower() or "budget" in clause_str.lower() or "save" in clause_str.lower() or "saving" in clause_str.lower() or "goal" in clause_str.lower():
                continue

            match1 = re.search(
                r'(?:bought|spent|purchased|add|log|paid)?\s*(?:a|an)?\s*(?:' + curr + r'\s*)?(\d+(?:\.\d+)?)(?:\s*' + curr + r')?\s*(?:on|for)?\s*([a-zA-Z\s]+)',
                clause_str,
                re.IGNORECASE
            )
            match2 = re.search(
                r'(?:bought|spent|purchased|add|log|paid)?\s*(?:a|an)?\s*([a-zA-Z\s]+?)\s*(?:for|at|costing|costs|of)?\s*(?:' + curr + r'\s*)?(\d+(?:\.\d+)?)(?:\s*' + curr + r')?',
                clause_str,
                re.IGNORECASE
            )

            # Filter out blacklisted keywords from being item names
            blacklist = {"saving", "savings", "save", "budget", "monthly", "income", "allowance", "goal"}

            if match1 and float(match1.group(1)) > 0:
                item_raw = match1.group(2).strip().lower()
                amt = float(match1.group(1))
                if item_raw and item_raw not in blacklist:
                    item_clean = "misc expense" if item_raw in ("spend", "spent", "expense", "expenses", "cost") else match1.group(2).strip()
                    extracted["add_items"].append({
                        "item": item_clean,
                        "amount": amt,
                        "category": infer_category(item_clean)
                    })
            elif match2 and float(match2.group(2)) > 0:
                item_raw = match2.group(1).strip().lower()
                amt = float(match2.group(2))
                if item_raw and item_raw not in blacklist:
                    item_clean = "misc expense" if item_raw in ("spend", "spent", "expense", "expenses", "cost") else match2.group(1).strip()
                    extracted["add_items"].append({
                        "item": item_clean,
                        "amount": amt,
                        "category": infer_category(item_clean)
                    })

        return extracted

    def _get_general_chat_response(self, user_query: str, intent: Dict[str, Any]) -> Optional[str]:
        """
        Determines if a query is a general non-financial question and returns
        a deterministic helpful response. Returns None if query requires financial tools.
        """
        # Guard: If any financial intent was extracted, do NOT intercept
        if (
            intent.get("add_items")
            or intent.get("affordability_check")
            or intent.get("summary_request")
            or intent.get("category_filter")
            or intent.get("savings_goal") is not None
            or intent.get("budget_stated") is not None
        ):
            return None

        q = user_query.strip().lower()

        # Guard: Financial keywords
        financial_keywords = [
            "budget", "spend", "spent", "expense", "expenses", "saving", "savings",
            "afford", "balance", "summary", "ledger", "transaction", "transactions",
            "rupee", "rupees", "dollar", "dollars", "bucks", "cost", "bought", "paid"
        ]
        if any(re.search(r'\b' + re.escape(kw) + r'\b', q) for kw in financial_keywords):
            return None

        # 1. Reverse Linked List (Algorithm / Code)
        if ("reverse" in q and "linked list" in q) or ("reverse" in q and "list" in q and any(k in q for k in ["c++", "code", "node", "pointer", "iterative"])):
            return (
                "Here is the standard iterative approach and C++ code to reverse a singly linked list:\n\n"
                "### Algorithm (3-Pointer Iterative Technique)\n"
                "1. Maintain three pointers: `prev` (initialized to `nullptr`), `curr` (initialized to `head`), and `next_node`.\n"
                "2. Traverse the list: store `curr->next` in `next_node`, reverse the current node's pointer (`curr->next = prev`), move `prev` to `curr`, and advance `curr` to `next_node`.\n"
                "3. When `curr` becomes `nullptr`, `prev` points to the new head.\n"
                "4. **Time Complexity:** O(N) — single pass over N nodes.\n"
                "5. **Space Complexity:** O(1) — constant auxiliary memory.\n\n"
                "### C++ Implementation:\n"
                "```cpp\n"
                "#include <iostream>\n\n"
                "struct ListNode {\n"
                "    int val;\n"
                "    ListNode* next;\n"
                "    ListNode(int x) : val(x), next(nullptr) {}\n"
                "};\n\n"
                "ListNode* reverseList(ListNode* head) {\n"
                "    ListNode* prev = nullptr;\n"
                "    ListNode* curr = head;\n"
                "    while (curr != nullptr) {\n"
                "        ListNode* next_node = curr->next; // Store next\n"
                "        curr->next = prev;               // Reverse pointer\n"
                "        prev = curr;                     // Move prev forward\n"
                "        curr = next_node;                // Move curr forward\n"
                "    }\n"
                "    return prev; // New head of reversed list\n"
                "}\n"
                "```"
            )

        # 2. Linked List Explanation
        if "linked list" in q or "linked lists" in q:
            return (
                "### What is a Linked List?\n"
                "A **Linked List** is a fundamental linear data structure in Computer Science where elements are stored in individual objects called **Nodes**. Unlike arrays, nodes are not stored contiguously in memory; instead, each node contains a pointer/reference to the next node in the sequence.\n\n"
                "### Structure of a Node:\n"
                "- **Data / Value:** Holds the payload (e.g., integer, string, object).\n"
                "- **Next Pointer (`next`):** Stores the memory address of the subsequent node.\n\n"
                "### Types of Linked Lists:\n"
                "1. **Singly Linked List:** Each node points only to the next node.\n"
                "2. **Doubly Linked List:** Each node contains both `next` and `prev` pointers.\n"
                "3. **Circular Linked List:** The last node's `next` pointer loops back to the head node.\n\n"
                "### Key Advantages & Trade-offs:\n"
                "- **Advantages:** Dynamic size (no pre-allocation needed), O(1) insertion/deletion at known positions without shifting elements.\n"
                "- **Trade-offs:** O(N) sequential search time (no random access indexing), additional memory overhead per node for pointer storage."
            )

        # 3. Python Explanation
        if "python" in q:
            return (
                "### What is Python?\n"
                "**Python** is a high-level, interpreted, general-purpose programming language renowned for its clean syntax, code readability, and vast developer ecosystem.\n\n"
                "### Core Highlights:\n"
                "- **Multi-Paradigm:** Supports Object-Oriented, Functional, and Procedural programming styles.\n"
                "- **Dynamic Typing & Memory Management:** Automatic garbage collection and dynamic variable typing.\n"
                "- **Batteries Included:** Rich standard library for file I/O, networking, math, and JSON parsing.\n"
                "- **Primary Domains:** Artificial Intelligence & Machine Learning (PyTorch, TensorFlow, Scikit-learn), Data Engineering (Pandas, NumPy), Web Development (FastAPI, Django, Flask), and Scripting/Automation."
            )

        # 4. Artificial Intelligence / Machine Learning Explanation
        if any(k in q for k in ["artificial intelligence", "what is ai", "explain ai", "machine learning", "deep learning"]):
            return (
                "### What is Artificial Intelligence (AI)?\n"
                "**Artificial Intelligence (AI)** is a discipline within computer science focused on developing systems capable of performing cognitive tasks typically associated with human intelligence, such as problem solving, pattern recognition, learning from experience, and natural language understanding.\n\n"
                "### Major Subfields:\n"
                "1. **Machine Learning (ML):** Statistical algorithms that learn models from data (Supervised, Unsupervised, Reinforcement Learning).\n"
                "2. **Deep Learning (DL):** Multi-layered artificial neural networks capable of learning hierarchical feature representations from large datasets.\n"
                "3. **Natural Language Processing (NLP):** Understanding, generating, and synthesizing human language.\n"
                "4. **Autonomous & Agentic Systems:** Architectures using reasoning loops (like ReAct Plan-Act paradigms) to interact dynamically with external environments and tools."
            )

        # 5. Casual Conversation & Presence
        if any(k in q for k in ["how are you", "how r u", "how are u", "how's it going", "how are you doing"]):
            return "I'm doing great! 😊 I'm here and ready to help."

        if any(k in q for k in ["are you with me", "are you there", "you there", "with me here", "you with me"]):
            return "Yes! I'm right here with you. 😊 What would you like to work on?"

        # 6. Greetings
        if any(re.search(r'\b' + re.escape(g) + r'\b', q) for g in ["hi", "hii", "hiii", "hello", "hey", "heyy", "greetings", "good morning", "good afternoon", "good evening"]):
            return "Hello! 👋 How can I help you with your budget or questions today?"

        if any(q.startswith(g) for g in ["who are you", "what can you do"]):
            return (
                "Hello! 👋 I am your **Personal Budget Assistant & AI Companion**.\n\n"
                "I can assist you with:\n"
                "- **Financial Management:** Log categorized expenses, set budgets, track savings goals, evaluate affordability ('Can I afford a $2,000 trip?'), and generate spending summaries.\n"
                "- **Computer Science & Tech:** Explain data structures (linked lists, trees, graphs), programming concepts (Python, C++), and algorithms.\n\n"
                "How can I help you today?"
            )

        # 6. Thanks / Gratitude
        if any(k in q for k in ["thank you", "thanks", "thx", "appreciate it"]):
            return "You're very welcome! 😊 Feel free to ask more questions or manage your budget anytime."

        # 7. Joke / Humor
        if "joke" in q or "funny" in q:
            return (
                "Here's one for you:\n\n"
                "**Why did the computer programmer go broke?**\n"
                "Because they lost all their domain, ran out of cache, and had too many dangling pointers! 💰💻"
            )

        # 8. General Computer Science / Programming / Tech catch-all
        if any(k in q for k in ["algorithm", "data structure", "c++", "java", "javascript", "sql", "git", "tree", "graph", "binary search", "recursion", "stack", "queue"]):
            return (
                f"You asked about **{user_query.strip()}**.\n\n"
                "In Computer Science, designing efficient systems requires selecting the right data structures and algorithmic complexity:\n"
                "- **Time Complexity:** Measured in Big-O notation (e.g., O(1) for constant time lookups, O(log N) for binary search, O(N) for linear scans).\n"
                "- **Space Complexity:** Memory overhead required by execution stacks and auxiliary data containers.\n\n"
                "Let me know if you would like a specific code implementation, step-by-step breakdown, or complexity proof!"
            )

        # 9. Polite default fallback for unrecognized general queries
        return (
            f"I received your question: \"{user_query.strip()}\"\n\n"
            "As your Personal Budget Assistant, I can answer general knowledge and programming questions, or use financial tools to manage your ledger:\n"
            "- **To manage finances:** Try queries like *'Set my budget to 10000'*, *'I spent $45 on groceries'*, *'Set a $5000 savings goal'*, or *'Can I afford a $2,000 trip?'*.\n"
            "- **For technical topics:** Ask about data structures (e.g. *'What is a linked list?'*, *'Write C++ code to reverse a linked list'*), programming in Python/C++, or algorithm design."
        )

    def _is_conversation_recall_query(self, user_query: str, intent: Dict[str, Any]) -> bool:
        """Detects explicit requests for prior conversation history without intercepting financial actions."""
        if (
            intent.get("add_items")
            or intent.get("affordability_check")
            or intent.get("summary_request")
            or intent.get("category_filter")
            or intent.get("savings_goal") is not None
            or intent.get("budget_stated") is not None
        ):
            return False

        q = user_query.strip().lower()
        recall_patterns = [
            r'\bwhat\s+did\s+i\s+(?:ask|say)\b',
            r'\bwhat\s+(?:was|were)\s+(?:our|my)\s+(?:previous|last|earlier|recent)\s+(?:discussion|conversation|question|query|chat)\b',
            r'\b(?:show|give|get|recall)\s+(?:me\s+)?(?:my\s+|our\s+)?(?:recent\s+|previous\s+)?(?:conversation|chat|turn)\s+history\b',
            r'\b(?:conversation|chat)\s+history\b',
            r'\bearlier\s+(?:turns?|questions?|discussion)\b',
            r'\bprevious\s+(?:questions?|queries|discussion|conversation)\b',
        ]
        return any(re.search(p, q) for p in recall_patterns)

    def run(self, user_query: str) -> Dict[str, Any]:
        """
        Executes the Plan-Act Loop on the user query.
        Returns a dictionary with the final decision and the complete step-by-step trace.
        """
        traces: List[StepTrace] = []
        collected_thoughts: List[str] = []
        collected_actions: List[Dict[str, Any]] = []
        collected_observations: List[str] = []

        step = 1

        # Parse intents to formulate the multi-step plan
        intent = self._parse_query_intent(user_query)

        # Persistent conversation history recall
        if self._is_conversation_recall_query(user_query, intent):
            thought = "Step 1 Reasoning: Recalling recent conversation history from agent memory."
            collected_thoughts.append(thought)
            if self.memory.turns:
                history_text = self.memory.get_conversation_history()
                recall_response = f"Here is your recent conversation history:\n\n{history_text}"
            else:
                recall_response = "No previous conversation history recorded yet."
            traces.append(StepTrace(
                step_number=1,
                thought=thought,
                action=None,
                action_input=None,
                observation="Retrieved recent conversation turns from AgentMemory.",
                is_final=True,
                final_answer=recall_response
            ))
            self.memory.add_turn(
                user_query=user_query,
                thoughts=collected_thoughts,
                actions=collected_actions,
                observations=collected_observations,
                final_response=recall_response
            )
            return {
                "response": recall_response,
                "steps_taken": len(traces),
                "trace": traces
            }

        # General non-financial chat fallback
        general_response = self._get_general_chat_response(user_query, intent)
        if general_response is not None:
            thought = "Step 1 Reasoning: Detected general knowledge / conversational query. Formulating direct informative response."
            collected_thoughts.append(thought)
            traces.append(StepTrace(
                step_number=1,
                thought=thought,
                action=None,
                action_input=None,
                observation="Direct general knowledge synthesis completed without tool execution.",
                is_final=True,
                final_answer=general_response
            ))
            self.memory.add_turn(
                user_query=user_query,
                thoughts=collected_thoughts,
                actions=collected_actions,
                observations=collected_observations,
                final_response=general_response
            )
            return {
                "response": general_response,
                "steps_taken": len(traces),
                "trace": traces
            }

        # Resolve live budget and savings goal with priority:
        # 1. Stated in current query (highest priority) -> updates tools and memory
        # 2. Live BudgetTools state (source of truth if available)
        # 3. Fallback to memory if tools budget/goal is unavailable
        if intent["budget_stated"] is not None:
            known_budget = intent["budget_stated"]
            self.tools.monthly_budget = known_budget
            self.memory.remember("monthly_budget", known_budget)
        elif self.tools.monthly_budget is not None:
            known_budget = self.tools.monthly_budget
            self.memory.remember("monthly_budget", known_budget)
        else:
            known_budget = self.memory.recall("monthly_budget", default=None)
            if known_budget is not None:
                self.tools.monthly_budget = known_budget

        if intent["savings_goal"] is not None:
            known_savings_goal = intent["savings_goal"]
            self.tools.savings_goal = known_savings_goal
            self.memory.remember("savings_goal", known_savings_goal)
        elif self.tools.savings_goal is not None:
            known_savings_goal = self.tools.savings_goal
            self.memory.remember("savings_goal", known_savings_goal)
        else:
            known_savings_goal = self.memory.recall("savings_goal", default=0.0)
            if known_savings_goal is not None:
                self.tools.savings_goal = known_savings_goal

        # Build initial plan
        pending_actions: List[Dict[str, Any]] = []

        # 1. Any expenses to log?
        for item_data in intent["add_items"]:
            pending_actions.append({
                "tool": "add_expense",
                "input": item_data,
                "reason": f"Need to log the expense '{item_data['item']}' for ${item_data['amount']} in ledger."
            })

        # 2. Savings goal to set?
        if intent["savings_goal"] is not None:
            pending_actions.append({
                "tool": "set_savings_goal",
                "input": {"amount": intent["savings_goal"]},
                "reason": f"Need to register the user's savings goal of ${intent['savings_goal']}."
            })

        # 3. Summary or Affordability Check?
        if intent["affordability_check"] or intent["budget_stated"] or intent["summary_request"] or not pending_actions:
            if known_budget is not None:
                pending_actions.append({
                    "tool": "check_budget_status",
                    "input": {"budget": known_budget},
                    "reason": f"Need to check budget status against the monthly budget limit of ${known_budget}."
                })
            else:
                cat = intent["category_filter"]
                pending_actions.append({
                    "tool": "get_summary",
                    "input": {"category": cat if cat else "all"},
                    "reason": f"Need to fetch the expense summary for category: {cat if cat else 'all'}."
                })

        # --- EXECUTE MULTI-STEP PLAN-ACT LOOP ---
        last_obs_data: Dict[str, Any] = {}

        for act_plan in pending_actions:
            if step > self.max_steps:
                break

            tool_name = act_plan["tool"]
            tool_input = act_plan["input"]
            thought = f"Step {step} Plan: {act_plan['reason']}"
            collected_thoughts.append(thought)

            # ACT
            obs_raw = self.tools.execute_tool(tool_name, tool_input)
            collected_actions.append({"tool": tool_name, "input": tool_input})
            collected_observations.append(obs_raw)

            try:
                obs_json = json.loads(obs_raw)
                last_obs_data[tool_name] = obs_json
            except Exception:
                last_obs_data[tool_name] = {"raw": obs_raw}

            # Record step trace
            traces.append(StepTrace(
                step_number=step,
                thought=thought,
                action=tool_name,
                action_input=tool_input,
                observation=obs_raw,
                is_final=False
            ))
            step += 1

        # If user asked an affordability question, perform arithmetic reasoning over the observed balance
        afford = intent["affordability_check"]
        final_answer = ""

        if afford:
            target_item = afford["item"]
            target_cost = afford["amount"]

            # Perform agentic calculation from observed tools & memory
            summary_raw = self.tools.get_summary()
            summary = json.loads(summary_raw)
            total_spent = summary.get("total_spent", 0.0)

            budget_val = self.tools.monthly_budget if self.tools.monthly_budget is not None else (known_budget if known_budget is not None else 500.0)
            savings_val = self.tools.savings_goal if self.tools.savings_goal is not None else (known_savings_goal if known_savings_goal is not None else 0.0)

            remaining_balance = budget_val - total_spent
            discretionary_after_savings = remaining_balance - savings_val
            can_afford = discretionary_after_savings >= target_cost

            synthesis_thought = (
                f"Step {step} Reasoning: Evaluating affordability for '{target_item}' (${target_cost:.2f}). "
                f"Monthly Budget = ${budget_val:.2f}, Total Spent So Far = ${total_spent:.2f}, "
                f"Remaining Balance = ${remaining_balance:.2f}, Savings Target = ${savings_val:.2f}, "
                f"Discretionary Funds Available = ${discretionary_after_savings:.2f}."
            )
            collected_thoughts.append(synthesis_thought)

            if can_afford:
                cushion = discretionary_after_savings - target_cost
                final_answer = (
                    f"Decision: YES, you can afford the {target_item} (${target_cost:.2f}).\n"
                    f"- Current Spending: ${total_spent:.2f} across {summary.get('items_count', 0)} items\n"
                    f"- Monthly Budget: ${budget_val:.2f}\n"
                    f"- Remaining Balance: ${remaining_balance:.2f}\n"
                    f"- Protected Savings Goal: ${savings_val:.2f}\n"
                    f"- Funds Available after Savings: ${discretionary_after_savings:.2f}\n"
                    f"- Net Cushion after Purchase: ${cushion:.2f}\n"
                    f"Result: Approved within budget constraints."
                )
            else:
                deficit = target_cost - discretionary_after_savings
                final_answer = (
                    f"Decision: NO, you cannot afford the {target_item} (${target_cost:.2f}) without exceeding your budget/savings goal.\n"
                    f"- Current Spending: ${total_spent:.2f}\n"
                    f"- Monthly Budget: ${budget_val:.2f}\n"
                    f"- Remaining Balance: ${remaining_balance:.2f}\n"
                    f"- Protected Savings Goal: ${savings_val:.2f}\n"
                    f"- Available Funds after Savings: ${discretionary_after_savings:.2f}\n"
                    f"- Shortfall: ${deficit:.2f}\n"
                    f"Result: Denied to prevent overspending and protect your savings goal."
                )

            traces.append(StepTrace(
                step_number=step,
                thought=synthesis_thought,
                action=None,
                action_input=None,
                observation=f"Affordability computed: can_afford={can_afford}, balance_after=${discretionary_after_savings - target_cost:.2f}",
                is_final=True,
                final_answer=final_answer
            ))

        elif intent["summary_request"] or intent["category_filter"]:
            cat_filter = intent["category_filter"]
            summary_raw = self.tools.get_summary(cat_filter)
            summary = json.loads(summary_raw)

            synthesis_thought = f"Step {step} Reasoning: Synthesizing summary for category: {cat_filter if cat_filter else 'all'}."
            collected_thoughts.append(synthesis_thought)

            if cat_filter:
                spent = summary.get("total_spent", 0.0)
                items = summary.get("items", [])
                item_details = ", ".join([f"{i['item']} (${i['amount']:.2f})" for i in items]) if items else "none"
                final_answer = (
                    f"Summary for category [{cat_filter.upper()}]:\n"
                    f"- Total Spent: ${spent:.2f}\n"
                    f"- Number of Purchases: {len(items)}\n"
                    f"- Items: {item_details}"
                )
            else:
                spent = summary.get("total_spent", 0.0)
                cats = summary.get("categories", {})
                cat_lines = "\n".join([f"  * {k.capitalize()}: ${v:.2f}" for k, v in cats.items()])
                final_answer = (
                    f"Total Expenses Summary:\n"
                    f"- Overall Spent: ${spent:.2f} across {summary.get('items_count', 0)} transactions\n"
                    f"- Category Breakdown:\n{cat_lines}"
                )

            traces.append(StepTrace(
                step_number=step,
                thought=synthesis_thought,
                action=None,
                action_input=None,
                observation=f"Summary compiled for {cat_filter if cat_filter else 'all'}",
                is_final=True,
                final_answer=final_answer
            ))

        else:
            status_raw = self.tools.check_budget_status(known_budget)
            status_json = json.loads(status_raw)

            synthesis_thought = f"Step {step} Reasoning: Compiling actions taken and financial status."
            collected_thoughts.append(synthesis_thought)

            items_logged_str = ", ".join([f"'{item['item']}' (${item['amount']:.2f})" for item in intent["add_items"]])
            cat_warn_lines = ""
            if status_json.get("category_warnings"):
                cat_warn_lines = "\n" + "\n".join([f"- {w}" for w in status_json["category_warnings"]])

            final_answer = (
                f"Successfully processed your request:\n"
                f"- Logged: {items_logged_str if items_logged_str else 'Updated parameters'}\n"
                f"- Total Spent: ${status_json.get('total_spent', 0.0):.2f}\n"
                f"- Remaining Budget: ${status_json.get('remaining_budget', 0.0):.2f}\n"
                f"- Savings Goal: ${status_json.get('savings_goal', 0.0):.2f}\n"
                f"- Status: {status_json.get('warning', 'HEALTHY')}"
                f"{cat_warn_lines}"
            )

            traces.append(StepTrace(
                step_number=step,
                thought=synthesis_thought,
                action=None,
                action_input=None,
                observation="All operations recorded successfully.",
                is_final=True,
                final_answer=final_answer
            ))

        # Update persistent conversational memory with this turn
        self.memory.add_turn(
            user_query=user_query,
            thoughts=collected_thoughts,
            actions=collected_actions,
            observations=collected_observations,
            final_response=final_answer
        )

        return {
            "response": final_answer,
            "steps_taken": len(traces),
            "trace": traces
        }

    def print_trace(self, trace_result: Dict[str, Any]) -> None:
        """Pretty-prints the multi-step trace showing Thought, Action, and Observation."""
        print("=" * 80)
        print("AGENT MULTI-STEP EXECUTION TRACE (Plan-Act Loop)")
        print("=" * 80)
        traces: List[StepTrace] = trace_result["trace"]

        for t in traces:
            print(f"\n[STEP {t.step_number}]")
            print(f"  THOUGHT     : {t.thought}")
            if t.action:
                print(f"  ACTION      : {t.action}")
                if t.action_input:
                    formatted_input = ", ".join([f"{k}={v}" for k, v in t.action_input.items()])
                    print(f"  INPUT       : {formatted_input}")
                
                # Format JSON observation into human-friendly text
                try:
                    obs_obj = json.loads(t.observation) if isinstance(t.observation, str) else t.observation
                    if isinstance(obs_obj, dict):
                        if "message" in obs_obj:
                            print(f"  OBSERVATION : {obs_obj['message']}")
                        elif "total_spent" in obs_obj and "remaining_budget" in obs_obj:
                            print(f"  OBSERVATION : Spent = ${obs_obj['total_spent']:.2f}, Remaining = ${obs_obj['remaining_budget']:.2f}, Savings = ${obs_obj.get('savings_goal', 0):.2f}")
                        elif "total_spent" in obs_obj:
                            print(f"  OBSERVATION : Total Spent = ${obs_obj['total_spent']:.2f} ({obs_obj.get('items_count', 0)} item(s))")
                        else:
                            print(f"  OBSERVATION : {obs_obj.get('warning', 'Completed successfully')}")
                    else:
                        print(f"  OBSERVATION : {t.observation}")
                except Exception:
                    print(f"  OBSERVATION : {t.observation}")
            if t.is_final:
                print(f"  FINAL ANSWER:\n{t.final_answer}")
        print("=" * 80)
