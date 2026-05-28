# app/ui/sidebar.py
from __future__ import annotations

import streamlit as st
from app.ui.account_page import render_account_settings
from app.database.connection import SessionLocal
from app.services.conversation_service import (
    create_conversation,
    delete_conversation,
    get_user_conversations,
    rename_conversation,
)
from app.utils.session import (
    KEY_RENAME_ID,
    active_conv_id,
    current_user_id,
    current_username,
    logout,
    set_active_conv,
)

def _fmt_date(dt) -> str:
    if dt is None:
        return ""
    from datetime import datetime, timezone
    now = datetime.utcnow()
    delta = now - dt
    if delta.days == 0:
        return "Today"
    if delta.days == 1:
        return "Yesterday"
    if delta.days < 7:
        return f"{delta.days}d ago"
    return dt.strftime("%b %d")

def render_sidebar() -> None:
    with st.sidebar:
        # --- User Profile & Settings Popover ---
        # Create a layout to put the name and the gear icon side-by-side
        col1, col2 = st.columns([4, 1], vertical_alignment="center")
        
        with col1:
            username = current_username() or "User"
            # Render the name and subtitle without emojis
            st.markdown(
                f"**{username}**<br>"
                f"<span style='color:gray; font-size: 0.85em;'>Enterprise IT Assistant</span>", 
                unsafe_allow_html=True
            )
            
        with col2:
            # Create a popover button using a native Material gear icon
            with st.popover("", icon=":material/settings:", use_container_width=True):
                
                # Option 1: Route to Account Settings
                if st.button("Manage Account", icon=":material/manage_accounts:", use_container_width=True):
                    st.session_state["show_account_page"] = True
                    st.rerun()
                
                # Option 2: Logout (moved here to keep the sidebar ultra-clean)
                if st.button("Logout", icon=":material/logout:", use_container_width=True, type="primary"):
                    logout()
                    st.rerun()

        st.markdown("<hr>", unsafe_allow_html=True)
        # 1. Set main action buttons to type="primary"
        if st.button("＋ New Chat", use_container_width=True, key="new_chat_btn", type="primary"):
            db = SessionLocal()
            try:
                conv = create_conversation(db, current_user_id())
            finally:
                db.close()
            set_active_conv(conv.id)
            st.rerun()

        # 2. Use native divider to fix Image 2 gap
        st.divider()

        db = SessionLocal()
        try:
            convs = get_user_conversations(db, current_user_id())
        finally:
            db.close()

        if not convs:
            st.markdown(
                """
                <div style="font-size:13px;color:#8b949e;padding:8px;text-align:center;">
                    No chats yet.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            active = active_conv_id()
            rename_target = st.session_state.get(KEY_RENAME_ID)

            for conv in convs:
                is_active = conv.id == active
                
                # Active chat gets 'secondary' (highlighted), inactive gets 'tertiary' (transparent)
                btn_type = "secondary" if is_active else "tertiary"

                if rename_target == conv.id:
                    new_title = st.text_input(
                        "Rename",
                        value=conv.title,
                        key=f"rename_input_{conv.id}",
                        label_visibility="collapsed",
                    )
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.button("Save", key=f"save_{conv.id}", use_container_width=True, type="primary"):
                            db = SessionLocal()
                            try:
                                rename_conversation(db, conv.id, current_user_id(), new_title)
                            finally:
                                db.close()
                            st.session_state[KEY_RENAME_ID] = None
                            st.rerun()
                    with c2:
                        # Use tertiary for the cancel button to keep it subtle
                        if st.button("Cancel", key=f"cancel_{conv.id}", use_container_width=True, type="tertiary"):
                            st.session_state[KEY_RENAME_ID] = None
                            st.rerun()
                    continue

                row_left, row_right = st.columns([12,3], vertical_alignment="center")

                with row_left:
                    # Clean title, no emojis. 
                    if st.button(
                        conv.title,
                        key=f"select_{conv.id}",
                        use_container_width=True,
                        type=btn_type, # <--- Dynamically applies styling
                    ):
                        set_active_conv(conv.id)
                        st.rerun()

                with row_right:
                    # '⋮' (vertical dots) looks more like a standard menu than '•••'
                    with st.popover("⋮"):
                        if st.button("Rename", key=f"rename_{conv.id}", use_container_width=True, type="tertiary"):
                            st.session_state[KEY_RENAME_ID] = conv.id
                            st.rerun()

                        if st.button("Delete", key=f"delete_{conv.id}", use_container_width=True, type="tertiary"):
                            db = SessionLocal()
                            try:
                                delete_conversation(db, conv.id, current_user_id())
                            finally:
                                db.close()

                            if active_conv_id() == conv.id:
                                st.session_state["active_conv_id"] = None
                            st.rerun()
        st.divider()

        
