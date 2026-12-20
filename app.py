"""
app.py - Interactive Streamlit Web UI for Personal Budget Assistant Agent
Run via: streamlit run app.py
"""

import streamlit as st
import json
import pandas as pd
from tools import BudgetTools
from memory import AgentMemory
from agent import PersonalBudgetAgent

st.set_page_config(
    page_title="Personal Budget Assistant Agent (T1)",
    page_icon="💰",
    layout="wide"
)

# Custom CSS for styling
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1E88E5;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #616161;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background: #F8F9FA;
        border-radius: 10px;
        padding: 1rem;
        border-left: 5px solid #1E88E5;
    }
    .trace-box {
        background: #F1F3F4;
        border-radius: 8px;
        padding: 10px;
        font-family: monospace;
        font-size: 0.9rem;
    }
</style>
""", unsafe_allow_html=True)

# Initialize Session State
if "tools" not in st.session_state:
    st.session_state.tools = BudgetTools()
if "memory" not in st.session_state:
    st.session_state.memory = AgentMemory()
if "agent" not in st.session_state:
    st.session_state.agent = PersonalBudgetAgent(
        tools=st.session_state.tools,
        memory=st.session_state.memory
    )
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

tools = st.session_state.tools
memory = st.session_state.memory
agent = st.session_state.agent

# Header
st.markdown('<div class="main-header">💰 Personal Budget Assistant Agent</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">CSE476 CA1 Project 1 (Topic T1) | Plan-Act ReAct Loop • Multi-Turn Memory • Financial Tools</div>', unsafe_allow_html=True)

# Sidebar: Live Metrics & Financial State
with st.sidebar:
    st.header("📊 Financial Status")
    
    # Calculate status
    budget = tools.monthly_budget if tools.monthly_budget is not None else 0.0
    summary = json.loads(tools.get_summary())
    total_spent = summary.get("total_spent", 0.0)
    savings = tools.savings_goal
    remaining = budget - total_spent if tools.monthly_budget is not None else 0.0
    discretionary = remaining - savings if tools.monthly_budget is not None else 0.0
    
    col1, col2 = st.columns(2)
    col1.metric("Monthly Budget", f"${budget:.2f}")
    col2.metric("Savings Goal", f"${savings:.2f}")
    
    col3, col4 = st.columns(2)
    col3.metric("Total Spent", f"${total_spent:.2f}")
    col4.metric("Discretionary", f"${discretionary:.2f}")
    
    # Overspending & Status alerts
    if tools.monthly_budget is not None:
        status_data = json.loads(tools.check_budget_status())
        if status_data.get("is_overbudget"):
            st.error("🚨 Total Budget Exceeded!")
        elif status_data.get("is_savings_threatened"):
            st.warning("⚠️ Spending cutting into savings goal!")
        else:
            st.success("✅ Budget Healthy")
            
        if status_data.get("category_warnings"):
            for w in status_data["category_warnings"]:
                st.warning(f"⚠️ {w}")

    st.markdown("---")
    st.subheader("📚 Expense Ledger")
    if tools.expenses:
        df = pd.DataFrame(tools.expenses)
        st.dataframe(df[["id", "item", "amount", "category"]], hide_index=True, use_container_width=True)
    else:
        st.info("No expenses logged yet.")

    st.markdown("---")
    if st.button("🔄 Reset Agent State", use_container_width=True):
        st.session_state.tools = BudgetTools()
        st.session_state.memory = AgentMemory()
        st.session_state.agent = PersonalBudgetAgent(
            tools=st.session_state.tools,
            memory=st.session_state.memory
        )
        st.session_state.chat_history = []
        st.rerun()

# Main Layout: Chat Interface
st.subheader("💬 Chat with Budget Agent")

# Quick Demo Prompts
st.markdown("**Quick Prompts:**")
demo_cols = st.columns(3)
sample_query = None

if demo_cols[0].button("📝 Log $45 Book & $20 Pizza"):
    sample_query = "I bought a $45 textbook for my course and spent $20 on pizza for lunch. Log them and give me a summary."
if demo_cols[1].button("✈️ Can I afford a $200 trip? ($500 Budget)"):
    sample_query = "My monthly budget is $500. Can I afford a $200 weekend trip?"
if demo_cols[2].button("🎯 Set $250 Savings & $200 Headphone"):
    sample_query = "Set my savings goal to $250. Can I now afford a $200 gaming headphone?"

# Display past messages
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if "trace" in msg and msg["trace"]:
            with st.expander(f"🔍 View Multi-Step ReAct Trace ({len(msg['trace'])} steps)"):
                for t in msg["trace"]:
                    st.markdown(f"**[Step {t.step_number}]**")
                    st.markdown(f"- **Thought**: `{t.thought}`")
                    if t.action:
                        st.markdown(f"- **Action**: `{t.action}` with `{json.dumps(t.action_input)}`")
                        st.markdown(f"- **Observation**: `{t.observation}`")
                    if t.is_final:
                        st.markdown(f"- **Decision Made**: ✅ Completed")

# Handle user input
user_input = st.chat_input("Ask a question, log expenses, or check budget status...")
prompt_to_run = sample_query or user_input

if prompt_to_run:
    # Add user message
    st.session_state.chat_history.append({"role": "user", "content": prompt_to_run})
    with st.chat_message("user"):
        st.markdown(prompt_to_run)
    
    # Run Agent
    with st.chat_message("assistant"):
        with st.spinner("Agent planning and executing tool calls..."):
            result = agent.run(prompt_to_run)
        
        st.markdown(result["response"])
        with st.expander(f"🔍 View Multi-Step ReAct Trace ({len(result['trace'])} steps)", expanded=False):
            for t in result["trace"]:
                st.markdown(f"**[Step {t.step_number}]**")
                st.markdown(f"- **Thought**: `{t.thought}`")
                if t.action:
                    st.markdown(f"- **Action**: `{t.action}` with `{json.dumps(t.action_input)}`")
                    st.markdown(f"- **Observation**: `{t.observation}`")
                if t.is_final:
                    st.markdown(f"- **Decision**: Final arithmetic synthesis completed.")

        st.session_state.chat_history.append({
            "role": "assistant",
            "content": result["response"],
            "trace": result["trace"]
        })
    st.rerun()
