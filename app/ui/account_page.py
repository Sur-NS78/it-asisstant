"""
Account settings: change password, delete account.
"""
import streamlit as st

from app.auth.auth_service import change_password, delete_user, verify_password, get_user_by_id
from app.database.connection import SessionLocal
from app.utils.session import current_user_id, logout


def render_account_settings() -> None:
    st.markdown("### ⚙️ Account Settings")
    st.markdown("<hr>", unsafe_allow_html=True)

    user_id = current_user_id()

    # ── Change password ───────────────────────────────────────────────────
    with st.expander("🔑 Change Password"):
        old_pw  = st.text_input("Current password", type="password", key="old_pw")
        new_pw  = st.text_input("New password (min 6 chars)", type="password", key="new_pw")
        conf_pw = st.text_input("Confirm new password", type="password", key="conf_pw")

        if st.button("Update password", key="update_pw_btn"):
            if not old_pw or not new_pw or not conf_pw:
                st.error("All fields are required.")
            elif new_pw != conf_pw:
                st.error("New passwords do not match.")
            elif len(new_pw) < 6:
                st.error("Password must be at least 6 characters.")
            else:
                db = SessionLocal()
                try:
                    user = get_user_by_id(db, user_id)
                    if not user or not verify_password(old_pw, user.password_hash):
                        st.error("Current password is incorrect.")
                    else:
                        change_password(db, user_id, new_pw)
                        st.success("Password updated successfully.")
                finally:
                    db.close()

    # ── Danger zone ───────────────────────────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    with st.expander("⚠️ Danger Zone"):
        st.warning(
            "Deleting your account permanently removes all your chats and data. "
            "This cannot be undone."
        )
        confirm_text = st.text_input(
            "Type DELETE to confirm", key="delete_confirm_input"
        )
        if st.button("Delete my account", key="delete_account_btn"):
            if confirm_text.strip() != "DELETE":
                st.error("Type DELETE exactly to confirm.")
            else:
                db = SessionLocal()
                try:
                    delete_user(db, user_id)
                finally:
                    db.close()
                logout()
                st.success("Account deleted. Goodbye!")
                st.rerun()
