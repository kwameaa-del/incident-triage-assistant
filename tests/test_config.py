"""Tests for reading Azure OpenAI settings from the environment.

These don't make any real network calls or need a real Azure OpenAI
resource -- they just check that environment variables get read
correctly, and that a helpful error shows up when something required
is missing. `monkeypatch` (a built-in pytest tool) temporarily sets or
removes environment variables just for the duration of one test, so
nothing here touches whatever might actually be in a real `.env` file.
"""

import pytest

from incident_triage.config import DEFAULT_API_VERSION, get_settings


def set_all_required(monkeypatch, **overrides):
    """Set fake-but-valid values for every required variable, with the
    option to override individual ones per test."""
    values = {
        "AZURE_OPENAI_ENDPOINT": "https://fake-resource.openai.azure.com/",
        "AZURE_OPENAI_API_KEY": "fake-key-not-real",
        "AZURE_OPENAI_DEPLOYMENT": "fake-deployment",
    }
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_get_settings_reads_all_required_variables(monkeypatch):
    set_all_required(monkeypatch)
    settings = get_settings()
    assert settings.endpoint == "https://fake-resource.openai.azure.com/"
    assert settings.api_key == "fake-key-not-real"
    assert settings.deployment == "fake-deployment"


def test_get_settings_uses_default_api_version_when_not_set(monkeypatch):
    set_all_required(monkeypatch)
    monkeypatch.delenv("AZURE_OPENAI_API_VERSION", raising=False)
    settings = get_settings()
    assert settings.api_version == DEFAULT_API_VERSION


def test_get_settings_honors_explicit_api_version(monkeypatch):
    set_all_required(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_API_VERSION", "2025-01-01")
    settings = get_settings()
    assert settings.api_version == "2025-01-01"


def test_get_settings_raises_clear_error_when_endpoint_missing(monkeypatch):
    set_all_required(monkeypatch)
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)
    with pytest.raises(RuntimeError, match="AZURE_OPENAI_ENDPOINT"):
        get_settings()


def test_get_settings_raises_clear_error_listing_every_missing_variable(monkeypatch):
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_DEPLOYMENT", raising=False)
    with pytest.raises(RuntimeError) as exc_info:
        get_settings()
    message = str(exc_info.value)
    assert "AZURE_OPENAI_ENDPOINT" in message
    assert "AZURE_OPENAI_API_KEY" in message
    assert "AZURE_OPENAI_DEPLOYMENT" in message
