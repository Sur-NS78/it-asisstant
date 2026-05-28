"""
IT Help Desk — main Streamlit entry point.

Run with:
    streamlit run app.py
"""

import streamlit as st

# ── Page config (must be first Streamlit call) ────────────────────────────
st.set_page_config(
    page_title="IT Help Desk",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Internal imports (after page config) ─────────────────────────────────
from app.database.connection import init_db
from app.ui.auth_pages import show_login_page, show_signup_page
from app.ui.chat_page import render_chat
from app.ui.sidebar import render_sidebar
from app.utils.session import init_session, is_logged_in
from app.utils.styles import APP_CSS

# ── One-time DB init ──────────────────────────────────────────────────────
init_db()

# ── Inject CSS ────────────────────────────────────────────────────────────
st.markdown(APP_CSS, unsafe_allow_html=True)

# ── Session defaults ──────────────────────────────────────────────────────
init_session()

# ── Routing ───────────────────────────────────────────────────────────────
if not is_logged_in():
    # Auth page: tab switcher between Login and Sign Up
    tab_login, tab_signup = st.tabs(["Sign In", "Sign Up"])
    with tab_login:
        show_login_page()
    with tab_signup:
        show_signup_page()
else:
    # Authenticated layout: sidebar + main chat
    render_sidebar()

    # Optional account settings toggle via sidebar query param
    params = st.query_params
    if params.get("page") == "settings":
        from app.ui.account_page import render_account_settings
        render_account_settings()
    else:
        render_chat()
