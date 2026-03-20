import io
from datetime import datetime

import cv2
import numpy as np
import streamlit as st
from PIL import Image

from database import get_student_by_name, mark_attendance, get_today_attendance, get_setting
from utils import get_recognizer, require_db, check_login, add_logout_button

st.set_page_config(page_title="Mark Attendance", page_icon="📷", layout="centered")
st.title("📷 Mark Attendance")

check_login()
add_logout_button()
require_db()

recognizer = get_recognizer()

if not recognizer.known_names:
    st.warning("No students registered yet. Go to **➕ Register Student** first.")
    st.stop()

# ── Late threshold ─────────────────────────────────────────────────────────
late_after_str = get_setting("late_after", "")
late_after = None
if late_after_str:
    try:
        late_after = datetime.strptime(late_after_str, "%H:%M").time()
    except ValueError:
        pass


def current_status() -> str:
    if late_after and datetime.now().time() > late_after:
        return "Late"
    return "Present"


# ── Info bar ───────────────────────────────────────────────────────────────
cols = st.columns(2)
cols[0].write(f"**{len(recognizer.known_names)} student(s)** in system.")
if late_after:
    now_t = datetime.now().time()
    label = f"🟡 Late (after {late_after_str})" if now_t > late_after else f"🟢 On time (until {late_after_str})"
    cols[1].caption(label)

# ── Camera ─────────────────────────────────────────────────────────────────
img_file = st.camera_input("Point the camera at the student's face")

if img_file:
    pil_img = Image.open(io.BytesIO(img_file.getvalue())).convert("RGB")
    arr = np.array(pil_img)

    with st.spinner("Recognizing face…"):
        results = recognizer.recognize(arr)

    if not results:
        st.warning("No face detected. Face the camera directly and try again.")
    else:
        annotated = arr.copy()
        for name, conf, top, right, bottom, left in results:
            color = (34, 197, 94) if name != "Unknown" else (239, 68, 68)
            cv2.rectangle(annotated, (left, top), (right, bottom), color, 2)
            cv2.putText(annotated, f"{name}  {conf:.0f}%", (left, max(top - 10, 0)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2)

        st.image(annotated, caption="Recognition result", width='stretch')

        status = current_status()
        for name, conf, *_ in results:
            if name == "Unknown":
                st.error(f"Face not recognized (confidence: {conf:.0f}%). Retake or register this student.")
            elif conf < 55:
                st.warning(f"Low confidence for **{name}** ({conf:.0f}%). Try better lighting.")
            else:
                student = get_student_by_name(name)
                if student:
                    newly_marked = mark_attendance(student[0], status)
                    if newly_marked:
                        icon = "🟡" if status == "Late" else "✅"
                        st.success(f"{icon} **{name}** marked **{status}**! (confidence: {conf:.0f}%)")
                        if status != "Late":
                            st.balloons()
                    else:
                        st.info(f"**{name}** was already marked today.")
                else:
                    st.warning(f"{name} matched but not found in DB. Try re-registering.")

# ── Today's list ───────────────────────────────────────────────────────────
st.divider()
st.subheader("Today's Attendance")
today = get_today_attendance()
if today:
    for row_name, time_str, row_status in today:
        icon = "🟡" if row_status == "Late" else "✅"
        st.write(f"{icon} **{row_name}** — {str(time_str)[:8]}  *{row_status}*")
else:
    st.caption("No one marked present yet today.")
