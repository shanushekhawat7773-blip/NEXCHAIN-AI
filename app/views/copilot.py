"""Page 7: AI Supply Chain Copilot — Safe Grounded Analytical Assistant."""

from __future__ import annotations

import streamlit as st

from app.theme import render_page_header
from src.analytics.copilot import answer_supply_chain_question

QUICK_PROMPTS = [
    "Why are late deliveries increasing?",
    "Which shipping mode performs best?",
    "Which region is losing the most profit?",
    "Which product category has the highest profit margin?",
    "What are the main factors affecting delivery risk?",
    "What demand trends should management prepare for?",
]


def render() -> None:
    render_page_header(
        "AI Supply Chain Copilot",
        "Natural-language analytics assistant grounded strictly in validated SQL views and ML artifacts. Zero arbitrary SQL execution.",
    )

    if "copilot_history" not in st.session_state:
        st.session_state["copilot_history"] = []

    st.markdown("**Quick Executive Questions:**")
    btn_cols = st.columns(3)
    queued_prompt = None
    for idx, prompt in enumerate(QUICK_PROMPTS):
        if btn_cols[idx % 3].button(prompt, use_container_width=True, key=f"qp_{idx}"):
            queued_prompt = prompt

    user_input = st.chat_input("Ask about delivery delays, shipping modes, regions, categories, margins, SHAP risk drivers, or demand...")
    question = queued_prompt or user_input

    if question:
        with st.spinner("Querying verified analytical layer..."):
            resp = answer_supply_chain_question(question)
        st.session_state["copilot_history"].append(resp)

    if not st.session_state["copilot_history"]:
        st.markdown(
            """
            <div class="nx-callout">
                Select any quick question above or type your own business question below.
                Every answer cites the exact SQL views or ML artifacts queried and works locally without requiring an external LLM API key
                (optionally enhanced if <code>OPENAI_API_KEY</code> is set in <code>.env</code>).
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    for item in reversed(st.session_state["copilot_history"]):
        with st.chat_message("user"):
            st.write(item["question"])
        with st.chat_message("assistant"):
            st.markdown(item["answer"])
            meta_line = f"**Source:** {item['source']}"
            if item.get("views_queried"):
                meta_line += f" · **Queried:** `{', '.join(item['views_queried'])}`"
            st.caption(meta_line)
            if item.get("limitations"):
                with st.expander("Data Limitations & Caveats"):
                    for lim in item["limitations"]:
                        st.markdown(f"- {lim}")
