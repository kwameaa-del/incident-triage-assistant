"""A thin wrapper around the Azure OpenAI client.

Nothing here decides *what* to ask the AI or *how* to use its answer --
that's Phase 3 (classification) and later phases. This file has exactly
one job: build a correctly-configured client, pointed at the right
Azure resource and deployment, so every later phase gets a ready-to-use
client instead of each one re-reading settings and constructing its own.
"""

from __future__ import annotations

from openai import AzureOpenAI

from incident_triage.config import get_settings


def get_azure_openai_client() -> AzureOpenAI:
    """Build an AzureOpenAI client from the current environment settings.

    Building this object does not make any network call by itself --
    that only happens later, when actual code (in Phase 3 onward) asks
    the client to do something, like generate a chat completion.
    """
    settings = get_settings()
    return AzureOpenAI(
        azure_endpoint=settings.endpoint,
        api_key=settings.api_key,
        api_version=settings.api_version,
    )


def get_deployment_name() -> str:
    """The Azure OpenAI deployment name later phases should call.

    Azure OpenAI identifies models by a deployment name you choose when
    setting one up in the Azure portal, not by the underlying model's
    own name -- so later phases ask for it here rather than hardcoding
    a name that might not match what's actually deployed.
    """
    return get_settings().deployment
