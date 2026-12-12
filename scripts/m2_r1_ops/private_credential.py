"""Windows current-user DPAPI; no plaintext password files or printed payload."""

import ctypes
import json
import os
import re
import secrets
import subprocess
from ctypes import wintypes
from pathlib import Path


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_byte))]


def crypt(raw, decrypt=False):
    if os.name != "nt":
        raise RuntimeError("WINDOWS_CURRENT_USER_DPAPI_REQUIRED")
    buffer = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    target = Blob()
    crypto = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    crypto.CryptProtectData.argtypes = [
        ctypes.POINTER(Blob),
        wintypes.LPCWSTR,
        ctypes.POINTER(Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(Blob),
    ]
    crypto.CryptProtectData.restype = wintypes.BOOL
    crypto.CryptUnprotectData.argtypes = [
        ctypes.POINTER(Blob),
        ctypes.c_void_p,
        ctypes.POINTER(Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(Blob),
    ]
    crypto.CryptUnprotectData.restype = wintypes.BOOL
    if decrypt:
        ok = crypto.CryptUnprotectData(
            ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)
        )
    else:
        ok = crypto.CryptProtectData(
            ctypes.byref(source),
            "LensFlow M2-R1 administrator",
            None,
            None,
            None,
            1,
            ctypes.byref(target),
        )
    if not ok:
        raise RuntimeError("DPAPI_OPERATION_FAILED")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree(ctypes.cast(target.data, ctypes.c_void_p))


def payload():
    directory = Path(os.environ["LOCALAPPDATA"]) / "LensFlow/M2-R1/L3-02"
    target = directory / "admin-credential.dpapi"
    if target.is_file():
        body = crypt(target.read_bytes(), decrypt=True)
        value = json.loads(body)
        if (
            set(value) != {"confirmEmail", "password"}
            or value["confirmEmail"] != "staging-admin@lensflow.icu"
            or not isinstance(value["password"], str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{32,64}", value["password"])
        ):
            raise RuntimeError("EXISTING_PRIVATE_CREDENTIAL_NOT_EXPECTED")
        return body
    directory.mkdir(parents=True, exist_ok=False)
    result = subprocess.run(
        ["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, check=True
    )
    import csv

    sid = next(csv.reader(result.stdout.decode().splitlines()))[1]
    assert sid.startswith("S-1-")
    subprocess.run(
        [
            "icacls",
            str(directory),
            "/inheritance:r",
            "/grant:r",
            "*" + sid + ":(OI)(CI)F",
            "*S-1-5-18:(OI)(CI)F",
        ],
        capture_output=True,
        check=True,
    )
    body = json.dumps(
        {
            "confirmEmail": "staging-admin@lensflow.icu",
            "password": secrets.token_urlsafe(32),
        }
    ).encode()
    with target.open("xb") as stream:
        stream.write(crypt(body))
    assert crypt(target.read_bytes(), decrypt=True) == body
    return body
