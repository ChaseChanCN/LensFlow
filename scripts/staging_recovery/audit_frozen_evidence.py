"""Recheck historical digests without changing historical files or manifests."""

from .common import OLD, Refused, cli, digest, load, public_path


def check_manifest(root, entries):
    if not isinstance(entries, list) or not entries:
        raise Refused("INVALID_MANIFEST")
    failures, seen = [], set()
    for entry in entries:
        relative = entry["file"]
        if relative in seen:
            raise Refused("DUPLICATE_MANIFEST_ENTRY")
        seen.add(relative)
        path = public_path(root, relative)
        if not path.is_file():
            failures.append({"file": relative, "reason": "MISSING"})
        elif digest(path) != entry["sha256"]:
            failures.append({"file": relative, "reason": "HASH_MISMATCH"})
        elif "bytes" in entry and path.stat().st_size != entry["bytes"]:
            failures.append({"file": relative, "reason": "SIZE_MISMATCH"})
    return {"ok": not failures, "entries": len(entries), "failures": failures}


def audit(root):
    old = check_manifest(root, load(root, OLD + "/evidence-sha256.json"))
    frozen = check_manifest(root, load(root, OLD + "/freeze-manifest-20261024.json")["files"])
    ok = old["ok"] and frozen["ok"] and old["entries"] == 165
    return {
        "ok": ok,
        "status": "VERIFIED_FROZEN_EVIDENCE" if ok else "FROZEN_EVIDENCE_CHANGED",
        "historical": old,
        "freezeReferencesIncludingArchives": frozen,
        "originalFilesModified": False,
        "remoteContact": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(audit))
