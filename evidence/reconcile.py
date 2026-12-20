"""Offline GRC reconciliation. No credentials, network, or writes to ticketing systems."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

STATUSES = {"pass", "fail", "unknown"}
SEVERITIES = {"low", "medium", "high", "critical"}


def rows(items, *, ledger=False):
    if not isinstance(items, list):
        raise ValueError("Expected a list of records")
    indexed = {}
    for row in items:
        if not isinstance(row, dict):
            raise ValueError("Records must be objects")
        fields = ("asset", "control", "owner", "evidence_ref")
        if any(not isinstance(row.get(f), str) or not row[f].strip() for f in fields):
            raise ValueError("Every row needs asset, control, owner, and evidence_ref")
        if not isinstance(row.get("severity"), str) or row["severity"] not in SEVERITIES:
            raise ValueError("Invalid severity")
        if not isinstance(row.get("status"), str) or row["status"] not in STATUSES:
            raise ValueError("Invalid status")
        if ledger and row["status"] == "pass":
            raise ValueError("Ledger only contains open issues")
        key = (row["asset"], row["control"])
        if key in indexed:
            raise ValueError(f"Duplicate asset/control pair: {key}")
        indexed[key] = row
    return indexed


def stamp(raw):
    if not isinstance(raw, str):
        raise ValueError("Timestamp must be an ISO 8601 string with timezone")
    dt = datetime.fromisoformat(raw)
    if dt.utcoffset() is None:
        raise ValueError("Timestamp must include timezone")
    return dt.astimezone(timezone.utc)


def plan(report, previous):
    if not isinstance(report, dict) or not isinstance(previous, dict):
        raise ValueError("Report and ledger must be objects")
    current_time = stamp(report.get("as_of"))
    if previous.get("as_of") is None:
        if previous.get("open"):
            raise ValueError("Nonempty ledger requires an as_of timestamp")
    elif current_time <= stamp(previous.get("as_of")):
        raise ValueError("Refusing to reconcile a stale or replayed report")
    old, new = rows(previous.get("open"), ledger=True), rows(report.get("controls"))
    fields = ("asset", "control", "owner", "severity", "status", "evidence_ref")
    old = {key: {f: row[f] for f in fields} for key, row in old.items()}
    new = {key: {f: row[f] for f in fields} for key, row in new.items()}
    if not new:
        raise ValueError("Empty report; no authoritative observations")
    actions, open_issues = [], []
    for key in sorted(set(old) | set(new)):
        before, observed = old.get(key), new.get(key)
        if observed is None:
            open_issues.append(before)
            actions.append({"action": "hold_missing", "issue": before})
        elif observed["status"] == "pass":
            if before is not None:
                actions.append({"action": "propose_close", "issue": observed})
        else:
            record = {f: observed[f] for f in ("asset", "control", "owner", "severity", "status", "evidence_ref")}
            open_issues.append(record)
            action = "create" if before is None else "update" if any(
                record[k] != before.get(k) for k in ("owner", "severity", "status")
            ) else "no_change"
            if action != "no_change":
                actions.append({"action": action, "issue": record})
    return {
        "mode": "offline_preview_only",
        "as_of": current_time.isoformat(),
        "actions": actions,
        "next_ledger": {"as_of": current_time.isoformat(), "open": open_issues},
    }


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("report", type=Path)
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    try:
        outcome = plan(json.loads(args.report.read_text()), json.loads(args.ledger.read_text()))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Cannot reconcile: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(outcome, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
