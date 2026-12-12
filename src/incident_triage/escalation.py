"""Escalation routing: who should own the incident, how fast, and what to check first.

This part is deliberately *not* left to the AI. Severity is a judgment
call, so a model helps there. But "SEV1 means page the on-call now" is
policy, and policy should be predictable and easy to audit. So this file
is a plain lookup: category picks the team, severity picks the urgency
and update cadence, and each category has a short "look here first" list.
"""

from __future__ import annotations

from incident_triage.models import EscalationPath, SeverityLevel, TriageResult

TEAMS = {
    "security": "Security Incident Response",
    "database": "Database On-call",
    "network": "Network / Infrastructure On-call",
    "end_user": "Service Desk",
    "application": "Owning Application Team On-call",
}

URGENCY = {
    SeverityLevel.SEV1: "immediate",
    SeverityLevel.SEV2: "urgent",
    SeverityLevel.SEV3: "standard",
    SeverityLevel.SEV4: "routine",
}

ACTIONS = {
    SeverityLevel.SEV1: "Page on-call now, open an incident bridge, assign an incident commander, notify leadership.",
    SeverityLevel.SEV2: "Page on-call within 15 minutes and notify the service owner.",
    SeverityLevel.SEV3: "Create a ticket in the team's incident queue; handle in working hours.",
    SeverityLevel.SEV4: "Log it in the backlog for routine follow-up.",
}

UPDATE_CADENCE_MINUTES = {
    SeverityLevel.SEV1: 30,
    SeverityLevel.SEV2: 60,
    SeverityLevel.SEV3: 24 * 60,
    SeverityLevel.SEV4: None,
}

FIRST_STEPS = {
    "security": [
        "Contain: isolate affected hosts or disable affected accounts.",
        "Preserve evidence (logs, snapshots) before changing anything.",
        "Rotate any credentials that may be exposed.",
        "Work out the blast radius: which systems and data were reachable.",
    ],
    "database": [
        "Check connection counts and pool saturation.",
        "Check replication lag and storage/disk headroom.",
        "Look for long-running or blocking queries.",
        "Review schema or config changes from the last 24 hours.",
    ],
    "network": [
        "Check DNS resolution and certificate expiry for the affected names.",
        "Look at load balancer health checks and error rates.",
        "Compare against recent firewall, routing or VPN changes.",
        "Test from more than one location to confirm scope.",
    ],
    "end_user": [
        "Confirm the user, device and exact error message.",
        "Check if anyone else on the same team or site sees it.",
        "Try the standard fixes (restart, re-login, cache clear).",
    ],
    "application": [
        "Check deploys and config changes from the last 24 hours; roll back if one lines up.",
        "Read the error rate and latency dashboards to confirm scope.",
        "Check upstream dependencies and their status pages.",
        "Pull recent error logs for the failing endpoint.",
    ],
}

# SEV4 issues outside security don't need an investigation playbook.
LOW_SEVERITY_STEPS = [
    "Reproduce it and capture the exact details (screen, steps, error).",
    "Log it in the owning team's backlog with those details.",
]


def update_cadence_text(severity: SeverityLevel) -> str:
    minutes = UPDATE_CADENCE_MINUTES[severity]
    if minutes is None:
        return "no scheduled updates; close the loop when fixed"
    if minutes < 60:
        return f"every {minutes} minutes"
    if minutes == 60:
        return "every hour"
    return "once a day"


def recommend_escalation(result: TriageResult) -> TriageResult:
    """Fill in `escalation` and `first_steps` on a classified incident."""
    severity = result.severity
    category = result.category if result.category in TEAMS else "application"
    team = TEAMS[category]
    steps = list(FIRST_STEPS[category])
    # Low-severity non-security issues go to the backlog, not a pager.
    if severity == SeverityLevel.SEV4 and category not in ("security", "end_user"):
        team = TEAMS[category].replace(" On-call", "") + " backlog"
        steps = list(LOW_SEVERITY_STEPS)

    rationale = (
        f"{severity.value} {category.replace('_', ' ')} incident. {ACTIONS[severity]} "
        f"Stakeholder updates {update_cadence_text(severity)}."
    )
    return result.model_copy(
        update={
            "category": category,
            "escalation": EscalationPath(team=team, urgency=URGENCY[severity], rationale=rationale),
            "first_steps": steps,
        }
    )
