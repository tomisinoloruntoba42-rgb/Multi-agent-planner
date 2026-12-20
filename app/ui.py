from __future__ import annotations

import os

import pandas as pd
import requests
import streamlit as st


st.set_page_config(page_title="Weekly Multi-Agent Planner", layout="wide")
st.title("Weekly Multi-Agent Planner")
st.caption("Goals, meetings, and fitness agents debate a weekly schedule.")

api_url = os.getenv("PLANNER_API_URL", "http://127.0.0.1:8000")

with st.sidebar:
    st.header("Plan inputs")
    week_start = st.date_input("Week starting")
    goal_text = st.text_area(
        "Goals",
        "Launch project proposal=Complete the proposal and review draft; priority 5; 6 hours\n"
        "Study Python=Finish two practice sessions; priority 4; 3 hours",
    )
    constraints = st.text_area(
        "Constraints",
        "No evening work",
    ).strip()
    work_start = st.time_input("Work start", value=None)
    work_end = st.time_input("Work end", value=None)

    st.subheader("Fitness")
    sessions = st.slider("Sessions per week", 0, 7, 3)
    minutes = st.slider("Minutes per session", 15, 180, 45)
    preferred = st.multiselect(
        "Preferred days",
        ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        ["Tuesday", "Thursday", "Saturday"],
    )

    st.subheader("Meeting")
    meeting_title = st.text_input("Title", "Team sync")
    meeting_day = st.selectbox(
        "Day",
        ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
    )
    meeting_start = st.text_input("Start", "11:00")
    meeting_end = st.text_input("End", "12:00")


def parse_goals(text: str):
    goals = []
    for line in text.splitlines():
        if not line.strip():
            continue
        title, *details = line.split("=", 1)
        target = details[0] if details else "Complete this goal"
        priority = 3
        hours = 2.0
        for item in target.replace(";", ",").split(","):
            item = item.strip().lower()
            if item.startswith("priority"):
                priority = int(item.split()[-1])
            elif item.endswith("hours"):
                hours = float(item.split()[0])
        goals.append(
            {
                "title": title.strip(),
                "target": target,
                "priority": priority,
                "hours_needed": hours,
            }
        )
    return goals


if st.button("Build weekly plan", type="primary"):
    work_start_value = work_start.strftime("%H:%M") if work_start else "09:00"
    work_end_value = work_end.strftime("%H:%M") if work_end else "17:00"
    payload = {
        "week_start": str(week_start),
        "goals": parse_goals(goal_text),
        "meetings": [
            {
                "title": meeting_title,
                "day": meeting_day,
                "start": meeting_start,
                "end": meeting_end,
            }
        ] if meeting_title else [],
        "fitness": {
            "sessions_per_week": sessions,
            "preferred_days": preferred,
            "minutes_per_session": minutes,
        },
        "working_hours": {
            "start": work_start_value,
            "end": work_end_value,
        },
        "constraints": [item.strip() for item in constraints.splitlines() if item.strip()],
    }

    try:
        response = requests.post(f"{api_url}/plans", json=payload, timeout=60)
        response.raise_for_status()
        plan = response.json()
        st.success("Weekly plan created")

        event_rows = plan["events"]
        if event_rows:
            st.dataframe(pd.DataFrame(event_rows), use_container_width=True, hide_index=True)
        if plan["conflicts"]:
            st.warning("\n".join(f"- {item}" for item in plan["conflicts"]))
        if plan["resolution_notes"]:
            st.subheader("Agent notes")
            for note in plan["resolution_notes"]:
                st.write(f"- {note}")
    except requests.RequestException as exc:
        st.error(f"Could not reach the planner API: {exc}")
