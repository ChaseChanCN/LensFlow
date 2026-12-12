"""Bounded local Windows/WSL discovery. Never opens a remote Docker endpoint."""

import argparse
import json
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from .build_release import Engine, host_memory
from .common import ROOT, Refused, canonical, path_under, write_new

WINDOWS = r"""
$locations=@('C:\Program Files','C:\Program Files (x86)',"$env:LOCALAPPDATA\Programs")
$dirs=@(foreach($p in $locations){Get-ChildItem -LiteralPath $p -Directory -ErrorAction SilentlyContinue | Where-Object Name -Match 'Docker|Podman|Rancher|Container|BuildKit' | Select-Object -ExpandProperty FullName})
$keys=@('HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*')
$installed=@(Get-ItemProperty -Path $keys -ErrorAction SilentlyContinue | Where-Object {$_.DisplayName -match 'Docker|Podman|Rancher Desktop|BuildKit'} | Select-Object DisplayName,InstallLocation)
$paths=@('C:\Program Files\Docker\Docker\resources\bin\docker.exe',"$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe","$env:LOCALAPPDATA\Programs\Docker\Docker\resources\bin\docker.exe")
$paths+=@(Get-Command docker,podman,nerdctl,buildctl -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
foreach($app in $installed){if($app.InstallLocation){$paths+=Join-Path $app.InstallLocation 'resources\bin\docker.exe'}}
$paths=@($paths | Select-Object -Unique | Where-Object {Test-Path -LiteralPath $_})
$signatures=@(foreach($p in $paths){$s=Get-AuthenticodeSignature -LiteralPath $p; [pscustomobject]@{path=$p;status=[string]$s.Status;publisher=$s.SignerCertificate.Subject}})
$vms=@();$vmError=$null
try{$vms=@(Get-VM -ErrorAction Stop | Select-Object Name,State,ProcessorCount,MemoryAssigned)}catch{$vmError=$_.Exception.GetType().Name}
$wsl=@(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss' -ErrorAction SilentlyContinue | ForEach-Object {$d=Get-ItemProperty -LiteralPath $_.PSPath; $p=[Environment]::ExpandEnvironmentVariables($d.BasePath);[pscustomobject]@{name=$d.DistributionName;basePath=$p;vhd=@(Get-ChildItem -LiteralPath $p -Filter '*.vhdx' -File -ErrorAction SilentlyContinue | Select-Object FullName,Length)}})
[pscustomobject]@{installedApps=$installed;candidateDirectories=$dirs;tools=$signatures;services=@(Get-Service | Where-Object Name -Match 'docker|podman|containerd|wsl|vmcompute' | Select-Object Name,@{n='status';e={[string]$_.Status}});pipes=@(Get-ChildItem -LiteralPath '\\.\pipe\' -ErrorAction SilentlyContinue | Where-Object Name -Match 'docker|podman|buildkit|containerd' | Select-Object -ExpandProperty Name);hyperV=$vms;hyperVInventoryError=$vmError;wsl=$wsl} | ConvertTo-Json -Depth 7 -Compress
"""

LINUX = r"""
import json,os,platform,shutil
from pathlib import Path
names=('docker','podman','buildctl','buildkitd','nerdctl','buildah','kaniko','ctr','containerd')
m={s.split(':')[0]:int(s.split()[1]) for s in Path('/proc/meminfo').read_text().splitlines() if len(s.split())>1 and s.split()[1].isdigit()}
disk=os.statvfs('/')
print(json.dumps({'tools':{n:shutil.which(n) for n in names},'sockets':{p:Path(p).exists() for p in ('/var/run/docker.sock','/run/user/1000/podman/podman.sock')},'architecture':platform.machine(),'cpuCount':os.cpu_count(),'totalMemoryKiB':m['MemTotal'],'availableMemoryKiB':m['MemAvailable'],'virtualRootFreeBytes':disk.f_bavail*disk.f_frsize}))
"""


def text(stdout):
    return (
        stdout.decode("utf-16-le" if b"\0" in stdout else "utf-8", errors="replace")
        .lstrip("\ufeff")
        .strip()
    )


