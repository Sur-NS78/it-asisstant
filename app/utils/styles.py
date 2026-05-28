"""
All custom CSS injected into Streamlit.
IBM Plex font family — clean enterprise dark theme.
"""

APP_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@300;400;500;600&display=swap');

html, body, [class*="css"] { font-family: 'IBM Plex Sans', sans-serif; }

/* ── Base ── */
.stApp { background: #0d1117; color: #e6edf3; }
section[data-testid="stSidebar"] { background: #010409 !important; border-right: 1px solid #21262d; }

.block-container {
    padding-top: 2rem !important;
    padding-bottom: 1rem !important;
    max-width: 1250px !important;
    width: 100% !important;
}

MainMenu, footer, header{ visibility: visible }

/* ── Sidebar base ── */
.sidebar-user {
    padding: 14px 12px;
    border-bottom: 1px solid #21262d;
    margin-bottom: 10px;
}
.sidebar-user-name {
    font-size: 0.88rem;
    font-weight: 600;
    color: #e6edf3;
}
.sidebar-user-tag {
    font-size: 0.68rem;
    font-family: 'IBM Plex Mono', monospace;
    color: #58a6ff;
    letter-spacing: 0.5px;
}

/* ── Sidebar chat item ── */
/* ── Buttons (Global Primary Actions) ── */
/* Targets ONLY type="primary" (New Chat, Save, Logout, Login) */
button[kind="primary"] {
    background: #1f6feb !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 8px !important;
    font-family: 'IBM Plex Sans', sans-serif !important;
    font-weight: 500 !important;
    font-size: 0.85rem !important;
    padding: 7px 16px !important;
    transition: background 0.15s !important;
}
button[kind="primary"]:hover { 
    background: #388bfd !important; 
}

/* ── Sidebar Chat Items (Secondary Actions) ── */
/* Targets default buttons specifically inside the sidebar to make them look like list items */
/* ── Active Chat Item (Secondary) ── */
[data-testid="stSidebar"] button[kind="secondary"] {
    background: #21262d !important; /* Brighter grey shade highlight */
    border: 1px solid #30363d !important;
    color: #e6edf3 !important;
    justify-content: flex-start !important;
    padding: 8px 10px !important;
    border-radius: 8px !important;
    font-weight: 500 !important;
}

/* ── Inactive Chat Item (Tertiary) ── */
[data-testid="stSidebar"] button[kind="tertiary"] {
    background: transparent !important;
    border: 1px solid transparent !important;
    color: #8b949e !important;
    justify-content: flex-start !important;
    padding: 8px 10px !important;
    border-radius: 8px !important;
}
[data-testid="stSidebar"] button[kind="tertiary"]:hover {
    background: #161b22 !important;
    border: 1px solid #21262d !important;
    color: #c9d1d9 !important;
}

/* ── Popover Trigger Fix (⋮ Menu Button) ── */
[data-testid="stSidebar"] [data-testid="stPopover"] button {
    background: transparent !important;
    border: 1px solid transparent !important;
    color: #8b949e !important;
    justify-content: center !important;
    padding: 8px 4px !important;
}
[data-testid="stSidebar"] [data-testid="stPopover"] button:hover {
    background: #21262d !important;
    color: #e6edf3 !important;
}

/* Menu button inside the bubble */
.chat-item button[kind="secondary"] {
    background: transparent !important;
    border: 1px solid transparent !important;
    color: #8b949e !important;
    min-height: 28px !important;
    min-width: 28px !important;
    padding: 2px 4px !important;
    margin-left: -6px !important;
    box-shadow: none !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
}

.chat-item button[kind="secondary"]:hover {
    background: #21262d !important;
    border: 1px solid transparent !important;
    border-radius: 8px !important;
    color: #e6edf3 !important;
}

/* Popover dropdown */
div[data-baseweb="popover"] {
    background: #161b22 !important;
    border: 1px solid #30363d !important;
    border-radius: 12px !important;
    box-shadow: 0 8px 30px rgba(0,0,0,0.35) !important;
}

div[data-baseweb="popover"] * {
    color: #c9d1d9 !important;
}

/* ── Header ── */
.header-bar {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 10px 0 16px;
    border-bottom: 1px solid #21262d;
    margin-bottom: 16px;
}
.header-bar h1 {
    font-size: 1.2rem;
    font-weight: 600;
    color: #e6edf3;
    margin: 0;
}
.header-badge {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.62rem;
    background: #1f6feb22;
    color: #58a6ff;
    border: 1px solid #1f6feb55;
    padding: 2px 8px;
    border-radius: 20px;
}

/* ── Status pill ── */
.status-pill {
    display: inline-block;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.63rem;
    padding: 2px 10px;
    border-radius: 20px;
    margin-bottom: 14px;
}
.status-idle     { background: #21262d; color: #8b949e; border: 1px solid #30363d; }
.status-waiting  { background: #1f2d1a; color: #56d364; border: 1px solid #2ea04344; }
.status-disambig { background: #2d1f00; color: #e3b341; border: 1px solid #e3b34144; }

/* ── Chat messages ── */
.chat-scroll {
    max-height: 60vh;
    overflow-y: auto;
    padding-right: 4px;
    padding-bottom: 10px;
}
.chat-scroll::-webkit-scrollbar { width: 4px; }
.chat-scroll::-webkit-scrollbar-track { background: transparent; }
.chat-scroll::-webkit-scrollbar-thumb { background: #30363d; border-radius: 10px; }

.chat-container { display: flex; flex-direction: column; gap: 14px; }

.msg-label {
    font-size: 0.65rem;
    color: #6e7681;
    margin-bottom: 3px;
    font-family: 'IBM Plex Mono', monospace;
    letter-spacing: 0.5px;
    text-transform: uppercase;
}

.msg-user {
    align-self: flex-end;
    background: #1f6feb;
    color: #ffffff;
    padding: 10px 16px;
    border-radius: 18px 18px 4px 18px;
    max-width: 78%;
    font-size: 0.88rem;
    line-height: 1.5;
    word-break: break-word;
}
.msg-bot {
    align-self: flex-start;
    background: #161b22;
    color: #c9d1d9;
    padding: 12px 16px;
    border-radius: 18px 18px 18px 4px;
    max-width: 82%;
    font-size: 0.88rem;
    line-height: 1.6;
    border: 1px solid #21262d;
    word-break: break-word;
}
.msg-bot strong { color: #e6edf3; }
.msg-bot code {
    background: #0d1117;
    border: 1px solid #30363d;
    border-radius: 4px;
    padding: 1px 5px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.8em;
    color: #79c0ff;
}
.msg-bot pre {
    background: #0d1117;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 12px;
    overflow-x: auto;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.8em;
    color: #79c0ff;
    margin-top: 8px;
}

/* ── Quick-reply chips ── */
.chip-row { display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0 8px; }
.chip {
    font-size: 0.76rem;
    background: #21262d;
    color: #8b949e;
    border: 1px solid #30363d;
    border-radius: 20px;
    padding: 4px 12px;
    font-family: 'IBM Plex Sans', sans-serif;
}

/* ── Inputs ── */
.stTextInput > div > div > input {
    background: #161b22 !important;
    border: 1px solid #30363d !important;
    border-radius: 10px !important;
    color: #e6edf3 !important;
    font-family: 'IBM Plex Sans', sans-serif !important;
    font-size: 0.9rem !important;
    padding: 10px 14px !important;
}
.stTextInput > div > div > input:focus {
    border-color: #58a6ff !important;
    box-shadow: 0 0 0 2px #1f6feb33 !important;
}
.stTextInput > div > div > input::placeholder { color: #484f58 !important; }

/* ── Buttons ── */
.stButton > button {
    background: #1f6feb !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 8px !important;
    font-family: 'IBM Plex Sans', sans-serif !important;
    font-weight: 500 !important;
    font-size: 0.85rem !important;
    padding: 7px 16px !important;
    transition: background 0.15s !important;
}
.stButton > button:hover { background: #388bfd !important; }

/* ── Auth card ── */
.auth-card {
    max-width: 400px;
    margin: 60px auto 0;
    background: #161b22;
    border: 1px solid #21262d;
    border-radius: 14px;
    padding: 36px 32px;
}
.auth-title {
    font-size: 1.3rem;
    font-weight: 600;
    color: #e6edf3;
    margin-bottom: 6px;
    text-align: center;
}
.auth-sub {
    font-size: 0.82rem;
    color: #6e7681;
    text-align: center;
    margin-bottom: 24px;
}

/* ── Divider ── */
hr { border-color: #21262d !important; }

/* ── Empty-state ── */
.empty-state {
    text-align: center;
    color: #6e7681;
    font-size: 1rem;
    margin-top: 120px;
    line-height: 1.9;
    opacity: 0.9;
}
.empty-state-icon { font-size: 2.5rem; margin-bottom: 10px; }
</style>
"""