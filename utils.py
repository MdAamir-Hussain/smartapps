import hashlib
import os
import time

import streamlit as st
from face_recognizer import FaceRecognizer

_MAX_ATTEMPTS = 5
_LOCKOUT_SECONDS = 300  # 5 minutes


@st.cache_resource
def get_recognizer() -> FaceRecognizer:
    """Single shared FaceRecognizer instance kept alive across page navigations."""
    return FaceRecognizer()


def require_db():
    """Show a friendly error and stop if PostgreSQL is unreachable."""
    try:
        from database import setup_db
        setup_db()
    except Exception as e:
        st.error(f"**Database unavailable:** {e}")
        st.info(
            "PostgreSQL is not running or credentials are wrong.\n\n"
            "**Start PostgreSQL** then refresh this page.\n\n"
            "Check your `.env` file:\n"
            "```\nDB_HOST=localhost\nDB_PORT=5432\n"
            "DB_NAME=asystem\nDB_USER=postgres\nDB_PASSWORD=pgaamir\n```"
        )
        st.stop()


def _verify_db_password(entered: str, stored_hash: str, salt: str) -> bool:
    h = hashlib.pbkdf2_hmac("sha256", entered.encode(), salt.encode(), 100_000).hex()
    return h == stored_hash


def get_current_role() -> str:
    """Returns 'admin' or 'viewer'. Returns 'admin' if no auth is configured (dev mode)."""
    if not os.getenv("ADMIN_PASSWORD", ""):
        return "admin"
    return st.session_state.get("user_role", "")


def require_admin():
    """Stop the page with an error if the current user is not an admin."""
    if get_current_role() != "admin":
        st.error("🚫 Admin access required.")
        st.stop()


def check_login():
    """
    Gate all pages behind a username + password if ADMIN_PASSWORD is set in .env.
    Leave ADMIN_PASSWORD blank (or unset) for open access (dev mode).
    Default admin username is 'admin' (override with ADMIN_USERNAME in .env).
    Locks out for 5 minutes after 5 consecutive failed attempts.
    """
    if not os.getenv("ADMIN_PASSWORD", ""):
        return  # dev mode — no auth

    if st.session_state.get("authenticated"):
        return

    now = time.time()
    lockout_until = st.session_state.get("lockout_until", 0.0)
    attempts = st.session_state.get("login_attempts", 0)

    st.title("🔒 Login Required")

    if lockout_until > now:
        remaining = int(lockout_until - now)
        st.error(f"Too many failed attempts. Try again in {remaining} second(s).")
        st.stop()

    with st.form("login_form", clear_on_submit=True):
        username = st.text_input("Username")
        pw = st.text_input("Password", type="password")
        if st.form_submit_button("Login", type="primary"):
            from database import get_user
            user = get_user(username.strip())
            valid = False
            if user:
                _, uname, pw_hash, salt, role = user
                valid = _verify_db_password(pw, pw_hash, salt)
            if valid:
                st.session_state.authenticated = True
                st.session_state.user_role = role
                st.session_state.username = uname
                st.session_state.login_attempts = 0
                st.rerun()
            else:
                attempts += 1
                st.session_state.login_attempts = attempts
                if attempts >= _MAX_ATTEMPTS:
                    st.session_state.lockout_until = now + _LOCKOUT_SECONDS
                    st.error(f"Too many failed attempts. Locked for {_LOCKOUT_SECONDS // 60} minutes.")
                else:
                    left = _MAX_ATTEMPTS - attempts
                    st.error(f"Incorrect username or password. {left} attempt(s) remaining.")
    st.stop()


def add_logout_button():
    """Render user info and Logout button in the sidebar when auth is enabled."""
    if os.getenv("ADMIN_PASSWORD", "") and st.session_state.get("authenticated"):
        with st.sidebar:
            uname = st.session_state.get("username", "")
            role = st.session_state.get("user_role", "")
            st.caption(f"👤 {uname}  ·  {role}")
            st.divider()
            if st.button("🚪 Logout", width='stretch'):
                for key in ("authenticated", "user_role", "username", "login_attempts", "lockout_until"):
                    st.session_state.pop(key, None)
                st.rerun()
