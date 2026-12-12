"""Bounded public-file reads and create-only recovery evidence output."""

import argparse
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
OLD = "docs/staging/evidence"
NEW = "docs/staging-recovery/evidence"
DEPLOYED = "b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305"
CANDIDATE = "97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5"
HOST = "8.138.5.87"
NAMESPACE = "lensflow_s1_7559cb5ce249331c"
OWNER = "s1-owned:07ae4021eb6cb8c822d050e65208c5f0dd8d53454a52c77d2fd777c902a6f886"
BASE = "/opt/lensflow-staging-s1-20261024"
SHA = re.compile(r"[0-9a-f]{64}")


class Refused(ValueError):
    """A static reason code only; never raw input or driver exception text."""


def public_path(root, relative):
    if not isinstance(relative, str) or "\\" in relative or ":" in relative:
        raise Refused("UNSAFE_PATH")
    rel = PurePosixPath(relative)
    if rel.is_absolute() or any(p in {"..", ".git", ".runtime", ".cache"} for p in rel.parts):
        raise Refused("UNSAFE_PATH")
    if not rel.parts or any(p.startswith(".env") and not p.endswith(".example") for p in rel.parts):
        raise Refused("SECRET_PATH")
    if rel.suffix.lower() in {".pem", ".key", ".pfx", ".p12", ".db", ".sqlite", ".dump"}:
        raise Refused("SECRET_PATH")
    root = Path(root).resolve()
    target = root.joinpath(*rel.parts)
    for ancestor in [target, *target.parents]:
        if ancestor == root:
            break
        if ancestor.is_symlink() or ancestor.is_junction():
            raise Refused("LINK_PATH")
    if not target.resolve().is_relative_to(root):
        raise Refused("OUTSIDE_WORKSPACE")
    return target


def digest(path):
    if path.stat().st_size > 64 * 1024 * 1024:
        raise Refused("INPUT_TOO_LARGE")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(root, relative):
    path = public_path(root, relative)
    if path.stat().st_size > 16 * 1024 * 1024:
        raise Refused("INPUT_TOO_LARGE")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise Refused("DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    def invalid_constant(value):
        raise Refused("NON_FINITE_JSON_NUMBER")

    return json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=unique, parse_constant=invalid_constant
    )


def write_new(root, relative, value):
    if not relative.startswith(NEW + "/") or not relative.endswith(".json"):
        raise Refused("OUTPUT_MUST_BE_NEW_RECOVERY_EVIDENCE")
    target = public_path(root, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def cli(analyze, needs_input=False):
    parser = argparse.ArgumentParser(description=__doc__)
    if needs_input:
        parser.add_argument("--input", required=True, help="Workspace-relative simulated JSON")
    parser.add_argument("--output", help="Create-only docs/staging-recovery/evidence/*.json")
    args = parser.parse_args()
    try:
        from .redact_diagnostics import redact

        if args.output:
            if not args.output.startswith(NEW + "/") or not args.output.endswith(".json"):
                raise Refused("OUTPUT_MUST_BE_NEW_RECOVERY_EVIDENCE")
            if public_path(ROOT, args.output).exists():
                raise Refused("OUTPUT_EXISTS")
        if needs_input:
            data = load(ROOT, args.input)
            if not isinstance(data, dict):
                raise Refused("INPUT_OBJECT_REQUIRED")
            result = analyze(data)
        else:
            result = analyze(ROOT)
        result = redact(result)
        if args.output:
            write_new(ROOT, args.output, result)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return 0 if result.get("allowed", True) and result.get("ok", True) else 2
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Refused) else "INVALID_OR_UNAVAILABLE_INPUT"
        print(json.dumps({"ok": False, "reason": reason, "exceptionType": type(exc).__name__}))
        return 2
