"""Native no-echo input and current-user DPAPI, outside all repositories.

No credential values in arguments, JSON evidence, environment dumps or logs.
This command does not make provider calls or change a server configuration.
"""

import argparse
import csv
import getpass
import json
import os
import re
import subprocess
from pathlib import Path

from scripts.m2_r1_ops.private_credential import crypt

FIELDS = ("sms_access_key_id", "sms_access_key_secret", "wechat_app_secret")


def directory():
    return Path(os.environ["LOCALAPPDATA"]) / "LensFlow/M2-R2"


def read():
    path = directory() / "providers.dpapi"
    value = json.loads(crypt(path.read_bytes(), decrypt=True))
    if value.get("version") != 1 or any(not value.get(key) for key in FIELDS):
        raise RuntimeError("PRIVATE_PROVIDER_CONFIGURATION_INVALID")
    return value


def capture():
    folder = directory()
    path = folder / "providers.dpapi"
    if path.exists():
        raise RuntimeError("PRIVATE_PROVIDER_CONFIGURATION_EXISTS_NO_OVERWRITE")
    body = {"version": 1}
    for field in FIELDS:
        value = getpass.getpass(field + " (not echoed): ")
        if not value or len(value) > 256 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise RuntimeError("PRIVATE_VALUE_FORMAT_REJECTED")
        body[field] = value
    body["wechat_app_id"] = "wx17b8a71f38932e97"
    folder.mkdir(parents=True, exist_ok=True)
    reply = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"],
                           capture_output=True, check=True)
    sid = next(csv.reader(reply.stdout.decode().splitlines()))[1]
    if not re.fullmatch(r"S-1-[0-9-]+", sid):
        raise RuntimeError("CURRENT_USER_SID_INVALID")
    subprocess.run([
        "icacls", str(folder), "/inheritance:r", "/grant:r",
        "*" + sid + ":(OI)(CI)F", "*S-1-5-18:(OI)(CI)F",
    ], capture_output=True, check=True)
    with path.open("xb") as stream:
        stream.write(crypt(json.dumps(body).encode()))
    if read() != body:
        raise RuntimeError("DPAPI_READBACK_FAILED")
    print(json.dumps({"status": "PRIVATE_DPAPI_CONFIGURATION_SAVED", "path": str(path)}))


def participant():
    folder = directory()
    path = folder / "participant.dpapi"
    if path.exists():
        raise RuntimeError("PRIVATE_PARTICIPANT_EXISTS_NO_OVERWRITE")
    phone = getpass.getpass("Controlled +86 participant phone (not echoed): ")
    phone = phone if phone.startswith("+86") else "+86" + phone
    if not re.fullmatch(r"\+861[3-9]\d{9}", phone):
        raise RuntimeError("PARTICIPANT_PHONE_INVALID")
    with path.open("xb") as stream:
        stream.write(crypt(json.dumps({"phone": phone, "role": "client"}).encode()))
    assert json.loads(crypt(path.read_bytes(), decrypt=True))["phone"] == phone
    print(json.dumps({"status": "PRIVATE_PARTICIPANT_SAVED", "phonePrinted": False}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["capture", "participant", "status"])
    args = parser.parse_args()
    if args.command == "capture":
        capture()
    elif args.command == "participant":
        participant()
    else:
        path = directory() / "providers.dpapi"
        print(json.dumps({"configured": path.is_file(), "secretsPrinted": False}))


if __name__ == "__main__":
    main()
