import streamlit as st
import pandas as pd
from logging_config import configure_logging
from database import get_stats, get_today_attendance, get_daily_trend, get_absent_today
from utils import get_recognizer, require_db, check_login, add_logout_button

configure_logging()

st.set_page_config(
    page_title="Smart Attendance System",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    [data-testid="stSidebar"] { background: #1e1b4b; }
    [data-testid="stSidebar"] * { color: #e0e7ff !important; }
    .badge {
        display: inline-block; padding: 2px 10px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600;
        background: #d1fae5; color: #065f46;
    }
    .badge-late {
        display: inline-block; padding: 2px 10px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600;
        background: #fef3c7; color: #92400e;
    }
    .section-header {
        font-size: 1.1rem; font-weight: 600;
        color: #4f46e5; margin-bottom: 0.5rem;
    }
    .absent-chip {
        display: inline-block; padding: 2px 8px; border-radius: 8px;
        background: #fee2e2; color: #991b1b;
        font-size: 0.8rem; margin: 2px;
    }
</style>
""", unsafe_allow_html=True)

# ── init ──────────────────────────────────────────────────────────────────
check_login()
add_logout_button()
require_db()
get_recognizer()  # warm up face model in background

# ── header ────────────────────────────────────────────────────────────────
st.title("🎓 Smart Attendance System")
st.caption("AI-powered face recognition | Use the sidebar to navigate")

# ── metrics ───────────────────────────────────────────────────────────────
stats = get_stats()
total = stats["total_students"]
present = stats["today_present"]
yesterday = stats["yesterday_present"]
absent = total - present
rate = f"{round(present / total * 100)}%" if total else "—"
delta = int(present - yesterday) if total else None

c1, c2, c3, c4 = st.columns(4)
c1.metric("👥 Total Students", total)
c2.metric("✅ Present Today", present, delta=delta, delta_color="normal")
c3.metric("❌ Absent Today", absent)
c4.metric("📈 Attendance Rate", rate)

st.divider()

# ── today's list + absent list + trend chart ──────────────────────────────
left, right = st.columns([1, 2], gap="large")

with left:
    st.markdown('<p class="section-header">📋 Today\'s Attendance</p>', unsafe_allow_html=True)
    today = get_today_attendance()
    if today:
        for name, time_str, status in today:
            col_a, col_b = st.columns([2, 1])
            col_a.write(f"**{name}**")
            badge_cls = "badge-late" if status == "Late" else "badge"
            label = f"{str(time_str)[:8]} {'🟡' if status == 'Late' else ''}"
            col_b.markdown(f"<span class='{badge_cls}'>{label.strip()}</span>", unsafe_allow_html=True)
    else:
        st.info("No attendance recorded today yet.\n\nGo to **📷 Mark Attendance** to get started.")

    absent_names = get_absent_today()
    if absent_names:
        st.markdown('<p class="section-header" style="margin-top:1.2rem">❌ Not Yet Marked</p>', unsafe_allow_html=True)
        chips = " ".join(f"<span class='absent-chip'>{n}</span>" for n in absent_names)
        st.markdown(chips, unsafe_allow_html=True)

with right:
    st.markdown('<p class="section-header">📊 Attendance Trend — Last 14 Days</p>', unsafe_allow_html=True)
    trend = get_daily_trend(14)
    if trend:
        df = pd.DataFrame(trend, columns=["Date", "Students Present"])
        df["Date"] = pd.to_datetime(df["Date"])
        st.bar_chart(df.set_index("Date"), width='stretch')
    else:
        st.info("No trend data yet.")
