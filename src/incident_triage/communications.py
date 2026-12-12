"""Drafting the stakeholder update.

Two ways to write it:
- `draft_update_template` -- a fixed, fill-in-the-blanks message. Used in
  demo mode, and as a fallback if the AI call fails.
- `draft_update_ai` -- asks Azure OpenAI to write it, given the same facts.

Both are told the same rule: say what is known, don't guess at a root
cause, and say when the next update is coming.
"""

from __future__ import annotations

from typing import Any, Optional

from incident_triage.escalation import update_cadence_text
from incident_triage.models import SEVERITY_DEFINITIONS, TriageResult


def _facts(result: TriageResult) -> dict[str, str]:
    escalation = result.escalation
    return {
        "severity": result.severity.value,
        "label": SEVERITY_DEFINITIONS[result.severity]["label"],
        "title": result.incident.title,
        "description": result.incident.description,
        "team": escalation.team if escalation else "TBD",
        "cadence": update_cadence_text(result.severity),
    }


def draft_update_template(result: TriageResult) -> str:
    f = _facts(result)
    return (
        f"Subject: [{f['severity']}] {f['title']} - investigating\n"
        f"\n"
        f"What's happening: {f['description']}\n"
        f"Severity: {f['severity']} ({f['label']})\n"
        f"Owner: {f['team']}\n"
        f"Status: Investigating. Root cause not yet confirmed.\n"
        f"Next update: {f['cadence']}."
    )


SYSTEM_PROMPT = (
    "You write short incident status updates for non-technical stakeholders. "
    "Use only the facts given. Do not guess at a root cause. Keep it under 120 "
    "words. Start with a 'Subject:' line that includes the severity in square "
    "brackets. Then cover: what's happening, who is affected, who owns it, "
    "current status, and when the next update is coming."
)


def draft_update_ai(result: TriageResult, client: Any, deployment: str) -> str:
    f = _facts(result)
    facts = "\n".join(f"{k}: {v}" for k, v in f.items())
    response = client.chat.completions.create(
        model=deployment,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": facts},
        ],
        temperature=0.2,
    )
    text = (response.choices[0].message.content or "").strip()
    if not text:
        raise RuntimeError("The AI returned an empty stakeholder update.")
    return text


def draft_update(result: TriageResult, client: Optional[Any] = None, deployment: str = "") -> TriageResult:
    """Return a copy of `result` with `stakeholder_update` filled in.

    With a client, the AI writes it (falling back to the template if that
    call fails). Without one, the template is used.
    """
    text: str
    if client is not None:
        try:
            text = draft_update_ai(result, client, deployment)
        except Exception:  # noqa: BLE001 - a status update must never block triage
            text = draft_update_template(result)
    else:
        text = draft_update_template(result)
    return result.model_copy(update={"stakeholder_update": text})
