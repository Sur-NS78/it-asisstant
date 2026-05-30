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

def get_cookie_mgr():
    """Safely retrieves the isolated cookie manager for the current user."""
    return st.session_state["cookie_manager"]

def init_session() -> None:
    """Initialise session keys and restore from cookies if available."""
    defaults = {
        KEY_USER_ID:        None,
        KEY_USERNAME:       None,
        KEY_CONV_ID:        None,
        KEY_CHAT_MODE:      "idle",
        KEY_RENAME_ID:      None,
        KEY_SHOW_DELETE:    False,
        "sidebar_expanded": True,
    }
    
    cm = get_cookie_mgr()
    
    # 1. PROCESS PENDING COOKIE WRITES (From Login/Logout)
    if "_set_cookie_uid" in st.session_state:
        expire = datetime.datetime.now() + datetime.timedelta(days=30)
        cm.set("helpdesk_uid", st.session_state["_set_cookie_uid"], expires_at=expire, key="set_uid")
        cm.set("helpdesk_uname", st.session_state["_set_cookie_uname"], expires_at=expire, key="set_uname")
        del st.session_state["_set_cookie_uid"]
        del st.session_state["_set_cookie_uname"]
        
    if st.session_state.get("_delete_cookie"):
        # Safely attempt to delete the user ID cookie
        try:
            cm.delete("helpdesk_uid", key="del_uid")
        except KeyError:
            pass # The cookie is already gone, which is fine!
            
        # Safely attempt to delete the username cookie
        try:
            cm.delete("helpdesk_uname", key="del_uname")
        except KeyError:
            pass 
            
        del st.session_state["_delete_cookie"]

    # 2. CHECK BROWSER COOKIES
    saved_user_id = cm.get(cookie="helpdesk_uid")
    saved_username = cm.get(cookie="helpdesk_uname")

    # 3. INITIALIZE BLANK STATE
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # 4. RESTORE RAM SESSION IF COOKIE EXISTS (e.g., hard refresh)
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
    # Save directly to RAM for instant login
    st.session_state[KEY_USER_ID] = user_id
    st.session_state[KEY_USERNAME] = username
    
    # Queue the browser cookie to be safely written on the next render
    st.session_state["_set_cookie_uid"] = user_id
    st.session_state["_set_cookie_uname"] = username


def logout() -> None:
    # Clear RAM instantly
    for k in (KEY_USER_ID, KEY_USERNAME, KEY_CONV_ID, KEY_CHAT_MODE, KEY_RENAME_ID):
        st.session_state[k] = None
    st.session_state[KEY_CHAT_MODE] = "idle"
    
    # Queue the browser cookie to be safely deleted on the next render
    st.session_state["_delete_cookie"] = True
def set_active_conv(conv_id: str) -> None:
    st.session_state[KEY_CONV_ID]   = conv_id
    st.session_state[KEY_CHAT_MODE] = "idle"
    st.session_state[KEY_RENAME_ID] = None

def get_chat_mode() -> str:
    return st.session_state.get(KEY_CHAT_MODE, "idle")

def set_chat_mode(mode: str) -> None:
    st.session_state[KEY_CHAT_MODE] = mode