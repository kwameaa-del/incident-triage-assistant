"""Tests for the Azure OpenAI client wrapper.

Building a client object doesn't make any network call by itself (that
only happens when the client is actually asked to do something), so
these tests can safely run with fake credentials and no real Azure
OpenAI resource.
"""

from incident_triage.azure_client import get_azure_openai_client, get_deployment_name


def set_all_required(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://fake-resource.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "fake-key-not-real")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "fake-deployment")


def test_get_azure_openai_client_builds_successfully(monkeypatch):
    set_all_required(monkeypatch)
    client = get_azure_openai_client()
    assert client is not None


def test_get_deployment_name_returns_configured_deployment(monkeypatch):
    set_all_required(monkeypatch)
    assert get_deployment_name() == "fake-deployment"
