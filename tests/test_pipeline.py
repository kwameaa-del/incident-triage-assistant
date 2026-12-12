"""Tests for escalation, stakeholder updates, the pipeline, evaluation and CLI."""

import json
from datetime import datetime

import pytest

from incident_triage.cli import main
from incident_triage.communications import draft_update, draft_update_template
from incident_triage.escalation import recommend_escalation
from incident_triage.evaluation import evaluate
from incident_triage.models import Incident, SeverityLevel, TriageResult
from incident_triage.pipeline import (
    load_incidents,
    load_sample_incidents,
    prioritise,
    resolve_mode,
    triage_incident,
    triage_queue,
)
from tests.test_classifier import FakeAzureClient

AZURE_VARS = ["AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT"]


@pytest.fixture
def no_azure(monkeypatch):
    for name in AZURE_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def fake_azure(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://fake-resource.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "fake-key-not-real")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "fake-deployment")


def make_result(severity="SEV1", category="application", ts=12) -> TriageResult:
    incident = Incident(
        id=f"INC-{severity}-{ts}",
        title="Checkout errors",
        description="Checkout failing.",
        source_system="test",
        timestamp=datetime(2026, 9, 14, ts, 0, 0),
    )
    return TriageResult(
        incident=incident, severity=SeverityLevel(severity), severity_reasoning="test", category=category
    )


# --- escalation --------------------------------------------------------------

def test_sev1_escalation_is_immediate_with_first_steps():
    result = recommend_escalation(make_result("SEV1"))
    assert result.escalation.urgency == "immediate"
    assert "incident commander" in result.escalation.rationale
    assert len(result.first_steps) >= 3


def test_security_goes_to_security_team():
    result = recommend_escalation(make_result("SEV2", category="security"))
    assert result.escalation.team == "Security Incident Response"
    assert any("evidence" in step.lower() for step in result.first_steps)


def test_low_severity_goes_to_backlog():
    result = recommend_escalation(make_result("SEV4"))
    assert "backlog" in result.escalation.team
    assert result.escalation.urgency == "routine"


def test_unknown_category_falls_back_to_application():
    result = recommend_escalation(make_result("SEV3", category="mystery"))
    assert result.category == "application"


# --- stakeholder update ------------------------------------------------------

def test_template_update_has_severity_owner_and_cadence():
    result = recommend_escalation(make_result("SEV1"))
    text = draft_update_template(result)
    assert text.startswith("Subject: [SEV1]")
    assert result.escalation.team in text
    assert "every 30 minutes" in text
    assert "Root cause not yet confirmed" in text


def test_ai_update_uses_client_response():
    result = recommend_escalation(make_result("SEV2"))
    client = FakeAzureClient("Subject: [SEV2] AI-written update")
    updated = draft_update(result, client=client, deployment="fake-deployment")
    assert updated.stakeholder_update == "Subject: [SEV2] AI-written update"
    assert client.last_call_kwargs["model"] == "fake-deployment"


def test_ai_update_falls_back_to_template_on_failure():
    result = recommend_escalation(make_result("SEV2"))
    updated = draft_update(result, client=FakeAzureClient(""), deployment="x")
    assert updated.stakeholder_update.startswith("Subject: [SEV2]")


# --- mode selection and pipeline ---------------------------------------------

def test_auto_mode_is_rules_without_azure_settings(no_azure):
    assert resolve_mode("auto") == "rules"


def test_auto_mode_is_azure_with_settings(fake_azure):
    assert resolve_mode("auto") == "azure"


def test_unknown_mode_rejected():
    with pytest.raises(ValueError):
        resolve_mode("magic")


def test_rules_pipeline_fills_every_field(no_azure):
    result = triage_incident(load_sample_incidents()[0])
    assert result.mode == "rules"
    assert result.escalation is not None
    assert result.first_steps
    assert result.stakeholder_update


def test_azure_pipeline_uses_model_answer(fake_azure):
    incident = load_sample_incidents()[1]  # ransomware
    client = FakeAzureClient(json.dumps({"severity": "SEV1", "reasoning": "Active compromise."}))
    result = triage_incident(incident, mode="azure", client=client)
    assert result.mode == "azure"
    assert result.severity == SeverityLevel.SEV1
    assert result.category == "security"
    assert result.escalation.team == "Security Incident Response"


def test_prioritise_orders_by_severity_then_age():
    results = [make_result("SEV3", ts=9), make_result("SEV1", ts=14), make_result("SEV1", ts=10)]
    ordered = prioritise(results)
    assert [r.incident.id for r in ordered] == ["INC-SEV1-10", "INC-SEV1-14", "INC-SEV3-9"]


def test_queue_puts_sev1_first(no_azure):
    results = triage_queue(load_sample_incidents())
    assert results[0].severity == SeverityLevel.SEV1
    assert results[-1].severity == SeverityLevel.SEV4


def test_load_incidents_accepts_single_object(tmp_path):
    path = tmp_path / "one.json"
    path.write_text(json.dumps({
        "id": "X-1", "title": "t", "description": "d", "source_system": "s",
        "timestamp": "2026-09-14T12:00:00Z",
    }))
    assert len(load_incidents(path)) == 1


# --- evaluation --------------------------------------------------------------

def test_rules_match_every_sample_label(no_azure):
    report = evaluate(load_sample_incidents(with_labels=True), mode="rules")
    assert len(report.rows) == 10
    assert report.misses == []
    assert report.accuracy == 1.0


def test_evaluation_counts_misses(fake_azure):
    # A "model" that always says SEV4 should miss every non-SEV4 sample.
    client = FakeAzureClient(json.dumps({"severity": "SEV4", "reasoning": "x"}))
    report = evaluate(load_sample_incidents(with_labels=True), mode="azure", client=client)
    assert len(report.misses) == 8


# --- CLI ---------------------------------------------------------------------

def test_cli_demo_prints_queue(no_azure, capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "mode: rules" in out
    assert "Work them in this order" in out
    assert "Draft stakeholder update" in out


def test_cli_triage_json(no_azure, tmp_path, capsys):
    path = tmp_path / "in.json"
    path.write_text(json.dumps([{
        "id": "X-1", "title": "Site down", "description": "Website is down for all users.",
        "source_system": "s", "timestamp": "2026-09-14T12:00:00Z",
    }]))
    assert main(["triage", str(path), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["severity"] == "SEV1"


def test_cli_eval(no_azure, capsys):
    assert main(["eval"]) == 0
    assert "Accuracy: 10/10" in capsys.readouterr().out


def test_cli_azure_mode_without_settings_fails_cleanly(no_azure, capsys):
    assert main(["demo", "--mode", "azure"]) == 1
    assert "Missing required Azure OpenAI setting" in capsys.readouterr().err


def test_cli_missing_file_fails_cleanly(no_azure, capsys):
    assert main(["triage", "does-not-exist.json"]) == 1
    assert "error:" in capsys.readouterr().err
