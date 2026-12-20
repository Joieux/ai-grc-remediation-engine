"""Adapt the bundled monitor's JSON into the offline remediation contract."""
import argparse
import json
from pathlib import Path


def convert(report):
    result = {"as_of": report["as_of"], "controls": []}
    for i, row in enumerate(report["results"]):
        result["controls"].append({
            "asset": row["system"], "control": row["control"], "owner": row["owner"],
            "severity": row["severity"].lower(), "status": row["status"].lower(),
            "evidence_ref": f"monitor/{report['as_of']}/results/{i}",
        })
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(convert(json.loads(args.input.read_text())), indent=2))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(2, f"Cannot adapt monitor report: {exc}\n")
