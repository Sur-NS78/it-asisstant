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
from app.ui.account_page import render_account_settings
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
# ... (down in your routing logic) ...
else:
   
    render_sidebar()
    
    if st.session_state.get("show_account_page", False):
        
        if st.button("Back to Chat", icon=":material/arrow_back:"):
            st.session_state["show_account_page"] = False
            st.rerun()
            
        render_account_settings()
        
    else:
       
        render_chat()
