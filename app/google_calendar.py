from __future__ import annotations

import hashlib
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
import requests

from app.models import Meeting, PlanEvent, WeeklyPlan


SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
PROJECT_ROOT = Path(__file__).resolve().parent.parent
TOKEN_PATH = PROJECT_ROOT / "token.json"
EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


class CalendarNotConnectedError(Exception):
    pass


class CalendarAuthorizationError(Exception):
    pass


def _client_secrets_path() -> Path:
    configured_path = Path(os.getenv("GOOGLE_OAUTH_CLIENT_FILE", "credentials.json"))
    if not configured_path.is_absolute():
        configured_path = PROJECT_ROOT / configured_path
    return configured_path


def calendar_status() -> dict[str, bool]:
    return {
        "configured": _client_secrets_path().is_file(),
        "connected": TOKEN_PATH.is_file(),
    }


def connect_google_calendar() -> None:
    client_secrets = _client_secrets_path()
    if not client_secrets.is_file():
        raise FileNotFoundError(
            "Google OAuth client file is missing. Add credentials.json to the project root."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), SCOPES)
    credentials = flow.run_local_server(
        host="localhost",
        port=0,
        open_browser=True,
        prompt="consent",
    )
    TOKEN_PATH.write_text(credentials.to_json(), encoding="utf-8")


def _calendar_credentials() -> Credentials:
    if not TOKEN_PATH.is_file():
        raise CalendarNotConnectedError("Connect a Google Calendar account first.")

    try:
        credentials = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
    except (OSError, ValueError) as exc:
        raise CalendarAuthorizationError(
            "The saved Google Calendar authorization is invalid. Reconnect your account."
        ) from exc

    if not credentials.has_scopes(SCOPES):
        raise CalendarAuthorizationError(
            "Google Calendar permissions changed. Reconnect your account to grant access."
        )

    if credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except RefreshError as exc:
            raise CalendarAuthorizationError(
                "Google Calendar authorization expired. Reconnect your account."
            ) from exc
        TOKEN_PATH.write_text(credentials.to_json(), encoding="utf-8")

    if not credentials.valid:
        raise CalendarAuthorizationError(
            "Google Calendar authorization is no longer valid. Reconnect your account."
        )

    return credentials


def _authorized_request(
    method: str,
    url: str,
    credentials: Credentials,
    **kwargs: Any,
) -> dict[str, Any]:
    headers = kwargs.pop("headers", {})
    headers["Authorization"] = f"Bearer {credentials.token}"
    response = requests.request(method, url, headers=headers, timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()


def _list_events(
    credentials: Credentials,
    params: dict[str, Any],
) -> list[dict[str, Any]]:
    items = []
    page_params = dict(params)
    while True:
        response = _authorized_request("GET", EVENTS_URL, credentials, params=page_params)
        items.extend(response.get("items", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            return items
        page_params["pageToken"] = page_token


def _as_local_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.astimezone()


def calendar_event_to_meetings(event: dict[str, Any]) -> list[Meeting]:
    start = event.get("start", {})
    end = event.get("end", {})
    title = event.get("summary") or "Busy"

    if "date" in start and "date" in end:
        first_day = date.fromisoformat(start["date"])
        end_day = date.fromisoformat(end["date"])
        meetings = []
        current_day = first_day
        while current_day < end_day:
            meetings.append(
                Meeting(
                    title=title,
                    day=current_day.strftime("%A"),
                    start="00:00",
                    end="23:59",
                )
            )
            current_day += timedelta(days=1)
        return meetings

    if "dateTime" not in start or "dateTime" not in end:
        return []

    start_at = _as_local_datetime(start["dateTime"])
    end_at = _as_local_datetime(end["dateTime"])
    if end_at <= start_at:
        return []

    meetings = []
    current_day = start_at.date()
    while current_day <= end_at.date():
        day_start = datetime.combine(current_day, time.min, tzinfo=start_at.tzinfo)
        day_end = day_start + timedelta(days=1)
        segment_start = max(start_at, day_start)
        segment_end = min(end_at, day_end)
        if segment_start < segment_end:
            meetings.append(
                Meeting(
                    title=title,
                    day=current_day.strftime("%A"),
                    start=segment_start.strftime("%H:%M"),
                    end=segment_end.strftime("%H:%M"),
                )
            )
        current_day += timedelta(days=1)
    return meetings


def list_week_events(week_start: date) -> list[Meeting]:
    credentials = _calendar_credentials()
    week_end = week_start + timedelta(days=7)
    time_min = datetime.combine(week_start, time.min).astimezone().isoformat()
    time_max = datetime.combine(week_end, time.min).astimezone().isoformat()
    events = _list_events(
        credentials,
        {
            "timeMin": time_min,
            "timeMax": time_max,
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": 2500,
        },
    )
    meetings = []
    for event in events:
        meetings.extend(calendar_event_to_meetings(event))
    return meetings


def _event_key(plan_id: str, event: PlanEvent) -> str:
    content = "|".join(
        (plan_id, event.day, event.start, event.end, event.title, event.category)
    )
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def make_google_event(plan: WeeklyPlan, event: PlanEvent) -> dict[str, Any]:
    day_offsets = {
        "Monday": 0,
        "Tuesday": 1,
        "Wednesday": 2,
        "Thursday": 3,
        "Friday": 4,
        "Saturday": 5,
        "Sunday": 6,
    }
    offset = day_offsets.get(event.day)
    if offset is None:
        raise ValueError(f"Unknown plan event day: {event.day}")

    event_date = date.fromisoformat(plan.week_start) + timedelta(days=offset)
    start_at = datetime.combine(event_date, time.fromisoformat(event.start))
    end_at = datetime.combine(event_date, time.fromisoformat(event.end))
    if end_at <= start_at:
        raise ValueError(f"Plan event must end after it starts: {event.title}")

    return {
        "summary": event.title,
        "description": f"Weekly planner: {event.category}. {event.rationale}".strip(),
        "start": {"dateTime": start_at.astimezone().isoformat()},
        "end": {"dateTime": end_at.astimezone().isoformat()},
        "extendedProperties": {
            "private": {
                "weeklyPlannerPlanId": plan.id,
                "weeklyPlannerEventKey": _event_key(plan.id, event),
            }
        },
    }


def sync_plan_to_calendar(plan: WeeklyPlan) -> dict[str, Any]:
    credentials = _calendar_credentials()
    plan_start = date.fromisoformat(plan.week_start)
    plan_end = plan_start + timedelta(days=7)
    time_min = datetime.combine(plan_start, time.min).astimezone().isoformat()
    time_max = datetime.combine(plan_end, time.min).astimezone().isoformat()
    existing_events = _list_events(
        credentials,
        {
            "timeMin": time_min,
            "timeMax": time_max,
            "singleEvents": "true",
            "maxResults": 2500,
            "privateExtendedProperty": f"weeklyPlannerPlanId={plan.id}",
        },
    )
    existing_keys = {
        event.get("extendedProperties", {}).get("private", {}).get("weeklyPlannerEventKey")
        for event in existing_events
    }

    created = 0
    already_synced = 0
    links = []
    for event in plan.events:
        if event.category == "meeting":
            continue
        key = _event_key(plan.id, event)
        if key in existing_keys:
            already_synced += 1
            continue

        result = _authorized_request(
            "POST",
            EVENTS_URL,
            credentials,
            json=make_google_event(plan, event),
        )
        existing_keys.add(key)
        created += 1
        if result.get("htmlLink"):
            links.append(result["htmlLink"])

    return {
        "plan_id": plan.id,
        "created": created,
        "already_synced": already_synced,
        "links": links,
    }
