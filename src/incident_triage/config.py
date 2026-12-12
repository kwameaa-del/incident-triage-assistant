"""Configuration for connecting to Azure OpenAI.

This is the only file in the project that reads environment variables
directly. Every other file that needs a setting (the endpoint, the API
key, which deployment to call) goes through `get_settings()` instead of
reading `os.environ` itself -- so there's exactly one place that knows
where configuration comes from, and one place to update if that ever
changes.

Real values live in a local `.env` file, which is never committed to
git (see `.gitignore`). `.env.example` in the project root documents
which variables are needed, with placeholder values instead of real
ones, and *is* committed -- so anyone setting up the project knows what
to fill in without ever seeing an actual secret.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

# Loads variables from a local .env file (if one exists) into the
# process's environment. Safe to call even if no .env file is present
# yet -- it just does nothing in that case. Called once, here, at import
# time, so every part of the project that imports this module gets a
# consistently-loaded environment without needing to remember to call
# this themselves.
load_dotenv()

# The environment variable names this project relies on. Kept as a
# single list so the "which variables are required" check below and
# any future tooling (like generating .env.example) stay in sync.
REQUIRED_VARS = [
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_DEPLOYMENT",
]

# Azure OpenAI requires an API version string identifying which version
# of the service to call. Unlike the three variables above, this one
# has a sensible default, so it's optional to set.
DEFAULT_API_VERSION = "2024-10-21"


@dataclass(frozen=True)
class AzureOpenAISettings:
    """Everything needed to talk to a specific Azure OpenAI deployment.

    `frozen=True` makes instances of this class read-only after
    creation -- once settings are loaded, nothing later in the program
    can accidentally change them.
    """

    endpoint: str
    api_key: str
    deployment: str
    api_version: str


def azure_is_configured() -> bool:
    """True if every required Azure OpenAI variable is set.

    Used to pick a mode automatically: with no settings the project runs
    in its rule-based demo mode instead of failing.
    """
    return all(os.environ.get(name) for name in REQUIRED_VARS)


def get_settings() -> AzureOpenAISettings:
    """Read Azure OpenAI configuration from environment variables.

    Raises a clear, specific error naming every missing variable if
    any required one isn't set -- rather than letting a vague KeyError
    surface later, in the middle of an actual API call.
    """
    missing = [name for name in REQUIRED_VARS if not os.environ.get(name)]
    if missing:
        raise RuntimeError(
            "Missing required Azure OpenAI setting(s): "
            f"{', '.join(missing)}. Copy .env.example to .env and fill "
            "in your real values."
        )

    return AzureOpenAISettings(
        endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
        deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        api_version=os.environ.get("AZURE_OPENAI_API_VERSION", DEFAULT_API_VERSION),
    )
