#!/usr/bin/env bash
# One-time setup: creates a virtual environment and installs the project.
set -e

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"

echo ""
echo "Setup complete. Activate the environment in future terminal sessions with:"
echo "  source .venv/bin/activate"
