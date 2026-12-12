"""Fixed stdin RPC bridge inside the pinned host; never opens a remote port."""

import json
import re
import signal
import subprocess
import sys
from datetime import UTC, datetime


def main(plan, guard, helper_source):
    child = None
    remaining = (datetime.fromisoformat(plan["params"]["expiresAt"]) - datetime.now(UTC)).total_seconds()
    guard.require(0 < remaining <= 1200, "PREPARATION_EXPIRED")
    signal.setitimer(signal.ITIMER_REAL, remaining)
    try:
        guard.host_guard(plan["hostGuard"])
        child_code = "PARAMS=" + repr(plan["params"]) + "\n" + helper_source
        child = subprocess.Popen(
            guard.DOCKER + ["exec", "-i", plan["hostGuard"]["containerIDs"]["api"],
                            "python", "-u", "-c", child_code],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        for _ in range(26):
            request = sys.stdin.buffer.readline(8193)
            guard.require(request and len(request) <= 8192 and request.endswith(b"\n"), "RPC_INPUT_BUDGET")
            child.stdin.write(request)
            child.stdin.flush()
            request = None
            response = child.stdout.readline(8193)
            guard.require(response and len(response) <= 8192 and response.endswith(b"\n"), "RPC_OUTPUT_BUDGET")
            value = json.loads(response)
            sys.stdout.buffer.write(response)
            sys.stdout.buffer.flush()
            if value.get("ok") and value.get("data", {}).get("initialized"):
                break
    except Exception as error:  # noqa: BLE001 - never export subprocess diagnostics.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else "RPC_UNAVAILABLE"
        print(json.dumps({"ok": False, "code": reason}), flush=True)
    finally:
        if child is not None:
            child.stdin.close()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.terminate()  # Own exec client only; never stop the container.
        signal.setitimer(signal.ITIMER_REAL, 0)
