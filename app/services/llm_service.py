"""
Thin wrapper around the LangChain/LangGraph backend.
Keeps backend import isolated so the rest of the app doesn't depend on it directly.
"""
from __future__ import annotations

import os
import sys

# Allow running from the repo root OR from inside /app
_repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)


def ask(question: str, thread_id: str) -> str:
    """
    Call the LangChain backend and return the assistant reply string.
    Any exception is caught and surfaced as a user-friendly error message.
    """
    try:
        from backend import ask_question  # noqa: PLC0415
        return ask_question(question, thread_id)
    except Exception as exc:  # noqa: BLE001
        return (
            f"⚠️ Backend error: {exc}\n\n"
            "Please try again or contact IT support directly."
        )
