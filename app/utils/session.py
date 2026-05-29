"""
Streamlit session-state helpers with browser cookie integration.
"""
import datetime
import streamlit as st
import extra_streamlit_components as stx

# ── Keys ──────────────────────────────────────────────────────────────────

KEY_USER_ID       = "user_id"
KEY_USERNAME      = "username"
KEY_CONV_ID       = "active_conv_id"
KEY_CHAT_MODE     = "chat_mode"       
KEY_RENAME_ID     = "rename_conv_id"  
KEY_SHOW_DELETE   = "show_delete_account"

# ── Cookie Manager ────────────────────────────────────────────────────────

def get_cookie_manager():
    """Retrieve or initialize the CookieManager tied to the specific user's session."""
    if "cookie_manager" not in st.session_state:
        # Initializing it here ensures every connected device gets its own distinct instance
        st.session_state["cookie_manager"] = stx.CookieManager(key="helpdesk_cookie_manager")
    return st.session_state["cookie_manager"]

def init_session() -> None:
    """Initialise session keys and restore from cookies if available."""
    cm = get_cookie_manager()
    
    defaults = {
        KEY_USER_ID:        None,
        KEY_USERNAME:       None,
        KEY_CONV_ID:        None,
        KEY_CHAT_MODE:      "idle",
        KEY_RENAME_ID:      None,
        KEY_SHOW_DELETE:    False,
        "sidebar_expanded": True,
    }
    
    # 1. Check browser cookies using the session-isolated cookie manager
    saved_user_id = cm.get(cookie="helpdesk_uid")
    saved_username = cm.get(cookie="helpdesk_uname")

    # 2. Initialize blank Streamlit state
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # 3. If a cookie exists but the RAM session is empty (e.g., user reopened a closed tab)
    if saved_user_id and st.session_state[KEY_USER_ID] is None:
        st.session_state[KEY_USER_ID] = saved_user_id
        st.session_state[KEY_USERNAME] = saved_username


# ── Convenience accessors ─────────────────────────────────────────────────

def is_logged_in() -> bool:
    return st.session_state.get(KEY_USER_ID) is not None

def current_user_id() -> str | None:
    return st.session_state.get(KEY_USER_ID)

def current_username() -> str | None:
    return st.session_state.get(KEY_USERNAME)

def active_conv_id() -> str | None:
    return st.session_state.get(KEY_CONV_ID)

def set_user(user_id: str, username: str) -> None:
    cm = get_cookie_manager()
    
    # Save to RAM
    st.session_state[KEY_USER_ID] = user_id
    st.session_state[KEY_USERNAME] = username
    
    # Save to Browser Cookie (Expires in 30 days)
    expire_date = datetime.datetime.now() + datetime.timedelta(days=30)
    
    # Add unique keys to prevent Streamlit duplicate component errors
    cm.set("helpdesk_uid", user_id, expires_at=expire_date, key="set_uid")
    cm.set("helpdesk_uname", username, expires_at=expire_date, key="set_uname")

def logout() -> None:
    cm = get_cookie_manager()
    
    # Clear RAM
    for k in (KEY_USER_ID, KEY_USERNAME, KEY_CONV_ID, KEY_CHAT_MODE, KEY_RENAME_ID):
        st.session_state[k] = None
    st.session_state[KEY_CHAT_MODE] = "idle"
    
    # Delete Browser Cookies with unique keys
    cm.delete("helpdesk_uid", key="delete_uid")
    cm.delete("helpdesk_uname", key="delete_uname")

def set_active_conv(conv_id: str) -> None:
    st.session_state[KEY_CONV_ID]   = conv_id
    st.session_state[KEY_CHAT_MODE] = "idle"
    st.session_state[KEY_RENAME_ID] = None

def get_chat_mode() -> str:
    return st.session_state.get(KEY_CHAT_MODE, "idle")

def set_chat_mode(mode: str) -> None:
    st.session_state[KEY_CHAT_MODE] = mode