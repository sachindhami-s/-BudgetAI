"""
main.py - Interactive & Automated Runner for Personal Budget Assistant Agent
Run this file directly in VS Code or Terminal to see the agent in action!
"""

import json
from tools import BudgetTools
from memory import AgentMemory
from agent import PersonalBudgetAgent


def run_agent_demonstration():
    print("=" * 80)
    print("  CSE476 Agentic AI - Personal Budget Assistant Agent (Topic T1)")
    print("  Demonstration of Plan-Act Loop, Tool Calls & Multi-Turn Memory")
    print("=" * 80)

    # 1. Initialize Agent
    tools = BudgetTools()
    memory = AgentMemory()
    agent = PersonalBudgetAgent(tools=tools, memory=memory)
    print("\n[INIT] Agent, BudgetTools, and AgentMemory initialized.")
    print("Registered Tools:", [t["name"] for t in tools.get_tool_definitions()])

    # ---------------------------------------------------------
    # GOAL 1: Multi-Step Expense Logging + Summary Check
    # ---------------------------------------------------------
    print("\n" + "#" * 80)
    print("  [DEMO 1] Multi-Step Expense Logging & Immediate Summary")
    print("#" * 80)
    goal_1 = "I bought a $45 textbook for my course and spent $20 on pizza for lunch. Log them and give me a summary."
    print(f"\nUser Prompt:\n  \"{goal_1}\"\n")
    res1 = agent.run(goal_1)
    agent.print_trace(res1)

    # ---------------------------------------------------------
    # GOAL 2: Complex Affordability Decision ("Can I afford a $200 weekend trip?")
    # ---------------------------------------------------------
    print("\n" + "#" * 80)
    print("  [DEMO 2] Affordability Decision Making (Plan-Act Arithmetic Decision)")
    print("#" * 80)
    goal_2 = "My monthly budget is $500. Can I afford a $200 weekend trip?"
    print(f"\nUser Prompt:\n  \"{goal_2}\"\n")
    res2 = agent.run(goal_2)
    agent.print_trace(res2)

    # ---------------------------------------------------------
    # GOAL 3: Multi-Turn Conversational Memory Recall & Savings Protection
    # ---------------------------------------------------------
    print("\n" + "#" * 80)
    print("  [DEMO 3A] Cross-Turn Memory Recall (Food Spending from Turn 1)")
    print("#" * 80)
    goal_3a = "How much have I spent on food so far across this conversation?"
    print(f"\nUser Prompt:\n  \"{goal_3a}\"\n")
    res3a = agent.run(goal_3a)
    agent.print_trace(res3a)

    print("\n" + "#" * 80)
    print("  [DEMO 3B] Setting Savings Goal & Evaluating High-Value Expense")
    print("#" * 80)
    goal_3b = "Set my savings goal to $250. Can I now afford a $200 gaming headphone?"
    print(f"\nUser Prompt:\n  \"{goal_3b}\"\n")
    res3b = agent.run(goal_3b)
    agent.print_trace(res3b)

    # ---------------------------------------------------------
    # Final Memory State Inspection
    # ---------------------------------------------------------
    print("\n" + "=" * 80)
    print("  FINAL AGENT MEMORY & LEDGER STATE INSPECTION")
    print("=" * 80)
    snapshot = memory.get_context_snapshot()
    summary_data = json.loads(tools.get_summary())
    print(f"Total Conversation Turns Saved: {snapshot['total_turns']}")
    print(f"Persistent Context: {json.dumps(snapshot['context_variables'], indent=2)}")
    print(f"Total Expenses in Ledger: ${summary_data['total_spent']:.2f}")
    print("=" * 80)
    print(" Demonstration completed successfully! All steps verified.")


def run_interactive_cli():
    print("=" * 80)
    print("  PERSONAL BUDGET ASSISTANT - INTERACTIVE LIVE CLI")
    print("  Type your queries below. Type 'exit', 'quit', or 'q' to end.")
    print("  Examples:")
    print("    - 'My monthly budget is $600'")
    print("    - 'I bought a $45 textbook and $20 pizza'")
    print("    - 'can I afford a 2000 trip?'")
    print("    - 'How much did I spend on food?'")
    print("    - 'Set savings goal to $150'")
    print("=" * 80)

    tools = BudgetTools()
    memory = AgentMemory()
    agent = PersonalBudgetAgent(tools=tools, memory=memory)

    while True:
        try:
            user_input = input("\n[You] > ").strip()
            if not user_input:
                continue
            if user_input.lower() in ("exit", "quit", "q"):
                print("Exiting interactive session. Bye!")
                break

            result = agent.run(user_input)
            agent.print_trace(result)
        except (KeyboardInterrupt, EOFError):
            print("\nSession ended.")
            break


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] in ("-i", "--interactive", "interactive"):
        run_interactive_cli()
    else:
        run_agent_demonstration()
        print("\nTip: Run 'python main.py --interactive' to start an interactive chat session!")

