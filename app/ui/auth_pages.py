"""
Auth UI: login and signup pages rendered in Streamlit.
"""
import streamlit as st

from app.auth.auth_service import authenticate_user, create_user
from app.database.connection import SessionLocal
from app.utils.session import set_user


def show_login_page() -> None:
    """Render login form. Sets session on success."""
    st.markdown(
        """
        <div class="auth-card">
          <div class="auth-title">🛠️ IT Help Desk</div>
          <div class="auth-sub">Sign in to your account</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Use columns to centre the form
    _, col, _ = st.columns([1, 2, 1])
    with col:
        username = st.text_input("Username", key="login_username", placeholder="your-username")
        password = st.text_input("Password", type="password", key="login_password", placeholder="••••••••")

        if st.button("Sign in", use_container_width=True, key="login_btn"):
            if not username.strip() or not password:
                st.error("Please enter both username and password.")
                return
            db = SessionLocal()
            try:
                user = authenticate_user(db, username.strip(), password)
            finally:
                db.close()

            if user:
                set_user(user.id, user.username)
                st.success(f"Welcome back, {user.username}!")
                st.rerun()
            else:
                st.error("Invalid username or password.")

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(
            "<div style='text-align:center;font-size:0.82rem;color:#6e7681;'>"
            "Don't have an account? Switch to <b>Sign Up</b> above.</div>",
            unsafe_allow_html=True,
        )


def show_signup_page() -> None:
    """Render signup form. Logs user in immediately after creation."""
    st.markdown(
        """
        <div class="auth-card">
          <div class="auth-title">🛠️ IT Help Desk</div>
          <div class="auth-sub">Create a new account</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, col, _ = st.columns([1, 2, 1])
    with col:
        username = st.text_input("Username", key="signup_username", placeholder="choose-a-username")
        email    = st.text_input("Email (optional)", key="signup_email", placeholder="you@company.com")
        password = st.text_input("Password", type="password", key="signup_password", placeholder="min. 6 chars")
        confirm  = st.text_input("Confirm password", type="password", key="signup_confirm", placeholder="repeat password")

        if st.button("Create account", use_container_width=True, key="signup_btn"):
            # Validation
            uname = username.strip()
            if len(uname) < 3:
                st.error("Username must be at least 3 characters.")
                return
            if len(password) < 6:
                st.error("Password must be at least 6 characters.")
                return
            if password != confirm:
                st.error("Passwords do not match.")
                return

            db = SessionLocal()
            try:
                user = create_user(db, uname, password, email.strip())
            except ValueError as exc:
                st.error(str(exc))
                return
            finally:
                db.close()

            set_user(user.id, user.username)
            st.success(f"Account created! Welcome, {user.username}.")
            st.rerun()
