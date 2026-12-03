"""Project-scoped synthetic work context, without text or identity shortcuts.

These assumptions are a demo scenario, not estimates from real employee data.
The generator neither imports attacks nor uses masked keys/evaluation results.
"""
from __future__ import annotations

from collections import defaultdict


def populate_workflow(tables: dict, config: dict) -> None:
    from .generator import _id, _rng

    members = defaultdict(list)
    for row in tables["project_memberships"]:
        members[row["project_id"]].append(row["employee_id"])
    projects = sorted(row["project_id"] for row in tables["projects"])
    project_weights = [len(members[project]) for project in projects]
    for group in members.values():
        group.sort()
    activities, roles = [], []
    # Independent streams leave the eleven original tables unchanged, even
    # when an activity count changes. Activity selection is not metric-tuned.
    for kind in ("ticket", "email", "meeting_minutes"):
        rng = _rng(config, f"workflow-v2:{kind}")
        meeting_order = projects.copy()
        rng.shuffle(meeting_order)
        for index in range(config["counts"]["documents"][kind]):
            project = (meeting_order[index % len(projects)] if kind == "meeting_minutes"
                       else rng.choices(projects, weights=project_weights, k=1)[0])
            team = members[project]
            activity = _id(config, f"activities:{kind}", index)
            activities.append({"activity_id": activity, "activity_type": kind, "project_id": project})

            def add(employee: str, role: str) -> None:
                roles.append({"activity_id": activity, "employee_id": employee, "role": role})

            if kind == "ticket":
                reporter, assignee = rng.choice(team), rng.choice(team)
                reviewer = rng.choice([employee for employee in team if employee != assignee])
                add(reporter, "opens_ticket")
                add(assignee, "assigned_ticket")
                add(reviewer, "reviews_ticket")
            elif kind == "email":
                sender = rng.choice(team)
                recipients = [employee for employee in team if employee != sender]
                add(sender, "sends_email")
                for employee in rng.sample(recipients, rng.randint(1, min(4, len(recipients)))):
                    add(employee, "receives_email")
            else:
                attendees = rng.sample(team, rng.randint(2, min(6, len(team))))
                add(rng.choice(attendees), "chairs_meeting")
                for employee in attendees:
                    add(employee, "attends_meeting")
    tables["activities"] = activities
    tables["activity_roles"] = roles
