from datetime import datetime
from unittest.mock import patch

import pytest

from app.google_calendar import (
    _event_key,
    calendar_event_to_meetings,
    make_google_event,
    sync_plan_to_calendar,
)
from app.models import PlanEvent, PlannerRequest, WeeklyPlan


def test_all_day_event_blocks_the_full_calendar_day():
    meetings = calendar_event_to_meetings(
        {
            "summary": "Public holiday",
            "start": {"date": "2026-12-21"},
            "end": {"date": "2026-12-22"},
        }
    )

    assert len(meetings) == 1
    assert meetings[0].day == "Monday"
    assert meetings[0].start == "00:00"
    assert meetings[0].end == "23:59"


def test_timed_event_is_converted_to_the_machine_local_time():
    value = "2026-12-21T09:30:00+01:00"
    expected = datetime.fromisoformat(value).astimezone()
    meetings = calendar_event_to_meetings(
        {
            "summary": "Planning meeting",
            "start": {"dateTime": value},
            "end": {"dateTime": "2026-12-21T10:15:00+01:00"},
        }
    )

    assert len(meetings) == 1
    assert meetings[0].day == expected.strftime("%A")
    assert meetings[0].start == expected.strftime("%H:%M")


def test_plan_event_maps_to_a_calendar_event_on_its_weekday():
    plan = WeeklyPlan(
        id="plan-123",
        week_start="2026-12-21",
        events=[],
        conflicts=[],
        resolution_notes=[],
    )
    event = PlanEvent(
        day="Tuesday",
        start="09:00",
        end="10:00",
        title="Deep work",
        category="focus",
        rationale="Priority goal",
    )

    google_event = make_google_event(plan, event)

    assert google_event["summary"] == "Deep work"
    assert google_event["start"]["dateTime"].startswith("2026-12-22T09:00:00")
    assert google_event["extendedProperties"]["private"]["weeklyPlannerPlanId"] == plan.id


def test_plan_start_must_be_monday():
    with pytest.raises(ValueError, match="week_start must be a Monday"):
        PlannerRequest(week_start="2026-12-22", goals=[])


def test_sync_skips_events_already_present_in_google_calendar():
    plan_event = PlanEvent(
        day="Tuesday",
        start="09:00",
        end="10:00",
        title="Deep work",
        category="focus",
        rationale="Priority goal",
    )
    plan = WeeklyPlan(
        id="plan-123",
        week_start="2026-12-21",
        events=[plan_event],
        conflicts=[],
        resolution_notes=[],
    )
    already_created = {
        "extendedProperties": {
            "private": {
                "weeklyPlannerEventKey": _event_key(plan.id, plan_event),
            }
        }
    }

    with (
        patch("app.google_calendar._calendar_credentials", return_value=object()),
        patch("app.google_calendar._list_events", side_effect=[[], [already_created]]),
        patch(
            "app.google_calendar._authorized_request",
            return_value={"htmlLink": "https://calendar.google.com/event"},
        ) as request,
    ):
        first_sync = sync_plan_to_calendar(plan)
        second_sync = sync_plan_to_calendar(plan)

    assert first_sync["created"] == 1
    assert second_sync["created"] == 0
    assert second_sync["already_synced"] == 1
    assert request.call_count == 1
