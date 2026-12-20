"""
memory.py - Conversational & Financial State Memory for Personal Budget Assistant

Maintains:
1. Turn-by-turn conversation logs (user input, thoughts, tool actions, observations, replies).
2. Semantic context key-value store (monthly budgets, savings goals, user constraints).
3. Retrieval mechanisms allowing the agent to recall earlier turns in the conversation.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
import json


@dataclass
class Turn:
    turn_id: int
    user_query: str
    thoughts: List[str] = field(default_factory=list)
    actions: List[Dict[str, Any]] = field(default_factory=list)
    observations: List[str] = field(default_factory=list)
    final_response: str = ""


class AgentMemory:
    """Manages conversational history and semantic context across multiple turns."""

    def __init__(self):
        self.turns: List[Turn] = []
        self.context: Dict[str, Any] = {
            "monthly_budget": None,
            "savings_goal": 0.0,
            "user_preferences": {}
        }

    def add_turn(
        self,
        user_query: str,
        thoughts: List[str],
        actions: List[Dict[str, Any]],
        observations: List[str],
        final_response: str
    ) -> Turn:
        next_turn_id = max((int(t.turn_id) for t in self.turns if t.turn_id is not None), default=0) + 1
        turn = Turn(
            turn_id=next_turn_id,
            user_query=user_query,
            thoughts=thoughts,
            actions=actions,
            observations=observations,
            final_response=final_response
        )
        self.turns.append(turn)
        return turn

    def remember(self, key: str, value: Any) -> None:
        """Stores a key-value fact into persistent memory."""
        self.context[key] = value

    def recall(self, key: str, default: Any = None) -> Any:
        """Retrieves a fact from persistent memory."""
        return self.context.get(key, default)

    def get_conversation_history(self, last_n: int = 5) -> str:
        """Formats recent conversation turns for context injection into the planner."""
        if not self.turns:
            return "No previous conversation history."

        recent = self.turns[-last_n:]
        lines = []
        for t in recent:
            lines.append(f"Turn {t.turn_id}:")
            lines.append(f"  User: {t.user_query}")
            lines.append(f"  Agent Decision: {t.final_response}")
            if t.actions:
                tools_called = ", ".join([a.get('tool', 'unknown') for a in t.actions])
                lines.append(f"  Tools Used: {tools_called}")
        return "\n".join(lines)

    def get_context_snapshot(self) -> Dict[str, Any]:
        """Returns full memory context snapshot."""
        return {
            "total_turns": len(self.turns),
            "context_variables": self.context,
            "history_summary": [
                {
                    "turn_id": t.turn_id,
                    "query": t.user_query,
                    "tools_called": len(t.actions),
                    "response": t.final_response
                }
                for t in self.turns
            ]
        }