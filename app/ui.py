from __future__ import annotations

import os
from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st


st.set_page_config(page_title="Weekly Multi-Agent Planner", layout="wide")
st.title("Weekly Multi-Agent Planner")
st.caption("Goals, meetings, and fitness agents debate a weekly schedule.")

api_url = os.getenv("PLANNER_API_URL", "http://127.0.0.1:8001")

with st.sidebar:
    st.header("Plan inputs")
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    week_start = st.date_input("Week starting (Monday)", value=monday)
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
        ["Monday", "Tuesday", "Wednesday", "Thursday",
            "Friday", "Saturday", "Sunday"],
        ["Tuesday", "Thursday", "Saturday"],
    )

    st.subheader("Meeting")
    meeting_title = st.text_input("Title", "Team sync")
    meeting_day = st.selectbox(
        "Day",
        ["Monday", "Tuesday", "Wednesday", "Thursday",
            "Friday", "Saturday", "Sunday"],
    )
    meeting_start = st.text_input("Start", "11:00")
    meeting_end = st.text_input("End", "12:00")

    st.subheader("Google Calendar")
    try:
        calendar_status_response = requests.get(
            f"{api_url}/calendar/status",
            timeout=5,
        )
        calendar_status_response.raise_for_status()
        calendar_status = calendar_status_response.json()
    except requests.HTTPError as exc:
        calendar_status = None
        status_code = exc.response.status_code if exc.response is not None else 0
        if status_code == 404:
            st.warning(
                "The API is running, but it has no Calendar routes yet. "
                "Restart it to load the Calendar sync changes."
            )
            st.code("python -m uvicorn app.main:app --reload --env-file .env --port 8001")
        else:
            st.error(f"Calendar status returned HTTP {status_code}: {exc}")
    except requests.RequestException as exc:
        calendar_status = None
        st.caption(f"Cannot reach the planner API at {api_url}: {exc}")

    if calendar_status and not calendar_status["configured"]:
        st.caption("Add a Google OAuth desktop client file as credentials.json.")
    elif calendar_status and calendar_status["connected"]:
        st.success("Google Calendar connected")
        if st.button("Import this week's calendar events"):
            try:
                response = requests.get(
                    f"{api_url}/calendar/events",
                    params={"week_start": str(week_start)},
                    timeout=60,
                )
                response.raise_for_status()
                st.session_state["calendar_meetings"] = response.json()
                st.session_state["calendar_meetings_week"] = str(week_start)
                st.rerun()
            except requests.RequestException as exc:
                st.error(f"Could not import calendar events: {exc}")
    elif calendar_status:
        if st.button("Connect Google Calendar"):
            try:
                with st.spinner("Complete Google authorization in your browser..."):
                    response = requests.post(
                        f"{api_url}/calendar/connect",
                        timeout=300,
                    )
                response.raise_for_status()
                st.success("Google Calendar connected.")
                st.rerun()
            except requests.RequestException as exc:
                detail = exc.response.text if exc.response is not None else str(
                    exc)
                st.error(f"Could not connect Google Calendar: {detail}")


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


def api_error(response: requests.Response) -> str:
    try:
        return str(response.json().get("detail", response.text))
    except ValueError:
        return response.text


if st.button("Build weekly plan", type="primary"):
    work_start_value = work_start.strftime("%H:%M") if work_start else "09:00"
    work_end_value = work_end.strftime("%H:%M") if work_end else "17:00"
    manual_meetings = [
        {
            "title": meeting_title,
            "day": meeting_day,
            "start": meeting_start,
            "end": meeting_end,
        }
    ] if meeting_title else []
    imported_meetings = (
        st.session_state.get("calendar_meetings", [])
        if st.session_state.get("calendar_meetings_week") == str(week_start)
        else []
    )
    meetings = manual_meetings + imported_meetings
    meetings = list(
        {
            (item["title"], item["day"], item["start"], item["end"]): item
            for item in meetings
        }.values()
    )
    payload = {
        "week_start": str(week_start),
        "goals": parse_goals(goal_text),
        "meetings": meetings,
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
        st.session_state["current_plan"] = response.json()
        st.success("Weekly plan created")
    except requests.RequestException as exc:
        detail = api_error(
            exc.response) if exc.response is not None else str(exc)
        st.error(f"Could not create the plan: {detail}")


if st.session_state.get("calendar_meetings_week") == str(week_start):
    imported_count = len(st.session_state.get("calendar_meetings", []))
    st.caption(f"Imported {imported_count} calendar event(s) for this week.")


plan = st.session_state.get("current_plan")
if plan:
    st.header("Weekly plan")
    event_rows = plan["events"]
    if event_rows:
        st.dataframe(pd.DataFrame(event_rows),
                     use_container_width=True, hide_index=True)
    if plan["conflicts"]:
        st.warning("\n".join(f"- {item}" for item in plan["conflicts"]))
    if plan["resolution_notes"]:
        st.subheader("Agent notes")
        for note in plan["resolution_notes"]:
            st.write(f"- {note}")

    if calendar_status and calendar_status["connected"]:
        if st.button("Add plan events to Google Calendar"):
            try:
                response = requests.post(
                    f"{api_url}/plans/{plan['id']}/calendar-sync",
                    timeout=120,
                )
                response.raise_for_status()
                sync_result = response.json()
                st.success(
                    f"Added {sync_result['created']} event(s); "
                    f"{sync_result['already_synced']} were already synced."
                )
                for link in sync_result["links"]:
                    st.link_button("Open calendar event", link)
            except requests.RequestException as exc:
                detail = api_error(
                    exc.response) if exc.response is not None else str(exc)
                st.error(f"Could not sync plan to Google Calendar: {detail}")
