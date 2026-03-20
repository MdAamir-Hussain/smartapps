import os
import sys

import cv2
import streamlit as st

from database import (
    get_setting, set_setting,
    list_users, create_user, delete_user, update_password, count_admins,
    get_user,
)
from utils import get_recognizer, require_db, check_login, add_logout_button, require_admin

st.set_page_config(page_title="Settings", page_icon="⚙️", layout="centered")
st.title("⚙️ Settings")

check_login()
add_logout_button()
require_admin()
require_db()

# ── Face Recognition ───────────────────────────────────────────────────────
st.subheader("Face Recognition")

threshold = st.slider(
    "Match threshold",
    min_value=30,
    max_value=120,
    value=int(get_setting("face_threshold", os.getenv("FACE_THRESHOLD", "70"))),
    help=(
        "LBPH distance threshold. **Lower** = stricter (fewer false positives, may miss matches). "
        "**Higher** = more lenient (may accept wrong faces). Recommended: 60–80."
    ),
)

# ── Attendance Timing ──────────────────────────────────────────────────────
st.subheader("Attendance Timing")

late_val = st.text_input(
    "Mark attendance as 'Late' after (HH:MM, 24-hour)",
    value=get_setting("late_after", ""),
    placeholder="e.g. 09:00  —  leave blank to disable",
)

# ── Save ──────────────────────────────────────────────────────────────────
if st.button("💾 Save Settings", type="primary"):
    if late_val.strip():
        try:
            from datetime import datetime
            datetime.strptime(late_val.strip(), "%H:%M")
        except ValueError:
            st.error("Invalid time. Use HH:MM format, e.g. `09:00`.")
            st.stop()

    set_setting("face_threshold", str(threshold))
    set_setting("late_after", late_val.strip())

    # Apply threshold to the live recognizer instance immediately
    get_recognizer().threshold = float(threshold)

    st.success("Settings saved!")

st.divider()

# ── Model Management ───────────────────────────────────────────────────────
st.subheader("Face Model")

recognizer = get_recognizer()
st.write(f"Students in model: **{len(recognizer.known_names)}**")
if recognizer.known_names:
    st.caption(", ".join(sorted(recognizer.known_names)))

if st.button("🔄 Rebuild Face Model from Photos"):
    with st.spinner("Retraining from all student photos…"):
        recognizer.rebuild()
    st.success(f"Model rebuilt — {len(recognizer.known_names)} student(s) loaded.")

# ── User Management ────────────────────────────────────────────────────────
st.divider()
st.subheader("User Management")

users = list_users()
if users:
    for uid, uname, role, created_at in users:
        ca, cb, cc = st.columns([3, 2, 1])
        ca.write(f"**{uname}**")
        cb.caption(f"{role}  ·  {str(created_at)[:10]}")
        current_user = st.session_state.get("username", "")
        if uname != current_user:
            if cc.button("🗑️", key=f"del_user_{uid}", help="Delete user"):
                if role == "admin" and count_admins() <= 1:
                    st.error("Cannot delete the last admin account.")
                else:
                    delete_user(uid)
                    st.success(f"User '{uname}' deleted.")
                    st.rerun()
        else:
            cc.caption("(you)")

st.divider()

with st.expander("➕ Create New User"):
    with st.form("create_user_form", clear_on_submit=True):
        new_username = st.text_input("Username")
        new_password = st.text_input("Password", type="password")
        new_role = st.selectbox("Role", ["viewer", "admin"])
        if st.form_submit_button("Create User", type="primary"):
            if not new_username.strip() or not new_password:
                st.error("Username and password are required.")
            elif create_user(new_username.strip(), new_password, new_role):
                st.success(f"User '{new_username.strip()}' created as {new_role}.")
                st.rerun()
            else:
                st.error(f"Username '{new_username.strip()}' already exists.")

with st.expander("🔑 Change My Password"):
    with st.form("change_pw_form", clear_on_submit=True):
        old_pw = st.text_input("Current password", type="password")
        new_pw = st.text_input("New password", type="password")
        new_pw2 = st.text_input("Confirm new password", type="password")
        if st.form_submit_button("Update Password", type="primary"):
            current_user = st.session_state.get("username", "")
            user_row = get_user(current_user)
            if not user_row:
                st.error("Could not find your account.")
            else:
                from utils import _verify_db_password
                _, _, pw_hash, salt, _ = user_row
                if not _verify_db_password(old_pw, pw_hash, salt):
                    st.error("Current password is incorrect.")
                elif new_pw != new_pw2:
                    st.error("New passwords do not match.")
                elif len(new_pw) < 6:
                    st.error("Password must be at least 6 characters.")
                else:
                    update_password(user_row[0], new_pw)
                    st.success("Password updated successfully.")

# ── System Info ────────────────────────────────────────────────────────────
st.divider()
st.subheader("System Info")
st.code(
    f"Python   {sys.version.split()[0]}\n"
    f"OpenCV   {cv2.__version__}\n"
    f"Platform {sys.platform}",
    language="text",
)
