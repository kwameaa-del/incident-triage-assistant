"""Tests for the rule-based (demo mode) classifier. No network, no keys."""

from datetime import datetime

import pytest

from incident_triage.models import Incident, SeverityLevel
from incident_triage.pipeline import load_sample_incidents
from incident_triage.rules import assess, classify_incident_rules


def make(title, description, **signals) -> Incident:
    return Incident(
        id="INC-T",
        title=title,
        description=description,
        source_system="test",
        timestamp=datetime(2026, 9, 14, 12, 0, 0),
        raw_signals=signals,
    )


@pytest.mark.parametrize(
    "title, description, signals, expected",
    [
        ("Site down", "The website is down for all users. No workaround.", {}, "SEV1"),
        ("Ransomware", "Ransomware found on a server.", {}, "SEV1"),
        ("Fire alarm", "Fire alarm in the server room, staff evacuating.", {}, "SEV1"),
        ("Leaked key", "An API key was leaked in a public repo.", {}, "SEV2"),
        ("Slow API", "API latency is high for many users.", {}, "SEV2"),
        ("Slow reports", "Reports are slow; a workaround exists.", {}, "SEV3"),
        ("Phishing", "A phishing email was reported.", {}, "SEV3"),
        ("Typo", "Typo in the footer, cosmetic.", {}, "SEV4"),
        ("Printer", "Printer not working.", {"users_affected": 1}, "SEV4"),
        ("Something odd", "Something seems off.", {}, "SEV3"),
    ],
)
def test_rules_assign_expected_severity(title, description, signals, expected):
    result = classify_incident_rules(make(title, description, **signals))
    assert result.severity == SeverityLevel(expected)


def test_no_workaround_beats_workaround_keyword():
    a = assess(make("Outage", "Checkout outage, no workaround available."))
    assert a.workaround == "no"


def test_signals_override_keywords():
    # Text sounds widespread, but the structured signal says one user.
    a = assess(make("Login broken", "Login is unavailable for all users.", users_affected=1))
    assert a.scope == "single"
    explicit = assess(make("Slow", "Slow, workaround exists.", workaround_available=False))
    assert explicit.workaround == "no"


def test_users_affected_ignores_booleans():
    a = assess(make("Slow", "Slow responses.", users_affected=True))
    assert a.scope == "unknown"


def test_reasoning_cites_evidence():
    result = classify_incident_rules(make("Site down", "The website is down for all users."))
    assert "is down" in result.severity_reasoning
    assert result.severity_reasoning.startswith("SEV1 (Critical)")


def test_unclear_incident_says_so():
    result = classify_incident_rules(make("Hmm", "Something seems off."))
    assert "not enough signal" in result.severity_reasoning


@pytest.mark.parametrize(
    "description, category",
    [
        ("Ransomware on a server", "security"),
        ("Database replication lag", "database"),
        ("DNS lookups failing", "network"),
        ("Laptop will not boot", "end_user"),
        ("Checkout errors", "application"),
    ],
)
def test_category_detection(description, category):
    assert assess(make("x", description)).category == category


def test_rules_are_deterministic():
    incident = load_sample_incidents()[0]
    first = classify_incident_rules(incident)
    second = classify_incident_rules(incident)
    assert first == second
