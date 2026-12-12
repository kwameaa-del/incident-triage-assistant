"""Command-line interface.

    incident-triage demo                  # triage the bundled sample incidents
    incident-triage triage incidents.json # triage your own file
    incident-triage eval                  # accuracy against the labeled samples

Add `--mode rules` or `--mode azure` to force a mode (default: auto),
and `--json` to get machine-readable output.
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap

from incident_triage.evaluation import evaluate
from incident_triage.models import TriageResult
from incident_triage.pipeline import (
    MODES,
    load_incidents,
    load_sample_incidents,
    resolve_mode,
    triage_queue,
)

WIDTH = 78


def _wrap(text: str, indent: str, hang: int = 0) -> str:
    return textwrap.fill(text, WIDTH, initial_indent=indent, subsequent_indent=indent + " " * hang)


def format_result(rank: int, r: TriageResult) -> str:
    esc = r.escalation
    lines = [f"#{rank}  [{r.severity.value}]  {r.incident.id}  {r.incident.title}"]
    if esc:
        lines.append(f"    Owner:    {esc.team}")
        lines.append(f"    Urgency:  {esc.urgency}")
        lines.append(_wrap(f"Action:   {esc.rationale}", "    ", 10))
    lines.append(_wrap(f"Why:      {r.severity_reasoning}", "    ", 10))
    lines.append("    Look at first:")
    lines += [_wrap(f"{i}. {step}", "      ", 3) for i, step in enumerate(r.first_steps, 1)]
    return "\n".join(lines)


def format_queue(results: list[TriageResult], mode: str, show_update: bool = True) -> str:
    header = f"Incident triage - {len(results)} incident(s), mode: {mode}"
    out = [header, "=" * len(header), ""]
    out.append("Work them in this order:")
    for rank, r in enumerate(results, 1):
        out.append(f"  {rank}. [{r.severity.value}] {r.incident.id}  {r.incident.title}")
    out.append("")
    for rank, r in enumerate(results, 1):
        out.append(format_result(rank, r))
        out.append("")
    if show_update and results and results[0].stakeholder_update:
        out.append(f"Draft stakeholder update for {results[0].incident.id}:")
        out.append("-" * WIDTH)
        out.append(results[0].stakeholder_update)
        out.append("-" * WIDTH)
    return "\n".join(out)


def _print_queue(results: list[TriageResult], mode: str, as_json: bool) -> None:
    if as_json:
        print(json.dumps([r.model_dump(mode="json") for r in results], indent=2))
    else:
        print(format_queue(results, mode))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="incident-triage",
        description="Classify incident severity, recommend escalation, and draft a stakeholder update.",
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--mode", choices=MODES, default="auto", help="auto (default), rules, or azure")
    common.add_argument("--json", action="store_true", help="print JSON instead of text")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", parents=[common], help="triage the bundled sample incidents")
    triage = sub.add_parser("triage", parents=[common], help="triage incidents from a JSON file")
    triage.add_argument("file", help="JSON file with a list of incidents")
    sub.add_parser("eval", parents=[common], help="accuracy against the labeled sample incidents")

    args = parser.parse_args(argv)

    try:
        mode = resolve_mode(args.mode)
        if args.command == "demo":
            _print_queue(triage_queue(load_sample_incidents(), mode=mode), mode, args.json)
        elif args.command == "triage":
            _print_queue(triage_queue(load_incidents(args.file), mode=mode), mode, args.json)
        elif args.command == "eval":
            report = evaluate(load_sample_incidents(with_labels=True), mode=mode)
            if args.json:
                print(json.dumps({
                    "mode": report.mode,
                    "accuracy": report.accuracy,
                    "rows": [
                        {"id": r.incident_id, "expected": r.expected.value, "predicted": r.predicted.value}
                        for r in report.rows
                    ],
                }, indent=2))
            else:
                print(f"Evaluation - mode: {report.mode}")
                for r in report.rows:
                    mark = "ok  " if r.correct else "MISS"
                    print(f"  {mark} {r.incident_id}  expected {r.expected.value}  got {r.predicted.value}")
                correct = len(report.rows) - len(report.misses)
                print(f"Accuracy: {correct}/{len(report.rows)} ({report.accuracy:.0%})")
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
