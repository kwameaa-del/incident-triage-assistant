"""Core data model for the Incident Triage & Escalation Assistant.

Nothing in this file talks to Azure OpenAI or makes any AI calls. It only
defines the *shape* of the data every later phase will pass around:
an Incident coming in, and a TriageResult (severity + escalation +
reasoning) coming out. Getting this right first means every later phase
builds on a stable foundation instead of improvising its own format.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class SeverityLevel(str, Enum):
    """The four severity levels used to triage an incident.

    These are Kwame's real, working definitions — not placeholders — so
    the classifier built in a later phase is graded against genuine
    judgment calls, not something invented for this project.
    """

    SEV1 = "SEV1"
    SEV2 = "SEV2"
    SEV3 = "SEV3"
    SEV4 = "SEV4"


# The full definition behind each level, kept as a single source of
# truth. Later phases (especially the classifier's prompt in Phase 3)
# will reuse this dictionary directly rather than re-describing severity
# in a second place where it could drift out of sync.
SEVERITY_DEFINITIONS: dict[SeverityLevel, dict[str, Any]] = {
    SeverityLevel.SEV1: {
        "label": "Critical",
        "criteria": [
            "Widespread or business-critical impact",
            "Complete outage, active security compromise, or immediate safety concern",
            "No reasonable workaround",
            "Requires immediate response and continuous coordination",
        ],
    },
    SeverityLevel.SEV2: {
        "label": "High",
        "criteria": [
            "Significant impact affecting an important service or multiple users",
            "Major degradation or confirmed security concern",
            "Workaround is unavailable, unreliable, or difficult to apply",
            "Requires urgent escalation and frequent stakeholder updates",
        ],
    },
    SeverityLevel.SEV3: {
        "label": "Moderate",
        "criteria": [
            "Limited or localized impact",
            "Service remains partially functional",
            "A practical workaround exists",
            "Can be handled through the standard incident process with scheduled updates",
        ],
    },
    SeverityLevel.SEV4: {
        "label": "Low",
        "criteria": [
            "Minimal operational impact",
            "Single-user, informational, cosmetic, or low-risk issue",
            "No immediate security or availability concern",
            "Can be tracked and addressed through routine work",
        ],
    },
}


class Incident(BaseModel):
    """A single incident report, as it would arrive from some source
    system (a monitoring tool, a ticket queue, a manual report, etc.)."""

    id: str
    title: str
    description: str
    source_system: str
    timestamp: datetime
    # Deliberately a loose, open-ended bag of extra data (error codes,
    # affected hosts, alert payloads — whatever a given source system
    # happens to send). Kept flexible here on purpose, since locking
    # this down too early would force every future source system to
    # match one rigid shape.
    raw_signals: dict[str, Any] = Field(default_factory=dict)


class EscalationPath(BaseModel):
    """Where an incident should go, and why. Built in full in Phase 4 —
    this shape just needs to exist now so TriageResult below has
    somewhere to put it."""

    team: str
    urgency: str
    rationale: str


class TriageResult(BaseModel):
    """The end-to-end output: the original incident, its assigned
    severity, why that severity was assigned, and (once Phase 4 exists)
    where it should be escalated."""

    incident: Incident
    severity: SeverityLevel
    severity_reasoning: str
    # Optional on purpose: Phase 3 (classification) will produce a
    # TriageResult with just severity + reasoning filled in. Phase 4
    # (escalation routing) fills in `escalation` afterward. Defining the
    # field as optional now means this class doesn't need to change
    # shape later — Phase 4 just populates a field that already exists.
    escalation: Optional[EscalationPath] = None
    # Which kind of incident this is (security, database, network,
    # end_user, application). Used to pick the escalation team.
    category: str = "application"
    # The first few things a responder should look at, in order.
    first_steps: list[str] = Field(default_factory=list)
    # A ready-to-send stakeholder update, drafted after escalation.
    stakeholder_update: Optional[str] = None
    # "rules" (demo, no keys) or "azure" (Azure OpenAI).
    mode: str = "rules"
