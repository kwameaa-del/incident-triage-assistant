"""Evaluation: how often does the classifier match a human's severity label?

The classifier tests prove the code around the model works. This answers
the other question: is the severity *right*? Each sample incident carries
an `expected_severity` label; this runs the classifier over them and
reports accuracy plus every miss, so the rules or the prompt can be tuned
against real judgment calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from incident_triage.models import Incident, SeverityLevel
from incident_triage.pipeline import resolve_mode, triage_incident


@dataclass
class EvalRow:
    incident_id: str
    expected: SeverityLevel
    predicted: SeverityLevel

    @property
    def correct(self) -> bool:
        return self.expected == self.predicted


@dataclass
class EvalReport:
    mode: str
    rows: list[EvalRow]

    @property
    def accuracy(self) -> float:
        return sum(r.correct for r in self.rows) / len(self.rows) if self.rows else 0.0

    @property
    def misses(self) -> list[EvalRow]:
        return [r for r in self.rows if not r.correct]


def evaluate(
    labeled: list[tuple[Incident, Optional[str]]],
    mode: str = "auto",
    client: Optional[Any] = None,
) -> EvalReport:
    mode = resolve_mode(mode)
    rows = []
    for incident, expected in labeled:
        if expected is None:
            continue
        result = triage_incident(incident, mode=mode, client=client)
        rows.append(EvalRow(incident.id, SeverityLevel(expected), result.severity))
    return EvalReport(mode=mode, rows=rows)
