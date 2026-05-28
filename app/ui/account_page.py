"""
Account settings: change password, delete account.
"""
import streamlit as st

from app.auth.auth_service import change_password, delete_user, verify_password, get_user_by_id
from app.database.connection import SessionLocal
from app.utils.session import current_user_id, logout

def render_account_settings() -> None:
    st.markdown("### :material/manage_accounts: Account Settings")
    st.divider() # Cleaner than HTML <hr>

    user_id = current_user_id()

    # ── Change password ───────────────────────────────────────────────────
    with st.expander(":material/password: Change Password"):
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
    with st.expander(":material/delete_forever: Delete your account"):
        st.warning(
            "Deleting your account permanently removes all your chats and data. "
            "This change cannot be reverted."
        )
        
        # Ask for the password instead of typing "DELETE"
        del_pw = st.text_input(
            "Enter your current password to confirm", 
            type="password", 
            key="delete_pw_input"
        )
        
        if st.button("Delete my account", key="delete_account_btn"):
            if not del_pw:
                st.error("Please enter your password to confirm deletion.")
            else:
                db = SessionLocal()
                try:
                    user = get_user_by_id(db, user_id)
                    
                    # Verify the password against the database hash
                    if not user or not verify_password(del_pw, user.password_hash):
                        st.error("Incorrect password. Account deletion aborted.")
                    else:
                        # Password is correct, proceed with deletion
                        delete_user(db, user_id)
                        
                        # Call your updated logout function with unique keys
                        logout() 
                        st.success("Account deleted. Goodbye!")
                        st.rerun()
                finally:
                    db.close()