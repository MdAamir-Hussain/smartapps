import os

import streamlit as st

from database import delete_student, get_students, get_student_attendance_stats
from utils import get_recognizer, require_db, check_login, add_logout_button, get_current_role

st.set_page_config(page_title="Students", page_icon="👥", layout="wide")
st.title("👥 Students")

check_login()
add_logout_button()
require_db()

students = get_students()

if not students:
    st.info("No students registered yet. Go to **➕ Register Student** to add one.")
    st.stop()

# ── Header metrics ─────────────────────────────────────────────────────────
stats_rows = get_student_attendance_stats(30)
stats = {row[0]: (row[1], row[2]) for row in stats_rows}  # name → (count, rate)

avg_rate = round(sum(r[1] for r in stats.values()) / len(stats), 1) if stats else 0
at_risk = sum(1 for r in stats.values() if r[1] < 75)

c1, c2, c3 = st.columns(3)
c1.metric("Total Students", len(students))
c2.metric("Avg Attendance (30d)", f"{avg_rate}%")
c3.metric("At Risk (<75%)", at_risk)

st.divider()

# ── Confirmation state ─────────────────────────────────────────────────────
if "pending_delete" not in st.session_state:
    st.session_state.pending_delete = None

# ── Student cards ──────────────────────────────────────────────────────────
cols = st.columns(4)
for i, (sid, sname, img_path, created_at) in enumerate(students):
    present_count, rate = stats.get(sname, (0, 0.0))
    rate_color = "#16a34a" if rate >= 75 else "#d97706" if rate >= 50 else "#dc2626"

    with cols[i % 4]:
        with st.container(border=True):
            if os.path.exists(img_path):
                st.image(img_path, width='stretch')
            else:
                st.markdown("🖼️ *Image not found*")

            st.markdown(f"**{sname}**")
            st.caption(f"Registered: {str(created_at)[:10]}")
            st.markdown(
                f"<span style='color:{rate_color};font-weight:600'>{rate}%</span>"
                f"<span style='color:#6b7280;font-size:0.8rem'> attendance ({present_count}/30d)</span>",
                unsafe_allow_html=True,
            )

            if get_current_role() == "admin":
                if st.session_state.pending_delete == sid:
                    st.warning("Delete this student?")
                    ca, cb = st.columns(2)
                    if ca.button("Yes", key=f"confirm_{sid}", type="primary"):
                        image_path = delete_student(sid)
                        if image_path and os.path.exists(image_path):
                            os.remove(image_path)
                        get_recognizer().remove(sname)
                        st.session_state.pending_delete = None
                        st.success(f"Deleted {sname}")
                        st.rerun()
                    if cb.button("Cancel", key=f"cancel_{sid}"):
                        st.session_state.pending_delete = None
                        st.rerun()
                else:
                    if st.button("🗑️ Delete", key=f"del_{sid}", width='stretch'):
                        st.session_state.pending_delete = sid
                        st.rerun()
