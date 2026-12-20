from __future__ import annotations

import os
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from app.models import PlanEvent, PlannerRequest


class PlannerState(TypedDict, total=False):
    request: PlannerRequest
    goals_analysis: dict
    meeting_analysis: dict
    fitness_analysis: dict
    debate: list[str]
    plan: dict


def goals_agent(state: PlannerState) -> dict:
    request = state["request"]
    ranked = sorted(request.goals, key=lambda goal: goal.priority, reverse=True)
    return {
        "goals_analysis": {
            "ranked_goals": [goal.title for goal in ranked],
            "focus_hours": sum(goal.hours_needed for goal in ranked),
        }
    }


def meetings_agent(state: PlannerState) -> dict:
    request = state["request"]
    occupied = {(meeting.day, meeting.start, meeting.end) for meeting in request.meetings}
    return {
        "meeting_analysis": {
            "occupied_slots": sorted(
                [{"day": day, "start": start, "end": end} for day, start, end in occupied],
                key=lambda item: (item["day"], item["start"]),
            )
        }
    }


def fitness_agent(state: PlannerState) -> dict:
    fitness = state["request"].fitness
    preferred = fitness.preferred_days[: fitness.sessions_per_week]
    return {
        "fitness_analysis": {
            "preferred_days": preferred,
            "minutes_per_session": fitness.minutes_per_session,
        }
    }


def _minutes(time: str) -> int:
    hour, minute = map(int, time.split(":"))
    return hour * 60 + minute


def _time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def critic_and_planner(state: PlannerState) -> dict:
    request = state["request"]
    events: list[PlanEvent] = []
    conflicts: list[str] = []
    notes: list[str] = []
    day_order = {
        "Monday": 0,
        "Tuesday": 1,
        "Wednesday": 2,
        "Thursday": 3,
        "Friday": 4,
        "Saturday": 5,
        "Sunday": 6,
    }

    for meeting in request.meetings:
        events.append(
            PlanEvent(
                day=meeting.day,
                start=meeting.start,
                end=meeting.end,
                title=meeting.title,
                category="meeting",
                rationale="Existing calendar commitment.",
            )
        )

    work_start = _minutes(request.working_hours["start"])
    work_end = _minutes(request.working_hours["end"])
    ranking = sorted(request.goals, key=lambda goal: goal.priority, reverse=True)

    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    for day_offset, day in enumerate(weekdays):
        day_meetings = [meeting for meeting in request.meetings if meeting.day.lower() == day.lower()]
        busy = [(_minutes(meeting.start), _minutes(meeting.end)) for meeting in day_meetings]
        ranked_for_day = ranking
        cursor = work_start

        if day in state["fitness_analysis"]["preferred_days"]:
            duration = state["fitness_analysis"]["minutes_per_session"]
            fitness_time = work_end - duration
            overlaps = any(fitness_time < end and work_end > start for start, end in busy)
            if overlaps:
                conflicts.append(f"{day}: fitness block overlaps a meeting")
            else:
                events.append(
                    PlanEvent(
                        day=day,
                        start=_time(fitness_time),
                        end=_time(work_end),
                        title="Fitness session",
                        category="fitness",
                        rationale="Protects recovery and follows the preferred training day.",
                    )
                )
                notes.append(f"{day}: scheduled a {duration}-minute fitness block.")

        for goal in ranked_for_day:
            remaining = max(0, goal.hours_needed - day_offset * 1.5)
            if remaining <= 0:
                continue
            duration = min(90, int(remaining * 60))
            while cursor + duration <= work_end:
                if not any(cursor < end and cursor + duration > start for start, end in busy):
                    break
                cursor += 30
            if cursor + duration <= work_end:
                events.append(
                    PlanEvent(
                        day=day,
                        start=_time(cursor),
                        end=_time(cursor + duration),
                        title=goal.title,
                        category="focus",
                        rationale=f"Priority {goal.priority}; allocated from the goal budget.",
                    )
                )
                cursor += duration + 30
                notes.append(f"{day}: protected {duration} minutes for {goal.title}.")
                break

    debate = [
        f"Goals: focus on {', '.join(state['goals_analysis']['ranked_goals'])}.",
        f"Meetings: {len(request.meetings)} existing commitments must be preserved.",
        f"Fitness: {request.fitness.sessions_per_week} sessions requested.",
        "Critic: plan uses priority ranking and reserves training blocks.",
    ]

    if not request.goals:
        conflicts.append("No goals were provided.")
    if request.fitness.sessions_per_week == 0:
        notes.append("Fitness was intentionally left unscheduled.")

    return {
        "debate": debate,
        "plan": {
            "events": sorted(
                events,
                key=lambda event: (day_order.get(event.day, 7), event.start),
            ),
            "conflicts": conflicts,
            "resolution_notes": notes,
        },
    }


def build_planner_graph():
    graph = StateGraph(PlannerState)
    graph.add_node("goals", goals_agent)
    graph.add_node("meetings", meetings_agent)
    graph.add_node("fitness", fitness_agent)
    graph.add_node("critic_planner", critic_and_planner)
    graph.add_edge(START, "goals")
    graph.add_edge(START, "meetings")
    graph.add_edge(START, "fitness")
    graph.add_edge("goals", "critic_planner")
    graph.add_edge("meetings", "critic_planner")
    graph.add_edge("fitness", "critic_planner")
    graph.add_edge("critic_planner", END)
    return graph.compile()


def optional_llm_review(request: PlannerRequest, debate: list[str]) -> list[str]:
    if not os.getenv("OPENAI_API_KEY"):
        return debate

    model = ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-5-mini"),
        temperature=0.2,
    )
    prompt = (
        "Critique this weekly plan for overbooking and missed priorities. "
        "Reply in three short bullet points. "
        f"Input: {request.model_dump_json()}. "
        f"Draft debate: {' | '.join(debate)}"
    )
    response = model.invoke(
        [
            SystemMessage(content="You are a concise weekly planning critic."),
            HumanMessage(content=prompt),
        ]
    )
    return [str(response.content)]
