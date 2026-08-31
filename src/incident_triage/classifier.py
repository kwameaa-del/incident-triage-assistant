"""Severity classification: asking the AI to assign a SEV1-4 level.

This is the first place in the project that actually calls Azure OpenAI.
Everything before this phase (the data model, the client wrapper) was
plumbing; this file is where it gets used for real.

The prompt sent to the AI is built directly from `SEVERITY_DEFINITIONS`
in `models.py` -- the same dictionary the tests check against -- rather
than a second, separately-written description of what each severity
level means. That way there's exactly one place defining what "SEV2"
means, and the AI's instructions can never quietly drift out of sync
with it.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from incident_triage.azure_client import get_azure_openai_client, get_deployment_name
from incident_triage.models import (
    SEVERITY_DEFINITIONS,
    Incident,
    SeverityLevel,
    TriageResult,
)


def build_system_prompt() -> str:
    """Build the AI's instructions from the real severity definitions.

    Generated fresh from `SEVERITY_DEFINITIONS` every time, instead of
    being a fixed block of text -- if the definitions in models.py ever
    change, this prompt changes with them automatically.
    """
    lines = [
        "You are an incident triage assistant. Read the incident described "
        "by the user and classify it into exactly one of the severity "
        "levels below, based strictly on the criteria given -- do not "
        "invent criteria that aren't listed.",
        "",
        "Respond with a JSON object containing exactly two keys:",
        '  "severity": one of "SEV1", "SEV2", "SEV3", "SEV4"',
        '  "reasoning": a short explanation (1-3 sentences) of why that '
        "level applies, referencing the specific criteria that matched.",
        "",
        "Severity levels:",
        "",
    ]
    for level in SeverityLevel:
        definition = SEVERITY_DEFINITIONS[level]
        lines.append(f"{level.value} ({definition['label']}):")
        for criterion in definition["criteria"]:
            lines.append(f"  - {criterion}")
        lines.append("")
    return "\n".join(lines)


def build_incident_prompt(incident: Incident) -> str:
    """Turn one Incident into the plain-text description the AI reads."""
    lines = [
        f"Incident ID: {incident.id}",
        f"Title: {incident.title}",
        f"Description: {incident.description}",
        f"Source system: {incident.source_system}",
        f"Reported at: {incident.timestamp.isoformat()}",
    ]
    if incident.raw_signals:
        lines.append("Additional signals:")
        for key, value in incident.raw_signals.items():
            lines.append(f"  - {key}: {value}")
    return "\n".join(lines)


def classify_incident(incident: Incident, client: Optional[Any] = None) -> TriageResult:
    """Ask the AI to assign a severity level to one incident.

    `client` can be supplied directly (tests do this, with a fake
    stand-in that needs no real Azure resource); if omitted, a real
    client is built from the environment via `get_azure_openai_client()`.
    """
    if client is None:
        client = get_azure_openai_client()

    response = client.chat.completions.create(
        model=get_deployment_name(),
        messages=[
            {"role": "system", "content": build_system_prompt()},
            {"role": "user", "content": build_incident_prompt(incident)},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )

    raw_content = response.choices[0].message.content

    try:
        parsed = json.loads(raw_content)
        severity = SeverityLevel(parsed["severity"])
        reasoning = parsed["reasoning"]
    except (json.JSONDecodeError, KeyError, ValueError) as exc:
        raise RuntimeError(
            "Could not parse a valid severity classification from the "
            f"AI's response: {raw_content!r}"
        ) from exc

    return TriageResult(
        incident=incident,
        severity=severity,
        severity_reasoning=reasoning,
    )
