"""
IT Help Desk — main Streamlit entry point.

Run with:
    streamlit run app.py
"""

import streamlit as st
import extra_streamlit_components as stx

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
# 1. Initialize CookieManager ON EVERY RUN so the frontend stays connected
cookie_manager = stx.CookieManager(key="user_cookie_manager")
st.session_state["cookie_manager"] = cookie_manager

# 2. The 1-Cycle Delay Fix
# Halts Python for a fraction of a second on the very first run to let the JS fetch your cookies.
# (Removed the spinner to prevent a flash of white text on refresh)
if "cookies_synced" not in st.session_state:
    st.session_state["cookies_synced"] = True
    st.stop()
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
