"""
Main chat area: renders conversation history and handles message submission.
"""
from __future__ import annotations

import re

import streamlit as st

from app.database.connection import SessionLocal
from app.services.conversation_service import (
    add_message,
    auto_title_from_first_message,
    get_messages,
)
from app.services.llm_service import ask
from app.utils.session import (
    active_conv_id,
    current_user_id,
    get_chat_mode,
    set_chat_mode,
)


# ── Markdown → HTML (lightweight, for bot messages) ───────────────────────

def _md_to_html(text: str) -> str:
    text = re.sub(
        r"```(\w*)\n(.*?)```",
        lambda m: f"<pre><code>{m.group(2)}</code></pre>",
        text,
        flags=re.DOTALL,
    )
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    text = re.sub(r"^- (.+)$", r"• \1", text, flags=re.MULTILINE)
    text = text.replace("\n", "<br>")
    return text


# ── Status pill ───────────────────────────────────────────────────────────

_STATUS_MAP = {
    "idle":     ("status-idle",     "● Ready"),
    "waiting":  ("status-waiting",  "● Awaiting your answer"),
    "disambig": ("status-disambig", "● Clarification needed"),
}


def _render_status() -> None:
    mode = get_chat_mode()
    css, label = _STATUS_MAP.get(mode, _STATUS_MAP["idle"])
    st.markdown(f'<span class="status-pill {css}">{label}</span>', unsafe_allow_html=True)


# ── Message rendering ─────────────────────────────────────────────────────

def _render_messages(messages) -> None:
    st.markdown('<div class="chat-scroll"><div class="chat-container">', unsafe_allow_html=True)

    if not messages:
        st.markdown(
            """
            <div class="msg-bot">
              👋 Hello! I'm your IT support assistant.<br><br>
              Describe your issue and I'll walk you through diagnosis step by step.
              <br><br>
              <em>Examples: "my Teams add-in is missing", "Outlook won't sync", "can't join a meeting"</em>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        for msg in messages:
            if msg.role == "user":
                st.markdown(
                    f'<div class="msg-label" style="text-align:right">You</div>'
                    f'<div style="display:flex;justify-content:flex-end">'
                    f'<div class="msg-user">{msg.content}</div></div>',
                    unsafe_allow_html=True,
                )
            else:
                html_text = _md_to_html(msg.content)
                st.markdown(
                    f'<div class="msg-label">Assistant</div>'
                    f'<div class="msg-bot">{html_text}</div>',
                    unsafe_allow_html=True,
                )

    st.markdown("</div></div>", unsafe_allow_html=True)


# ── Quick-reply chips ─────────────────────────────────────────────────────

def _render_chips() -> None:
    mode = get_chat_mode()
    if mode == "disambig":
        st.markdown(
            '<div class="chip-row">'
            '<span class="chip">1 — first option</span>'
            '<span class="chip">2 — second option</span>'
            "</div>",
            unsafe_allow_html=True,
        )
    elif mode == "waiting":
        st.markdown(
            '<div class="chip-row">'
            '<span class="chip">yes</span>'
            '<span class="chip">no</span>'
            "</div>",
            unsafe_allow_html=True,
        )


# ── Main render ───────────────────────────────────────────────────────────

def render_chat() -> None:
    conv_id = active_conv_id()

    # ── Header ───────────────────────────────────────────────────────────
    st.markdown(
        """
        <div class="header-bar">
          <span style="font-size:1.3rem;">🛠️</span>
          <h1>IT Help Desk</h1>
          <span class="header-badge">AI-powered</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not conv_id:
        st.markdown(
            """
            <div class="empty-state">
              <div class="empty-state-icon">💬</div>
              Select a chat from the sidebar<br>or click <b>＋ New Chat</b> to get started.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # ── Load messages ─────────────────────────────────────────────────────
    db = SessionLocal()
    try:
        messages = get_messages(db, conv_id)
    finally:
        db.close()

    # ── Render ────────────────────────────────────────────────────────────
    _render_status()
    _render_messages(messages)
    _render_chips()

    st.markdown("<hr>", unsafe_allow_html=True)

    # ── Input ─────────────────────────────────────────────────────────────
    mode = get_chat_mode()
    placeholder_map = {
        "idle":     "Describe your IT issue…",
        "waiting":  "Type yes or no…",
        "disambig": "Type 1, 2, or describe your symptom…",
    }

    col_input, col_btn = st.columns([8, 1])
    with col_input:
        user_input = st.text_input(
            label="",
            placeholder=placeholder_map.get(mode, "Type here…"),
            key="chat_input",
            label_visibility="collapsed",
        )
    with col_btn:
        send = st.button("Send", use_container_width=True, key="send_btn")

    # ── Handle send ───────────────────────────────────────────────────────
    if send and user_input.strip():
        text = user_input.strip()

        db = SessionLocal()
        try:
            # Persist user message
            add_message(db, conv_id, "user", text)
            # Auto-title on first message
            auto_title_from_first_message(db, conv_id, current_user_id(), text)
        finally:
            db.close()

        with st.spinner("Thinking…"):
            # conv_id doubles as the LangGraph thread_id — unique per conversation
            reply = ask(text, conv_id)

        db = SessionLocal()
        try:
            add_message(db, conv_id, "assistant", reply)
        finally:
            db.close()

        # Infer chat mode from reply
        lower = reply.lower()
        if "reply with 1 or 2" in lower or "which best describes" in lower:
            set_chat_mode("disambig")
        elif "reply with **yes** or **no**" in lower or "reply with yes or no" in lower:
            set_chat_mode("waiting")
        else:
            set_chat_mode("idle")

        st.rerun()