def capture(argv, timeout=40):
    result = subprocess.run(
        argv, capture_output=True, check=False, timeout=timeout, shell=False
    )
    return result.returncode, text(result.stdout)


def discover():
    at = datetime.now(UTC).isoformat()
    windows, wsl, engine = {}, {}, None
    commands = []
    if os.name == "nt":
        argv = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS]
        code, output = capture(argv)
        commands.append(
            {
                "command": "fixed Windows install/registry/services/named-pipe/HyperV/WSL metadata inventory",
                "exitCode": code,
            }
        )
        if code == 0:
            windows = json.loads(output)
        exe = str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/wsl.exe")
        if Path(exe).exists():
            for flag in ("--version", "--list"):
                argv = [exe, flag] + (["--verbose"] if flag == "--list" else [])
                code, output = capture(argv)
                wsl[flag] = {"exitCode": code, "output": output}
                commands.append({"argv": argv, "exitCode": code})
            if any(d.get("name") == "Ubuntu" for d in windows.get("wsl", [])):
                argv = [
                    exe,
                    "--distribution",
                    "Ubuntu",
                    "--exec",
                    "/usr/bin/python3",
                    "-c",
                    LINUX,
                ]
                code, output = capture(argv)
                commands.append(
                    {
                        "command": "fixed Ubuntu Python read-only tools/socket/resource inventory",
                        "exitCode": code,
                    }
                )
                wsl["ubuntu"] = (
                    json.loads(output)
                    if code == 0
                    else {"status": "DISCOVERY_FAILED", "exitCode": code}
                )
        tools = [
            t
            for t in windows.get("tools", [])
            if Path(t["path"]).name.lower() == "docker.exe"
            and t["status"] == "Valid"
            and "Docker" in (t.get("publisher") or "")
        ]
        endpoints = windows.get("pipes", [])
        if tools and any("docker" in p.lower() for p in endpoints):
            endpoint = (
                "npipe:////./pipe/dockerDesktopLinuxEngine"
                if "dockerDesktopLinuxEngine" in endpoints
                else "npipe:////./pipe/docker_engine"
            )
            local = Engine(
                tools[0]["path"], endpoint, ROOT / "docs/staging-build/evidence"
            )
            try:
                engine = {
                    "status": "VERIFIED_BUILDER",
                    "docker": tools[0]["path"],
                    "endpoint": endpoint,
                    "info": local.confirm_local_linux(),
                    "commands": local.records,
                }
            except Exception as exc:  # noqa: BLE001 -- do not persist raw engine diagnostics
                engine = {
                    "status": str(exc)
                    if isinstance(exc, Refused)
                    else "ENGINE_DISCOVERY_FAILED",
                    "commands": local.records,
                }
    disk = shutil.disk_usage(ROOT)
    return {
        "at": at,
        "environment": "local Windows/WSL only",
        "windows": windows,
        "wsl": wsl,
        "engine": engine,
        "status": "VERIFIED_BUILDER"
        if engine and engine["status"] == "VERIFIED_BUILDER"
        else "BUILD_BLOCKED_NO_EXECUTABLE_BUILDER",
        "resources": {
            "cpuCount": os.cpu_count(),
            "memoryTotalBytes": host_memory()["total"],
            "memoryAvailableBytes": host_memory()["available"],
            "artifactFilesystemFreeBytes": disk.free,
            "artifactFilesystemTotalBytes": disk.total,
            "conservativeBuildFreeDiskRequiredBytes": 10 * 1024**3,
            "budgetPassed": disk.free >= 10 * 1024**3
            and host_memory()["available"] >= 2 * 1024**3,
            "wslVirtualFreeNotHostCapacity": True,
        },
        "commands": commands,
        "remoteConnections": 0,
        "installedSoftware": False,
        "unknownVmOrRemoteCiConnections": 0,
        "productionCredentialsRead": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if not args.output.startswith("docs/staging-build/evidence/"):
        raise Refused("DISCOVERY_EVIDENCE_SCOPE")
    result = discover()
    write_new(path_under(ROOT, args.output), result)
    print(
        canonical(
            {
                "status": result["status"],
                "resources": result["resources"],
                "engine": result["engine"],
            }
        ).decode(),
        end="",
    )
