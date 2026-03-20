from datetime import date, timedelta

import pandas as pd
import streamlit as st

from database import get_attendance_report, get_students, delete_attendance_record
from utils import require_db, check_login, add_logout_button, get_current_role

st.set_page_config(page_title="Attendance Report", page_icon="📊", layout="wide")
st.title("📊 Attendance Report")

check_login()
add_logout_button()
require_db()

_tabs = ["📊 Report & Export"]
if get_current_role() == "admin":
    _tabs.append("✏️ Correct Records")
_tab_results = st.tabs(_tabs)
tab_report = _tab_results[0]
tab_correct = _tab_results[1] if len(_tab_results) > 1 else None

# ── REPORT TAB ────────────────────────────────────────────────────────────
with tab_report:
    with st.expander("🔍 Filters", expanded=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            date_from = st.date_input("From", value=date.today() - timedelta(days=30), key="r_from")
        with c2:
            date_to = st.date_input("To", value=date.today(), key="r_to")
        with c3:
            students = get_students()
            name_map = {s[1]: s[0] for s in students}
            choice = st.selectbox("Student", ["All students"] + list(name_map.keys()))
            filter_sid = name_map.get(choice) if choice != "All students" else None

    rows = get_attendance_report(date_from, date_to, filter_sid)

    if not rows:
        st.info("No records found for the selected filters.")
    else:
        # rows: (id, name, date, time, status)
        df = pd.DataFrame(rows, columns=["ID", "Name", "Date", "Time", "Status"])
        df["Date"] = pd.to_datetime(df["Date"])

        unique_days = df["Date"].nunique()
        avg_per_day = round(len(df) / unique_days, 1) if unique_days else 0
        late_count = (df["Status"] == "Late").sum()

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Records", len(df))
        m2.metric("Unique Students", df["Name"].nunique())
        m3.metric("Days in Range", unique_days)
        m4.metric("Avg Present / Day", avg_per_day)
        m5.metric("Late Arrivals", int(late_count))

        st.divider()

        st.subheader("Daily Attendance Count")
        daily = df.groupby("Date").size().reset_index(name="Count")
        st.bar_chart(daily.set_index("Date"), width='stretch')

        st.subheader("Records")
        display = df.drop(columns=["ID"]).sort_values(
            ["Date", "Time"], ascending=[False, False]
        ).reset_index(drop=True)
        st.dataframe(display, width='stretch', hide_index=True)

        csv = display.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇️ Export as CSV",
            data=csv,
            file_name=f"attendance_{date_from}_{date_to}.csv",
            mime="text/csv",
        )

# ── CORRECTION TAB (admin only) ───────────────────────────────────────────
if tab_correct is not None:
    with tab_correct:
        st.subheader("Delete Incorrect Records")
        st.caption("Remove a wrongly-marked attendance entry. This cannot be undone.")

        with st.expander("🔍 Filters", expanded=True):
            cc1, cc2 = st.columns(2)
            with cc1:
                c_from = st.date_input("From", value=date.today() - timedelta(days=7), key="c_from")
            with cc2:
                c_to = st.date_input("To", value=date.today(), key="c_to")

        rows2 = get_attendance_report(c_from, c_to)

        if not rows2:
            st.info("No records in this range.")
        else:
            df2 = pd.DataFrame(rows2, columns=["ID", "Name", "Date", "Time", "Status"])

            for _, row in df2.iterrows():
                ca, cb, cc, cd, ce = st.columns([2, 2, 2, 2, 1])
                ca.write(f"**{row['Name']}**")
                cb.write(str(row["Date"])[:10])
                cc.write(str(row["Time"])[:8])
                cd.write(row["Status"])
                if ce.button("🗑️", key=f"del_att_{row['ID']}"):
                    delete_attendance_record(int(row["ID"]))
                    st.success(f"Deleted record for {row['Name']} on {str(row['Date'])[:10]}.")
                    st.rerun()
