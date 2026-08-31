"""Tests for the core data model.

These don't test any AI behavior (there isn't any yet) — they test that
the data shapes themselves are sound: required fields are actually
required, invalid values are actually rejected, and the severity
definitions are complete. This is the foundation everything else in the
project sits on, so it's worth being thorough here even though none of
it is exciting.
"""

from datetime import datetime

import pytest
from pydantic import ValidationError

from incident_triage.models import (
    SEVERITY_DEFINITIONS,
    EscalationPath,
    Incident,
    SeverityLevel,
    TriageResult,
)


def make_incident(**overrides) -> Incident:
    """Small helper so each test doesn't have to restate every field."""
    defaults = dict(
        id="INC-001",
        title="Database connection pool exhausted",
        description="API service reporting connection timeouts to primary DB.",
        source_system="monitoring",
        timestamp=datetime(2026, 8, 23, 12, 0, 0),
    )
    defaults.update(overrides)
    return Incident(**defaults)


def test_incident_accepts_valid_data():
    incident = make_incident()
    assert incident.id == "INC-001"
    assert incident.raw_signals == {}


def test_incident_missing_required_field_raises():
    with pytest.raises(ValidationError):
        Incident(
            id="INC-002",
            title="Missing fields",
            # description, source_system, timestamp all missing on purpose
        )


def test_incident_accepts_raw_signals():
    incident = make_incident(raw_signals={"error_code": "ECONNRESET", "host_count": 12})
    assert incident.raw_signals["host_count"] == 12


def test_severity_level_accepts_valid_values():
    assert SeverityLevel("SEV1") == SeverityLevel.SEV1
    assert SeverityLevel("SEV4") == SeverityLevel.SEV4


def test_severity_level_rejects_invalid_value():
    with pytest.raises(ValueError):
        SeverityLevel("SEV5")


def test_every_severity_level_has_a_definition():
    # Guards against someone adding a new SeverityLevel member later
    # without also documenting what it means.
    for level in SeverityLevel:
        assert level in SEVERITY_DEFINITIONS
        assert "label" in SEVERITY_DEFINITIONS[level]
        assert len(SEVERITY_DEFINITIONS[level]["criteria"]) > 0


def test_sev1_definition_matches_source_of_truth():
    sev1 = SEVERITY_DEFINITIONS[SeverityLevel.SEV1]
    assert sev1["label"] == "Critical"
    assert "No reasonable workaround" in sev1["criteria"]


def test_triage_result_escalation_defaults_to_none():
    result = TriageResult(
        incident=make_incident(),
        severity=SeverityLevel.SEV3,
        severity_reasoning="Limited impact, workaround available.",
    )
    assert result.escalation is None


def test_triage_result_can_include_escalation():
    result = TriageResult(
        incident=make_incident(),
        severity=SeverityLevel.SEV1,
        severity_reasoning="Complete outage, no workaround.",
        escalation=EscalationPath(
            team="On-call Infrastructure",
            urgency="immediate",
            rationale="SEV1 outage with no workaround per severity policy.",
        ),
    )
    assert result.escalation.team == "On-call Infrastructure"


def test_triage_result_rejects_invalid_severity():
    with pytest.raises(ValidationError):
        TriageResult(
            incident=make_incident(),
            severity="not-a-real-severity",
            severity_reasoning="This should fail.",
        )
