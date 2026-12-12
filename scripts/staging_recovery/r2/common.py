"""Reuse S1-R public input rules; isolate create-only R2 output."""

import argparse
import json
from datetime import datetime

from ..common import ROOT, Refused, load, public_path
from ..redact_diagnostics import redact

OUT = "docs/staging-recovery-r2/evidence"


def instant(value):
    if not isinstance(value, str):
        raise Refused("TIMESTAMP_REQUIRED")
    try:
        result = datetime.fromisoformat(value)
    except ValueError:
        raise Refused("INVALID_TIMESTAMP") from None
    if result.tzinfo is None:
        raise Refused("TIMEZONE_REQUIRED")
    return result


def write_new(root, relative, value):
    if not relative.startswith(OUT + "/") or not relative.endswith(".json"):
        raise Refused("R2_OUTPUT_PATH_REQUIRED")
    path = public_path(root, relative)
    if redact(value) != value:
        raise Refused("UNREDACTED_OUTPUT_REFUSED")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def cli(analyzer):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Public workspace-relative simulated JSON")
    parser.add_argument("--output", help="Create-only R2 evidence JSON")
    args = parser.parse_args()
    try:
        if args.output:
            if not args.output.startswith(OUT + "/") or not args.output.endswith(".json"):
                raise Refused("R2_OUTPUT_PATH_REQUIRED")
            if public_path(ROOT, args.output).exists():
                raise Refused("OUTPUT_EXISTS")
        if not args.input.startswith(OUT + "/") or not args.input.endswith(".json"):
            raise Refused("R2_PROJECTED_INPUT_PATH_REQUIRED")
        data = load(ROOT, args.input)
        if not isinstance(data, dict):
            raise Refused("INPUT_OBJECT_REQUIRED")
        result = analyzer(data)
        if redact(result) != result:
            raise Refused("UNREDACTED_OUTPUT_REFUSED")
        if args.output:
            write_new(ROOT, args.output, result)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return 0 if result.get("ok", False) else 2
    except Exception as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "reason": str(exc) if isinstance(exc, Refused) else "INVALID_INPUT",
                    "exceptionType": type(exc).__name__,
                }
            )
        )
        return 2
