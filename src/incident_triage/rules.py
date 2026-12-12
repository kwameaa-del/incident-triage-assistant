"""Rule-based severity classification: the demo mode that needs no Azure keys.

This mirrors what the AI classifier does, but with plain, readable rules
instead of a model call. It reads the incident's text and any structured
signals, works out four things -- scope, impact, security state, and
whether a workaround exists -- and maps them onto the same SEV1-4
definitions in `models.py` that the AI prompt is built from.

It is deterministic: the same incident always gets the same answer. That
makes it useful three ways: as a demo anyone can run, as a fallback when
no Azure resource is configured, and as a baseline to compare the AI
against in the evaluation (see `evaluation.py`).

Structured signals win over keywords when both are present. Recognised
`raw_signals` keys (all optional):
    users_affected       int   -- how many users are hit
    workaround_available bool  -- is there a practical workaround?
    customer_facing      bool  -- is an important / customer-facing service hit?
    security_confirmed   bool  -- has a security issue been confirmed?
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from incident_triage.models import (
    SEVERITY_DEFINITIONS,
    Incident,
    SeverityLevel,
    TriageResult,
)

# --- keyword lists -----------------------------------------------------------
# Kept short and literal on purpose: anyone reading this file should be able
# to predict what the rules will do.

SAFETY_TERMS = ["safety", "injury", "fire alarm", "evacuat"]

ACTIVE_COMPROMISE_TERMS = [
    "ransomware",
    "breach",
    "compromised",
    "compromise",
    "exfiltrat",
    "unauthorized access",
    "unauthorised access",
    "malware",
    "attacker",
    "account takeover",
]
CONFIRMED_SECURITY_TERMS = [
    "vulnerability",
    "cve-",
    "exposed",
    "leaked",
    "credential leak",
    "publicly accessible",
    "misconfigured permissions",
]
SUSPECTED_SECURITY_TERMS = ["phishing", "suspicious", "unusual login", "possible security"]

OUTAGE_TERMS = [
    "outage",
    "is down",
    "went down",
    "completely down",
    "unavailable",
    "unreachable",
    "not loading",
    "500 errors",
    "503",
    "failing for all",
    "cannot log in",
    "can't log in",
]
DEGRADED_TERMS = [
    "degraded",
    "slow",
    "latency",
    "timeout",
    "timing out",
    "intermittent",
    "elevated error",
    "partial",
    "some requests",
    "backlog",
    "delayed",
]
MINIMAL_TERMS = [
    "cosmetic",
    "typo",
    "informational",
    "feature request",
    "misaligned",
    "wrong colour",
    "wrong color",
    "question about",
]

WIDESPREAD_TERMS = [
    "all customers",
    "all users",
    "everyone",
    "every user",
    "company-wide",
    "all regions",
    "entire",
    "for all",
]
MULTIPLE_TERMS = ["multiple users", "several users", "many users", "some users", "a team", "one region", "customers"]
SINGLE_TERMS = ["single user", "one user", "a user", "only me", "one laptop", "one employee", "my "]

NO_WORKAROUND_TERMS = ["no workaround", "no work-around", "without a workaround", "no way around"]
WORKAROUND_TERMS = ["workaround", "work-around", "can still", "retry works", "use the backup", "alternate"]

CATEGORY_TERMS = {
    "security": ACTIVE_COMPROMISE_TERMS + CONFIRMED_SECURITY_TERMS + SUSPECTED_SECURITY_TERMS,
    "database": ["database", " db", "replication", "connection pool", "query", "sql"],
    "network": ["network", "dns", "vpn", "packet loss", "firewall", "load balancer", "certificate"],
    "end_user": ["laptop", "printer", "password reset", "email client", "monitor", "keyboard", "desktop"],
}


@dataclass
class Assessment:
    """What the rules worked out about one incident, with the evidence."""

    scope: str = "unknown"  # widespread | multiple | single | unknown
    impact: str = "unknown"  # outage | degraded | minimal | unknown
    security: str = "none"  # active | confirmed | suspected | none
    workaround: str = "unknown"  # yes | no | unknown
    safety: bool = False
    category: str = "application"
    evidence: list[str] = field(default_factory=list)


def _find(text: str, terms: list[str]) -> str | None:
    for term in terms:
        if term in text:
            return term
    return None


def _note(assessment: Assessment, what: str, term: str) -> None:
    assessment.evidence.append(f"{what} ('{term.strip()}')")


def assess(incident: Incident) -> Assessment:
    """Work out scope, impact, security state and workaround for an incident."""
    text = f" {incident.title} {incident.description} ".lower()
    text = re.sub(r"\s+", " ", text)
    signals = incident.raw_signals or {}
    a = Assessment()

    # Safety and security
    if term := _find(text, SAFETY_TERMS):
        a.safety = True
        _note(a, "safety concern", term)
    if term := _find(text, ACTIVE_COMPROMISE_TERMS):
        a.security = "active"
        _note(a, "active security compromise", term)
    elif signals.get("security_confirmed") is True:
        a.security = "confirmed"
        a.evidence.append("security issue confirmed (signal)")
    elif term := _find(text, CONFIRMED_SECURITY_TERMS):
        a.security = "confirmed"
        _note(a, "confirmed security concern", term)
    elif term := _find(text, SUSPECTED_SECURITY_TERMS):
        a.security = "suspected"
        _note(a, "possible security issue", term)

    # Impact
    if term := _find(text, OUTAGE_TERMS):
        a.impact = "outage"
        _note(a, "service outage", term)
    elif term := _find(text, DEGRADED_TERMS):
        a.impact = "degraded"
        _note(a, "degradation", term)
    elif term := _find(text, MINIMAL_TERMS):
        a.impact = "minimal"
        _note(a, "minimal impact", term)

    # Scope: a number beats keywords
    users = signals.get("users_affected")
    if isinstance(users, int) and not isinstance(users, bool):
        if users >= 100:
            a.scope = "widespread"
        elif users >= 2:
            a.scope = "multiple"
        else:
            a.scope = "single"
        a.evidence.append(f"{users} user(s) affected (signal)")
    elif term := _find(text, WIDESPREAD_TERMS):
        a.scope = "widespread"
        _note(a, "widespread scope", term)
    elif term := _find(text, SINGLE_TERMS):
        a.scope = "single"
        _note(a, "single user", term)
    elif term := _find(text, MULTIPLE_TERMS):
        a.scope = "multiple"
        _note(a, "multiple users", term)
    if signals.get("customer_facing") is True and a.scope in ("unknown", "single"):
        a.scope = "multiple"
        a.evidence.append("customer-facing service (signal)")

    # Workaround: an explicit signal beats keywords; "no workaround" beats "workaround"
    if isinstance(signals.get("workaround_available"), bool):
        a.workaround = "yes" if signals["workaround_available"] else "no"
        a.evidence.append(f"workaround available: {a.workaround} (signal)")
    elif term := _find(text, NO_WORKAROUND_TERMS):
        a.workaround = "no"
        _note(a, "no workaround", term)
    elif term := _find(text, WORKAROUND_TERMS):
        a.workaround = "yes"
        _note(a, "workaround exists", term)

    # Category (used for escalation routing)
    for category, terms in CATEGORY_TERMS.items():
        if _find(text, terms):
            a.category = category
            break

    return a


def decide(a: Assessment) -> SeverityLevel:
    """Map an assessment onto SEV1-4, following SEVERITY_DEFINITIONS."""
    if a.safety or a.security == "active":
        return SeverityLevel.SEV1
    if a.impact == "outage" and a.scope in ("widespread", "unknown") and a.workaround != "yes":
        return SeverityLevel.SEV1
    if a.security == "confirmed":
        return SeverityLevel.SEV2
    if a.scope == "single" or a.impact == "minimal":
        return SeverityLevel.SEV4
    if a.workaround == "yes":
        return SeverityLevel.SEV3
    if a.impact in ("outage", "degraded") and a.scope in ("widespread", "multiple"):
        return SeverityLevel.SEV2
    if a.impact == "outage":
        return SeverityLevel.SEV2
    # Suspected security, local degradation, or not enough signal: standard process.
    return SeverityLevel.SEV3


def classify_incident_rules(incident: Incident) -> TriageResult:
    """Classify one incident with the rules. No network, no keys."""
    a = assess(incident)
    severity = decide(a)
    label = SEVERITY_DEFINITIONS[severity]["label"]
    if a.evidence:
        why = "; ".join(a.evidence)
        reasoning = f"{severity.value} ({label}) based on: {why}."
    else:
        reasoning = (
            f"{severity.value} ({label}): not enough signal in the report to go "
            "higher, so it defaults to the standard process. Confirm scope manually."
        )
    return TriageResult(
        incident=incident,
        severity=severity,
        severity_reasoning=reasoning,
        category=a.category,
    )
