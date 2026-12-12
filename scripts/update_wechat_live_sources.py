"""Scoped client production-data guard; no visual or provider changes."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT.parent / "LensFlow-Wechat"
OUT = ROOT / ".agentwork/live-data-20261119/client-before"
TARGETS = [
    "services/order-runtime.ts", "services/gallery-runtime.ts", "services/delivery-runtime.ts",
    "pages/booking/booking.ts", "pages/bookings/bookings.ts",
    "pages/booking-detail/booking-detail.ts",
]


def main():
    assert not OUT.exists(), "Preserve original preimages"
    changes = {}
    name = "miniprogram/config/env.ts"
    env_path = CLIENT / name
    original = env_path.read_text(encoding="utf8")
    assert "function mockDataEnabled" not in original
    changes[name] = original + (
        "\n// Production must never select a mock repository, even on an inconsistent flag.\n"
        "export function mockDataEnabled(): boolean {\n"
        "  return env.mode !== 'production' && env.useMock;\n}\n"
    )
    for suffix in TARGETS:
        name = "miniprogram/" + suffix
        original = (CLIENT / name).read_text(encoding="utf8")
        assert "env.useMock" in original
        text = original.replace("env.useMock", "mockDataEnabled()")
        # Retain env only if other env fields are used by this module.
        text = text.replace("import { env }", "import { env, mockDataEnabled }")
        text = text.replace("import {env}", "import {env,mockDataEnabled}")
        if "env." not in text:
            text = text.replace("{ env, mockDataEnabled }", "{ mockDataEnabled }")
            text = text.replace("{env,mockDataEnabled}", "{mockDataEnabled}")
        assert "import" in text and "mockDataEnabled }" in text or "mockDataEnabled}" in text
        changes[name] = text
    records = []
    for name, text in changes.items():
        target = CLIENT / name
        before = target.read_bytes()
        backup = OUT / name
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(before)
        after = text.encode()
        target.write_bytes(after)
        records.append({"path": name, "before": hashlib.sha256(before).hexdigest(),
                        "after": hashlib.sha256(after).hexdigest()})
    (OUT.parent / "client-changes.json").write_text(json.dumps(records, indent=2), encoding="utf8")
    print(json.dumps({"updated": len(records), "visualChanges": 0, "deployed": False}))


if __name__ == "__main__":
    main()
