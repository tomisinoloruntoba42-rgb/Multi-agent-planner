from __future__ import annotations

import json
import os
import uuid

from fastapi import FastAPI, HTTPException

from app.agents import build_planner_graph, optional_llm_review
from app.database import get_plan, initialize_database, list_plans, save_plan
from app.models import PlannerRequest, WeeklyPlan


initialize_database()
app = FastAPI(
    title="Weekly Multi-Agent Planner",
    version="0.1.0",
)
planner_graph = build_planner_graph()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/plans", response_model=WeeklyPlan)
def create_plan(request: PlannerRequest):
    result = planner_graph.invoke({"request": request})
    debate = optional_llm_review(request, result["debate"])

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
