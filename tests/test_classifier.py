"""Tests for the severity classifier.

These use a fake stand-in for the Azure OpenAI client instead of a real
one, so no network call, no real Azure resource, and no real API key
are needed to run them. The fake client returns a canned JSON response
that a real one might plausibly send back, and these tests check that
`classify_incident` correctly turns that into a `TriageResult`, and
that a broken or nonsensical response is caught with a clear error
instead of crashing obscurely.

Important distinction, worth being honest about: these tests prove the
*code* around the AI call works correctly (building the right prompt,
parsing the response, handling bad input). They do not prove the AI's
own judgment is accurate -- there's no real model being called here.
Actually evaluating classification quality against known, correctly-
labeled incidents is a separate, later concern (the evaluation
framework).
"""

import json
from datetime import datetime

import pytest

from incident_triage.classifier import (
    build_incident_prompt,
    build_system_prompt,
    classify_incident,
)
from incident_triage.models import SEVERITY_DEFINITIONS, Incident, SeverityLevel


def make_incident(**overrides) -> Incident:
    defaults = dict(
        id="INC-100",
        title="Payment API returning 500 errors",
        description="Checkout service failing for all customers since 14:02 UTC.",
        source_system="monitoring",
        timestamp=datetime(2026, 8, 30, 14, 5, 0),
    )
    defaults.update(overrides)
    return Incident(**defaults)


class _FakeMessage:
    def __init__(self, content):
        self.content = content


class _FakeChoice:
    def __init__(self, content):
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content):
        self.choices = [_FakeChoice(content)]


class FakeAzureClient:
    """Stands in for a real AzureOpenAI client in tests.

    Records the keyword arguments it was called with (so a test can
    check what was actually sent to "the model"), and always returns
    the canned response content it was built with -- no real network
    call happens anywhere in here.
    """

    def __init__(self, response_content):
        self._response_content = response_content
        self.last_call_kwargs = None

        outer = self

        class _Completions:
            def create(self_inner, **kwargs):
                outer.last_call_kwargs = kwargs
                return _FakeResponse(outer._response_content)

        class _Chat:
            completions = _Completions()

        self.chat = _Chat()


def set_all_required(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://fake-resource.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "fake-key-not-real")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "fake-deployment")


def test_build_system_prompt_includes_every_severity_level():
    prompt = build_system_prompt()
    for level in SeverityLevel:
        assert level.value in prompt
        assert SEVERITY_DEFINITIONS[level]["label"] in prompt


def test_build_incident_prompt_includes_incident_details():
    incident = make_incident()
    prompt = build_incident_prompt(incident)
    assert incident.title in prompt
    assert incident.description in prompt
    assert incident.id in prompt


def test_classify_incident_returns_matching_triage_result(monkeypatch):
    set_all_required(monkeypatch)
    incident = make_incident()
    fake_response = json.dumps(
        {
            "severity": "SEV1",
            "reasoning": "Complete checkout outage affecting all customers, no workaround.",
        }
    )
    client = FakeAzureClient(fake_response)

    result = classify_incident(incident, client=client)

    assert result.incident == incident
    assert result.severity == SeverityLevel.SEV1
    assert "checkout outage" in result.severity_reasoning.lower()
    assert result.escalation is None


def test_classify_incident_sends_incident_details_to_the_model(monkeypatch):
    set_all_required(monkeypatch)
    incident = make_incident()
    fake_response = json.dumps({"severity": "SEV3", "reasoning": "Limited impact."})
    client = FakeAzureClient(fake_response)

    classify_incident(incident, client=client)

    sent_messages = client.last_call_kwargs["messages"]
    combined_text = " ".join(message["content"] for message in sent_messages)
    assert incident.title in combined_text
    assert client.last_call_kwargs["model"] == "fake-deployment"


def test_classify_incident_raises_clear_error_on_malformed_json(monkeypatch):
    set_all_required(monkeypatch)
    incident = make_incident()
    client = FakeAzureClient("this is not valid json")

    with pytest.raises(RuntimeError, match="Could not parse"):
        classify_incident(incident, client=client)


def test_classify_incident_raises_clear_error_on_invalid_severity(monkeypatch):
    set_all_required(monkeypatch)
    incident = make_incident()
    fake_response = json.dumps({"severity": "SEV9", "reasoning": "Nonsense."})
    client = FakeAzureClient(fake_response)

    with pytest.raises(RuntimeError, match="Could not parse"):
        classify_incident(incident, client=client)
