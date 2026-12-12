"""The end-to-end flow: classify -> escalate -> draft update, and queue ordering.

Mode selection:
- "rules": the deterministic classifier in `rules.py`. No keys, no network.
- "azure": Azure OpenAI classifies and writes the update.
- "auto" (default): "azure" if all required Azure settings are present,
  otherwise "rules".
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any, Iterable, Optional

from incident_triage.communications import draft_update
from incident_triage.config import azure_is_configured
from incident_triage.escalation import recommend_escalation
from incident_triage.models import Incident, SeverityLevel, TriageResult
from incident_triage.rules import assess, classify_incident_rules

MODES = ("auto", "rules", "azure")

SEVERITY_ORDER = {
    SeverityLevel.SEV1: 0,
    SeverityLevel.SEV2: 1,
    SeverityLevel.SEV3: 2,
    SeverityLevel.SEV4: 3,
}


def resolve_mode(mode: str = "auto") -> str:
    if mode not in MODES:
        raise ValueError(f"Unknown mode {mode!r}; choose one of {', '.join(MODES)}.")
    if mode == "auto":
        return "azure" if azure_is_configured() else "rules"
    return mode


def triage_incident(incident: Incident, mode: str = "auto", client: Optional[Any] = None) -> TriageResult:
    """Classify, route and draft an update for one incident."""
    mode = resolve_mode(mode)
    if mode == "azure":
        # Imported here so demo mode never touches the Azure settings.
        from incident_triage.azure_client import get_azure_openai_client, get_deployment_name
        from incident_triage.classifier import classify_incident

        if client is None:
            client = get_azure_openai_client()
        result = classify_incident(incident, client=client)
        # Category drives routing, which is policy, so it comes from the rules.
        result = result.model_copy(update={"category": assess(incident).category, "mode": "azure"})
        result = recommend_escalation(result)
        return draft_update(result, client=client, deployment=get_deployment_name())

    result = recommend_escalation(classify_incident_rules(incident))
    return draft_update(result)


def prioritise(results: Iterable[TriageResult]) -> list[TriageResult]:
    """Order a queue: most severe first, then oldest first within a level."""
    return sorted(results, key=lambda r: (SEVERITY_ORDER[r.severity], r.incident.timestamp))


def triage_queue(incidents: Iterable[Incident], mode: str = "auto", client: Optional[Any] = None) -> list[TriageResult]:
    """Triage every incident and return them in the order to work them."""
    mode = resolve_mode(mode)
    return prioritise(triage_incident(i, mode=mode, client=client) for i in incidents)


# --- loading incidents -------------------------------------------------------

def _parse(records: list[dict[str, Any]]) -> list[tuple[Incident, Optional[str]]]:
    """Build Incidents; return each with its `expected_severity` label if any."""
    parsed = []
    for record in records:
        record = dict(record)
        expected = record.pop("expected_severity", None)
        parsed.append((Incident(**record), expected))
    return parsed


def load_incidents(path: str | Path) -> list[Incident]:
    """Load incidents from a JSON file holding a list (or a single object)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = [data]
    return [incident for incident, _ in _parse(data)]


def load_sample_incidents(with_labels: bool = False):
    """The bundled sample incidents (made-up, generic examples)."""
    text = resources.files("incident_triage").joinpath("data/sample_incidents.json").read_text(encoding="utf-8")
    parsed = _parse(json.loads(text))
    if with_labels:
        return parsed
    return [incident for incident, _ in parsed]
