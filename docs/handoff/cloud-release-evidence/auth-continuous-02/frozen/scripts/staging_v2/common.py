"""Small fail-closed primitives; no network, shell, Docker, or credential discovery."""

import hashlib
import json
import re
import unicodedata
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
FORMAT = "LENSFLOW_SOURCE_MANIFEST_V2"
SHA = re.compile(r"[0-9a-f]{64}\Z")
PRIVATE = {".key", ".pem", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3", ".dump"}


class Refused(ValueError):
    """Only fixed, non-sensitive reason identifiers may cross an evidence boundary."""


def canonical(value):
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def public_bytes(data):
    # A supplementary guard, not a claim that arbitrary secrets can be detected.
    if re.search(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----", data) or re.search(
        rb"eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}", data
    ):
        raise Refused("PRIVATE_CONTENT_REFUSED")
    return data


def relative(name):
    if not isinstance(name, str) or not name or "\\" in name or ":" in name:
        raise Refused("UNSAFE_PATH")
    p = PurePosixPath(name)
    if (
        p.is_absolute()
        or p.as_posix() != name
        or any(
            part in {".", "..", ".git", ".runtime", ".cache", ".wheelhouse"}
            or part.rstrip(" .") != part
            or any(ord(c) < 32 for c in part)
            or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", part)
            for part in p.parts
        )
        or unicodedata.normalize("NFC", name) != name
    ):
        raise Refused("UNSAFE_PATH")
    if any(
        part.lower().startswith(".env") and part != ".env.example" for part in p.parts
    ):
        raise Refused("PRIVATE_PATH")
    if p.suffix.lower() in PRIVATE or any(
        word in p.name.lower()
        for word in ("credentials", "id_rsa", "id_ed25519", "token.json")
    ):
        raise Refused("PRIVATE_PATH")
    return p


def path_under(root, name):
    p = relative(name)
    current = root
    for part in p.parts:
        current = current / part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            raise Refused("LINK_REFUSED")
    if not current.resolve().is_relative_to(root.resolve()):
        raise Refused("PATH_ESCAPED_ROOT")
    return current


def load(path):
    if path.stat().st_size > 8 * 1024 * 1024:
        raise Refused("JSON_BUDGET_EXCEEDED")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise Refused("DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=unique,
        parse_constant=lambda _: (_ for _ in ()).throw(Refused("NONFINITE_JSON")),
    )


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(canonical(value))
