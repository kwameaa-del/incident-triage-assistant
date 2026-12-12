# Incident Triage & Escalation Assistant

When several incidents land at once, the hard part is deciding what to look
at first. This tool reads incident reports and, for each one:

1. **Classifies severity** (SEV1-SEV4) against written criteria, and says why.
2. **Recommends an escalation path**: which team owns it, how urgently, and
   how often stakeholders should hear back.
3. **Lists what to look at first**: a short, ordered checklist for that kind
   of incident.
4. **Drafts a stakeholder update** ready to send.

Then it sorts the whole queue: most severe first, oldest first within a level.

It runs two ways:

- **Demo mode (no keys needed).** A deterministic rule-based classifier. Clone
  it and run it in a couple of minutes.
- **Azure OpenAI mode.** A model deployment on Azure OpenAI does the severity
  call and writes the update. Used only when the Azure settings are present.

Built for the Microsoft Global Hackathon 2026.

## Sample output

```text
$ incident-triage demo
Incident triage - 10 incident(s), mode: rules
=============================================

Work them in this order:
  1. [SEV1] INC-1001  Checkout API returning 500 errors
  2. [SEV1] INC-1010  Login service unavailable
  3. [SEV1] INC-1002  Ransomware note found on a file server
  4. [SEV2] INC-1003  Search results slow in one region
  5. [SEV2] INC-1004  Storage bucket with customer exports publicly accessible
  6. [SEV3] INC-1006  Several users report a suspicious email
  7. [SEV3] INC-1007  VPN connections dropping intermittently
  8. [SEV3] INC-1005  Database replication lag on reporting replica
  9. [SEV4] INC-1008  Typo on the settings page
  10. [SEV4] INC-1009  One laptop cannot connect to the office printer

#1  [SEV1]  INC-1001  Checkout API returning 500 errors
    Owner:    Owning Application Team On-call
    Urgency:  immediate
    Action:   SEV1 application incident. Page on-call now, open an incident
              bridge, assign an incident commander, notify leadership.
              Stakeholder updates every 30 minutes.
    Why:      SEV1 (Critical) based on: service outage ('500 errors');
              widespread scope ('all customers'); no workaround ('no
              workaround').
    Look at first:
      1. Check deploys and config changes from the last 24 hours; roll back if
         one lines up.
      2. Read the error rate and latency dashboards to confirm scope.
      3. Check upstream dependencies and their status pages.
      4. Pull recent error logs for the failing endpoint.

...

Draft stakeholder update for INC-1001:
------------------------------------------------------------------------------
Subject: [SEV1] Checkout API returning 500 errors - investigating

What's happening: Checkout is failing for all customers since 14:02 UTC. No workaround; orders cannot be placed.
Severity: SEV1 (Critical)
Owner: Owning Application Team On-call
Status: Investigating. Root cause not yet confirmed.
Next update: every 30 minutes.
------------------------------------------------------------------------------
```

All sample incidents are made up for this project.

## Quick start (demo mode, no keys)

Needs Python 3.10 or newer.

```bash
git clone https://github.com/kwameaa-del/incident-triage-assistant.git
cd incident-triage-assistant
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

incident-triage demo             # triage the 10 bundled sample incidents
incident-triage eval             # check severity against the labeled samples
pytest                           # run the tests
```

On macOS/Linux, `./setup_venv.sh` does the venv and install steps for you.
`python -m incident_triage demo` works too if the `incident-triage` command
isn't on your PATH.

## Triage your own incidents

Put incidents in a JSON file (a list, or a single object):

```json
[
  {
    "id": "INC-42",
    "title": "Payments page timing out",
    "description": "Many users see timeouts on the payments page. No workaround.",
    "source_system": "monitoring",
    "timestamp": "2026-09-14T14:05:00Z",
    "raw_signals": {"users_affected": 340, "workaround_available": false}
  }
]
```

```bash
incident-triage triage my_incidents.json
incident-triage triage my_incidents.json --json    # machine-readable output
```

`raw_signals` is optional and can hold anything. The rule-based classifier
uses these keys when present, and they override what the text suggests:
`users_affected` (number), `workaround_available`, `customer_facing`,
`security_confirmed` (true/false).

## Using Azure OpenAI

1. Create an Azure OpenAI resource and deploy a chat model (for example
   `gpt-4o`).
2. Copy `.env.example` to `.env` and fill in:

   | Variable | What it is |
   | --- | --- |
   | `AZURE_OPENAI_ENDPOINT` | e.g. `https://your-resource.openai.azure.com/` |
   | `AZURE_OPENAI_API_KEY` | key from the resource's "Keys and Endpoint" page |
   | `AZURE_OPENAI_DEPLOYMENT` | the deployment name you chose |
   | `AZURE_OPENAI_API_VERSION` | optional, defaults to `2024-10-21` |

3. Run the same commands. With all three required settings present, the
   default `--mode auto` switches to Azure; `--mode rules` or `--mode azure`
   forces one. `incident-triage eval --mode azure` scores the model against
   the same labels as the rules.

`.env` is git-ignored. Never commit it.

## How it works

```
incident ──► classify severity ──► route escalation ──► draft update ──► sorted queue
             rules.py   (demo)     escalation.py        communications.py   pipeline.py
             classifier.py (Azure)
```

- **Severity definitions live in one place** (`models.py`). The rule-based
  classifier and the Azure prompt are both built from them, so they can't
  drift apart.
- **The model makes the judgment call; policy stays in code.** Severity is a
  judgment call, so that's what the model does, returning strict JSON that
  is validated before use. Who gets paged and how often updates go out is
  policy, so it's a plain lookup table in `escalation.py`: predictable and
  easy to audit.
- **Failure is handled.** A malformed model answer raises a clear error. If
  the AI-written update fails, the template is used instead, so a status
  update never blocks triage.
- **Evaluation is built in.** Each sample carries a human `expected_severity`
  label, and `incident-triage eval` reports accuracy and every miss. The
  rule-based classifier matches all 10 labels. The samples were written
  alongside the rules, so treat that as a sanity check, not a benchmark.

## Project layout

```
src/incident_triage/
  models.py          Incident, TriageResult, SEV1-4 definitions
  rules.py           rule-based classifier (demo mode)
  classifier.py      Azure OpenAI classifier
  escalation.py      team, urgency, update cadence, first steps
  communications.py  stakeholder update (template or AI)
  pipeline.py        mode selection, end-to-end flow, queue ordering
  evaluation.py      accuracy against labeled incidents
  cli.py             the incident-triage command
  data/sample_incidents.json
tests/               68 tests; none need Azure or a network
```

## How it was built

I started this for the Microsoft Global Hackathon 2026 and built it one
phase at a time, with tests at every step.

During the hackathon:

1. Project scaffold, packaging and test setup.
2. The data model: `Incident`, `TriageResult` and the SEV1-4 definitions.
3. Azure OpenAI configuration and a client wrapper that reads settings from
   one place and fails with a clear message when one is missing.
4. The Azure OpenAI severity classifier, with its prompt built from the
   severity definitions.

Finished afterward:

5. Escalation routing, "look at first" checklists and stakeholder updates.
6. A rule-based demo mode so anyone can run it without an Azure
   subscription, plus the CLI, sample incidents and evaluation.
