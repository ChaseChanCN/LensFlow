"""Local Windows demo supervisor. The stop file controls only this owned run."""

import argparse
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

from prepare_local_demo import DEMO, KIND, ROOT, demo_environment, owned_root

STOP = threading.Event()
DONE = threading.Event()
_console_handler = None
CURRENT_RUN_ID = None


def save(path, value):
    if not path.resolve().is_relative_to(DEMO.resolve()):
        raise RuntimeError("运行文件路径越界")
    temp = path.with_name(path.name + "." + secrets.token_hex(4) + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def ensure_owned():
    if not DEMO.exists():
        DEMO.mkdir()
        (DEMO / "owner.json").write_text(
            json.dumps({"kind": KIND, "project_root": str(ROOT)}), encoding="utf-8"
        )
    root = owned_root()
    for name in ("runtime", "logs"):
        path = root / name
        path.mkdir(exist_ok=True)
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise RuntimeError("运行目录不能是外部链接")


def acquire_lock():
    stream = (DEMO / "runtime" / "launcher.lock").open("a+b")
    stream.seek(0, 2)
    if stream.tell() == 0:
        stream.write(b"0")
        stream.flush()
    stream.seek(0)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        stream.close()
        return None
    return stream


def choose_port(preferred):
    for port in [preferred, *range(preferred + 1, preferred + 100)]:
        if port > 65535:
            break
        with socket.socket() as sock:
            try:
                if os.name == "nt":
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("没有可用的本机演示端口")


def terminate(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        # Only fresh Popen handles from this run; never kill by port/name or saved PID.
        subprocess.run(
            ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def install_console_handler():
    global _console_handler
    if os.name != "nt":
        return
    import ctypes

    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)

    def handler(event):
        STOP.set()
        if event in (2, 5, 6):
            DONE.wait(timeout=4)
        return True

    _console_handler = callback(handler)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(_console_handler, True)


def wait_http(url, processes, *, ready=False):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(120):
        check_stop_request()
        if STOP.is_set():
            raise KeyboardInterrupt
        if any(p.poll() is not None for p in processes):
            raise RuntimeError("服务提前退出，请检查 .demo/logs 下的日志")
        try:
            with opener.open(url, timeout=1) as response:
                body = response.read(1024 * 1024)
                if response.status == 200 and (
                    not ready or json.loads(body).get("status") == "ready"
                ):
                    return
        except (OSError, urllib.error.URLError, ValueError):
            pass
        STOP.wait(0.5)
    raise RuntimeError("服务未在等待时间内就绪，请检查 .demo/logs 下的日志")


def check_stop_request():
    request = DEMO / "runtime" / "stop.json"
    if (
        CURRENT_RUN_ID
        and request.exists()
        and read(request).get("run_id") == CURRENT_RUN_ID
    ):
        STOP.set()


def stop():
    if not (DEMO / "owner.json").exists():
        print("没有已创建的本地演示环境。")
        return
    owned_root()
    session = DEMO / "runtime" / "session.json"
    lock = acquire_lock()
    if lock is not None:
        lock.close()
        print("演示启动器未运行；不会按陈旧 PID 终止其他进程。")
        return
    if not session.exists():
        raise RuntimeError("启动器正在准备数据，请稍后再停止或在启动窗口按 Ctrl+C")
    current = read(session)
    save(DEMO / "runtime" / "stop.json", {"run_id": current["run_id"]})
    for _ in range(100):
        if not session.exists() or read(session).get("run_id") != current["run_id"]:
            print("本次演示服务已停止，演示数据已保留。")
            return
        time.sleep(0.2)
    raise RuntimeError("停止请求已发出；请查看启动窗口是否仍在退出")


def start(args):
    global CURRENT_RUN_ID
    ensure_owned()
    lock = acquire_lock()
    if lock is None:
        session = DEMO / "runtime" / "session.json"
        if session.exists() and read(session).get("frontend_url"):
            current = read(session)
            print("演示已在运行：" + current["frontend_url"])
            if not args.no_browser:
                webbrowser.open(current["frontend_url"])
        else:
            print("另一个启动器正在准备演示，请等待。")
        return
    processes, handles = [], []
    run_id = secrets.token_hex(16)
    CURRENT_RUN_ID = run_id
    runtime = DEMO / "runtime"
    session = runtime / "session.json"
    (runtime / "stop.json").unlink(missing_ok=True)
    if session.exists():
        session.unlink()  # Lock proves any previous record is stale; no PID is used.
    save(
        session,
        {
            "run_id": run_id,
            "phase": "preparing",
            "frontend_url": None,
            "launcher_pid": os.getpid(),
        },
    )
    install_console_handler()
    try:
        print("[1/4] 准备独立演示数据（不会迁移原库）……", flush=True)
        prep_log = (DEMO / "logs" / "prepare.log").open("w", encoding="utf-8")
        handles.append(prep_log)
        # This child only writes the owned .demo tree; retain all diagnostic output.
        prep = subprocess.Popen(
            [
                sys.executable,
                str(ROOT / "scripts" / "prepare_local_demo.py"),
                "prepare",
            ],
            cwd=ROOT / "backend",
            stdout=prep_log,
            stderr=subprocess.STDOUT,
        )
        processes.append(prep)
        while prep.poll() is None:
            check_stop_request()
            if STOP.wait(0.3):
                raise KeyboardInterrupt
        if prep.returncode:
            raise RuntimeError(
                "数据准备失败，详见 .demo/logs/prepare.log；原库保持不变"
            )
        backend_port = choose_port(args.backend_port)
        frontend_port = choose_port(args.frontend_port)
        if backend_port == frontend_port:
            frontend_port = choose_port(frontend_port + 1)
        backend_url = f"http://127.0.0.1:{backend_port}"
        frontend_url = f"http://127.0.0.1:{frontend_port}"
        env = demo_environment(DEMO / "data")
        env["CORS_ORIGINS"] = frontend_url
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0

        def launch(argv, cwd, filename, child_env):
            output = (DEMO / "logs" / filename).open("w", encoding="utf-8")
            handles.append(output)
            process = subprocess.Popen(
                argv,
                cwd=cwd,
                env=child_env,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=flags,
                start_new_session=os.name != "nt",
            )
            processes.append(process)
            return process

        print(f"[2/4] 启动 API：{backend_url}", flush=True)
        backend = launch(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(backend_port),
                "--no-access-log",
            ],
            ROOT / "backend",
            "backend.log",
            env,
        )
        wait_http(backend_url + "/ready", [backend], ready=True)

        print(f"[3/4] 启动主项目前端：{frontend_url}", flush=True)
        config = {
            "root": str(ROOT / "frontend"),
            "envDir": str(ROOT / "frontend"),
            "server": {
                "host": "127.0.0.1",
                "port": frontend_port,
                "strictPort": True,
                "open": False,
                "proxy": {"/api": {"target": backend_url, "changeOrigin": True}},
                "fs": {"strict": True, "allow": [str(ROOT / "frontend")]},
            },
        }
        base_uri = (ROOT / "frontend" / "vite.config.ts").as_uri()
        config_file = runtime / "vite.config.mjs"
        config_file.write_text(
            "import base from "
            + json.dumps(base_uri)
            + ";\nconst overrides="
            + json.dumps(config)
            + ";\nexport default {...base,...overrides,"
            + "server:{...base.server,...overrides.server}};\n",
            encoding="utf-8",
        )
        frontend_env = os.environ.copy()
        frontend_env.update(VITE_API_BASE_URL="", PYTHONUTF8="1")
        node = args.node or "node"
        frontend = launch(
            [
                node,
                str(ROOT / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"),
                "--config",
                str(config_file),
            ],
            ROOT / "frontend",
            "frontend.log",
            frontend_env,
        )
        wait_http(frontend_url, [backend, frontend])
        save(
            session,
            {
                "run_id": run_id,
                "frontend_url": frontend_url,
                "backend_url": backend_url,
                "phase": "ready",
                "launcher_pid": os.getpid(),
                "backend_pid": backend.pid,
                "frontend_pid": frontend.pid,
            },
        )
        print("[4/4] 演示已就绪。", flush=True)
        print(
            "\n主页："
            + frontend_url
            + "\n登录："
            + frontend_url
            + "/login\nAPI 文档："
            + backend_url
            + "/docs",
            flush=True,
        )
        if (DEMO / "data" / "identity-accounts.dpapi").exists():
            print(
                "手机号身份测试环境：凭据由当前 Windows 用户 DPAPI 保护，不在日志中显示。",
                flush=True,
            )
        else:
            print("旧邮箱演示身份已停用，请先完成受控手机号身份初始化。", flush=True)
        print(
            "\n短信服务已开启，微信/通知已关闭。按 Ctrl+C 或双击“停止演示.cmd”停止；数据保留。",
            flush=True,
        )
        if not args.no_browser:
            webbrowser.open(frontend_url)
        while not STOP.wait(0.5):
            request = runtime / "stop.json"
            if request.exists() and read(request).get("run_id") == run_id:
                break
            if backend.poll() is not None or frontend.poll() is not None:
                raise RuntimeError("服务意外退出，请查看 .demo/logs")
    finally:
        for process in reversed(processes):
            try:
                terminate(process)
            except (OSError, subprocess.TimeoutExpired):
                print("一个子进程未正常退出，请检查启动窗口和日志。", file=sys.stderr)
        for handle in handles:
            handle.close()
        if session.exists() and read(session).get("run_id") == run_id:
            session.unlink()
        lock.close()
        DONE.set()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop"])
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--frontend-port", type=int, default=5173)
    parser.add_argument("--node")
    args = parser.parse_args()
    if any(
        port < 1024 or port > 65435 for port in (args.backend_port, args.frontend_port)
    ):
        parser.error("端口范围为 1024..65435")
    try:
        stop() if args.action == "stop" else start(args)
    except KeyboardInterrupt:
        print("\n演示已停止。")
    except Exception as exc:  # noqa: BLE001 -- keep the double-click console error actionable.
        print(f"启动失败（{type(exc).__name__}）：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
