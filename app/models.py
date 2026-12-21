from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Goal(BaseModel):
    title: str
    target: str
    priority: int = Field(default=3, ge=1, le=5)
    hours_needed: float = Field(default=2, ge=0)


class Meeting(BaseModel):
    title: str
    day: str
    start: str
    end: str


class FitnessProfile(BaseModel):
    sessions_per_week: int = Field(default=3, ge=0, le=7)
    preferred_days: list[str] = Field(default_factory=lambda: ["Tuesday", "Thursday", "Saturday"])
    minutes_per_session: int = Field(default=45, ge=15, le=180)


class PlannerRequest(BaseModel):
    week_start: str
    goals: list[Goal]
    meetings: list[Meeting] = Field(default_factory=list)
    fitness: FitnessProfile = Field(default_factory=FitnessProfile)
    working_hours: dict[str, str] = Field(
        default_factory=lambda: {"start": "09:00", "end": "17:00"}
    )
    constraints: list[str] = Field(default_factory=list)

    @field_validator("week_start")
    @classmethod
    def validate_week_start(cls, value: str) -> str:
        if date.fromisoformat(value).weekday() != 0:
            raise ValueError("week_start must be a Monday")
        return value


class PlanEvent(BaseModel):
    day: str
    start: str
    end: str
    title: str
    category: Literal["goal", "meeting", "fitness", "rest", "focus"]
    rationale: str = ""


class WeeklyPlan(BaseModel):
    id: str
    week_start: str
    events: list[PlanEvent]
    conflicts: list[str]
    resolution_notes: list[str]


class CalendarStatus(BaseModel):
    configured: bool
    connected: bool


class CalendarSyncResult(BaseModel):
    plan_id: str
    created: int
    already_synced: int
    links: list[str]
