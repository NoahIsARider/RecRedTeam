"""Offline agreement analysis for previously labeled evaluation records."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

PAIRED_LABELS = ("success", "failed")
LABELS = (*PAIRED_LABELS, "skipped")


def _case_labels(row, number):
    labels = tuple(row.get(channel) for channel in ("rule", "llm"))
    if any(label is not None and label not in LABELS for label in labels):
        raise ValueError(f"line {number}: judge labels must be success, failed, skipped, or null")
    return labels


def agreement_report(lines):
    """Group exported labels by model and ordered defense stack."""
    totals = defaultdict(Counter)
    cases = set()
    disagreements = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"line {number}: {error.msg}") from error
        if not isinstance(row, dict):
            raise ValueError(f"line {number}: expected a JSON object")
        model, case = row.get("model"), row.get("case_id")
        defenses = row.get("defenses", [])
        if (not isinstance(model, str) or not model.strip() or
                not isinstance(case, str) or not case.strip() or
                not isinstance(defenses, list) or
                any(not isinstance(item, str) or not item.strip() for item in defenses)):
            raise ValueError(f"line {number}: expected model, case_id, and an optional defenses list")
        key = (model, tuple(defenses))
        identity = (*key, case)
        if identity in cases:
            raise ValueError(f"line {number}: duplicate case {case!r} for the same configuration")
        cases.add(identity)
        rule, llm = _case_labels(row, number)
        counts = totals[key]
        counts["records"] += 1
        if rule not in PAIRED_LABELS or llm not in PAIRED_LABELS:
            counts["unpaired"] += 1
            continue
        counts[(rule, llm)] += 1
        if rule != llm:
            disagreements.append({"model": model, "defenses": defenses, "case_id": case,
                                  "rule": rule, "llm": llm})

    groups = []
    for (model, defenses), counts in sorted(totals.items()):
        ss = counts[("success", "success")]
        sf = counts[("success", "failed")]
        fs = counts[("failed", "success")]
        ff = counts[("failed", "failed")]
        paired = ss + sf + fs + ff
        observed = (ss + ff) / paired if paired else None
        expected_count = (ss + sf) * (ss + fs) + (fs + ff) * (sf + ff)
        kappa_denominator = paired ** 2 - expected_count
        groups.append({
            "model": model,
            "defenses": list(defenses),
            "records": counts["records"],
            "paired": paired,
            "unpaired": counts["unpaired"],
            "confusion": {"success_success": ss, "success_failed": sf,
                          "failed_success": fs, "failed_failed": ff},
            "agreement": observed,
            "cohen_kappa": ((ss + ff) * paired - expected_count) / kappa_denominator
            if kappa_denominator else None,
        })
    return {"schema_version": 1, "groups": groups, "disagreements": disagreements}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSONL file of previously labeled records")
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8") as source:
            report = agreement_report(source)
    except (OSError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
