# Incident Triage & Escalation Assistant

An AI assistant that classifies incident severity, recommends an escalation
path, and drafts stakeholder communications for operational and security
incidents, built on Azure OpenAI with tool-calling.

## Status

Early development. Being built incrementally, one phase at a time.

## Setup

```bash
./setup_venv.sh
source .venv/bin/activate
```

This creates a local virtual environment and installs the project in
editable mode along with its development dependencies (currently: pytest).

## Running tests

```bash
pytest
```

## Project layout

```
src/incident_triage/   # application code
tests/                 # unit tests
```

More sections (usage, architecture, evaluation results) will be added as
each phase of the project is built.
