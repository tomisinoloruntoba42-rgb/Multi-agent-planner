from __future__ import annotations

import logging
import uuid
from datetime import date

from fastapi import FastAPI, HTTPException
from google.auth.exceptions import OAuthError
from openai import OpenAIError
import requests

from app.agents import build_planner_graph, optional_llm_review
from app.database import get_plan, initialize_database, list_plans, save_plan
from app.google_calendar import (
    CalendarAuthorizationError,
    CalendarNotConnectedError,
    calendar_status,
    connect_google_calendar,
    list_week_events,
    sync_plan_to_calendar,
)
from app.models import (
    CalendarStatus,
    CalendarSyncResult,
    Meeting,
    PlannerRequest,
    WeeklyPlan,
)


initialize_database()
logger = logging.getLogger(__name__)
app = FastAPI(
    title="Weekly Multi-Agent Planner",
    version="0.1.0",
)
planner_graph = build_planner_graph()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/calendar/status", response_model=CalendarStatus)
def get_calendar_status():
    return calendar_status()


@app.post("/calendar/connect", response_model=CalendarStatus)
def connect_calendar():
    try:
        connect_google_calendar()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OAuthError as exc:
        raise HTTPException(
            status_code=400,
            detail="Google Calendar authorization was not completed.",
        ) from exc
    return calendar_status()


@app.get("/calendar/events", response_model=list[Meeting])
def get_calendar_events(week_start: date):
    if week_start.weekday() != 0:
        raise HTTPException(status_code=422, detail="week_start must be a Monday")
    try:
        return list_week_events(week_start)
    except CalendarNotConnectedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CalendarAuthorizationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 502
        raise HTTPException(
            status_code=502,
            detail=f"Google Calendar request failed with status {status}.",
        ) from exc
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not reach the Google Calendar API.",
        ) from exc


@app.post("/plans", response_model=WeeklyPlan)
def create_plan(request: PlannerRequest):
    result = planner_graph.invoke({"request": request})
    try:
        debate = optional_llm_review(request, result["debate"])
    except OpenAIError as exc:
        logger.warning(
            "OpenAI review failed; returning the deterministic plan (%s)",
            type(exc).__name__,
        )
        debate = [
            "OpenAI review unavailable; a deterministic plan was returned. "
            "Check OPENAI_MODEL and API access."
        ]

    plan_id = str(uuid.uuid4())
    plan = WeeklyPlan(
        id=plan_id,
        week_start=request.week_start,
        events=result["plan"]["events"],
        conflicts=result["plan"]["conflicts"],
        resolution_notes=result["plan"]["resolution_notes"] + debate,
    )
    save_plan(plan.id, plan.week_start, plan.model_dump_json())
    return plan


@app.get("/plans", response_model=list[dict])
def get_plans():
    return list_plans()


@app.get("/plans/{plan_id}", response_model=WeeklyPlan)
def read_plan(plan_id: str):
    raw = get_plan(plan_id)
    if raw is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return WeeklyPlan.model_validate_json(raw)


@app.post("/plans/{plan_id}/calendar-sync", response_model=CalendarSyncResult)
def sync_plan(plan_id: str):
    raw = get_plan(plan_id)
    if raw is None:
        raise HTTPException(status_code=404, detail="Plan not found")

    plan = WeeklyPlan.model_validate_json(raw)
    try:
        return sync_plan_to_calendar(plan)
    except CalendarNotConnectedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CalendarAuthorizationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 502
        raise HTTPException(
            status_code=502,
            detail=f"Google Calendar request failed with status {status}.",
        ) from exc
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not reach the Google Calendar API.",
        ) from exc
