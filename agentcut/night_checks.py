"""Read-only diagnostics and provider quota probes. Never send task content."""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

from .night import report_directory
from .night_timers import windows_command


def runtime(job):
    env = {
        name: os.environ[name]
        for name in (
            "HOME",
            "USER",
            "TMPDIR",
            "LANG",
            "SystemRoot",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "TEMP",
            "TMP",
            "PATHEXT",
            "COMSPEC",
        )
        if name in os.environ
    }
    env["PATH"] = job["path"]
    prefix = [job["node"]] if job.get("node") else []
    return [*prefix, job["cli"]], env


def provider_config(provider, ui):
    cli = shutil.which(provider)
    if not cli:
        raise ValueError(ui["missing_cli"].format(provider=provider))
    node = None
    if sys.platform == "win32" and Path(cli).suffix.lower() != ".exe":
        # Do not pass prompts through a batch script.
        script = Path(cli).parent / "node_modules/@openai/codex/bin/codex.js"
        node = shutil.which("node.exe")
        if provider != "codex" or not node or not script.is_file():
            raise ValueError(ui["exe"])
        cli = str(script)
    paths = [str(Path(node or cli).absolute().parent), str(Path(sys.executable).parent)]
    if sys.platform == "win32":
        paths.extend(os.environ.get("PATH", "").split(os.pathsep))
    else:
        paths.extend(
            [
                "/opt/homebrew/bin",
                "/usr/local/bin",
                "/usr/bin",
                "/bin",
                "/usr/sbin",
                "/sbin",
            ]
        )
    return {
        "provider": provider,
        "cli": str(Path(cli).absolute()),
        "node": node,
        "path": os.pathsep.join(paths),
    }


def codex_limits(prefix, env, cwd):
    # Keep stdin open until the RPC reply. Closing it early stops app-server.
    with subprocess.Popen(
        [*prefix, "app-server", "--stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        cwd=cwd,
        env=env,
    ) as p:
        timer = threading.Timer(18, p.kill)
        timer.start()

        def send(method, **params):
            p.stdin.write((json.dumps({"method": method, **params}) + "\n").encode())
            p.stdin.flush()

        try:
            send(
                "initialize",
                id=1,
                params={
                    "clientInfo": {
                        "name": "agentcut",
                        "title": "AgentCut",
                        "version": "0.2.1",
                    }
                },
            )
            for line in p.stdout:
                message = json.loads(line)
                if message.get("id") == 1:
                    if "error" in message:
                        return None
                    send("initialized")
                    send(
                        "account/rateLimits/read",
                        id=2,
                        params={"excludeResetCreditDetails": True},
                    )
                elif message.get("id") == 2:
                    return message.get("result")
        finally:
            timer.cancel()
            p.stdin.close()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()


def number(value):
    return type(value) in (float, int) and 0 <= value < float("inf")


def codex_quota(data):
    if not isinstance(data, dict):
        return "unknown"
    if data.get("ordinaryUsageAllowed") is False:
        return "empty"
    bucket = (data.get("rateLimitsByLimitId") or {}).get("codex") or data.get(
        "rateLimits"
    )
    if not isinstance(bucket, dict):
        return "unknown"
    if bucket.get("spendControlReached") or bucket.get("rateLimitReachedType"):
        return "empty"
    control = bucket.get("individualLimit")
    if control and control.get("remainingPercent") == 0:
        return "empty"
    windows = [
        bucket.get(k) for k in ("primary", "secondary") if bucket.get(k) is not None
    ]
    if not windows:
        return "unknown"
    for window in windows:
        used = window.get("usedPercent")
        if not number(used):
            return "unknown"
        if used >= 100:
            return "empty"
    return "ready"


def google_quota(data):
    # Never use paid credit balances as evidence of subscription availability.
    # Without a pinned model group require every reported quota to be available.
    values = []

    def visit(item):
        if isinstance(item, list):
            for child in item:
                visit(child)
        elif isinstance(item, dict):
            for key, value in item.items():
                key = key.lower().replace("_", "")
                if "credit" in key or "balance" in key:
                    continue
                if key in {
                    "remainingpercent",
                    "remainingpercentage",
                    "remainingfraction",
                    "remainingcount",
                    "remainingrequests",
                    "remainingamount",
                }:
                    values.append(value)
                elif key == "remaining" and not isinstance(value, dict):
                    if isinstance(value, str) and re.fullmatch(
                        r"\d+(?:\.\d+)?%?", value
                    ):
                        value = float(value.rstrip("%"))
                    values.append(value)
                elif key in {"quotas", "limits", "buckets", "windows"} and isinstance(
                    value, list
                ):
                    for row in value:
                        before = len(values)
                        visit(row)
                        if before == len(values):
                            values.append(None)
                else:
                    visit(value)

    visit(data)
    if any(number(v) and v == 0 for v in values):
        return "empty"
    return "ready" if values and all(number(v) for v in values) else "unknown"


def quota(job):
    prefix, env = runtime(job)
    try:
        with TemporaryDirectory() as tmp:
            if job["provider"] == "codex":
                auth = subprocess.run(
                    [*prefix, "login", "status"],
                    capture_output=True,
                    timeout=12,
                    env=env,
                    cwd=tmp,
                )
                if (
                    auth.returncode
                    or b"logged in using chatgpt"
                    not in (auth.stdout + auth.stderr).lower()
                ):
                    return "auth"
                return codex_quota(codex_limits(prefix, env, tmp))
            if job["provider"] == "agy":
                response = subprocess.run(
                    [*prefix, "usage", "--json"],
                    capture_output=True,
                    timeout=18,
                    env=env,
                    cwd=tmp,
                )
                if response.returncode:
                    return "unknown"
                return google_quota(json.loads(response.stdout))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError):
        return "unknown"
    return "unknown"


def sleep_settings():
    if sys.platform == "darwin":
        result = subprocess.run(
            ["/usr/bin/pmset", "-g", "custom"], capture_output=True, timeout=5
        )
        timers = {}
        source = None
        for line in result.stdout.splitlines():
            if b"AC Power" in line:
                source = "ac"
            elif b"Battery Power" in line:
                source = "battery"
            elif source and (match := re.fullmatch(rb"\s*sleep\s+(\d+)\s*", line)):
                timers[source] = int(match[1])
        return timers
    if sys.platform == "win32":
        result = windows_command(
            "powercfg.exe", "/query", "SCHEME_CURRENT", "SUB_SLEEP", "STANDBYIDLE"
        )
        if result.returncode == 0:
            indexes = re.findall(
                rb"0x([0-9a-fA-F]+)", result.stdout.replace(b"\0", b"")
            )
            if len(indexes) >= 2:
                return {
                    "ac": int(indexes[-2], 16) / 60,
                    "battery": int(indexes[-1], 16) / 60,
                }
    return {}


def diagnostics(ui, providers, workdir=None, destination=None):
    print(
        f"{'macOS ' + platform.mac_ver()[0] if sys.platform == 'darwin' else platform.system() + ' ' + platform.release()} · Python {platform.python_version()}"
    )
    try:
        if sys.platform == "darwin":
            ok = (
                subprocess.run(
                    ["/bin/launchctl", "print", f"gui/{os.getuid()}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                ).returncode
                == 0
            )
        elif sys.platform == "win32":
            ok = (
                windows_command(
                    "schtasks.exe", "/Query", "/FO", "CSV", "/NH"
                ).returncode
                == 0
            )
        else:
            ok = False
    except (OSError, subprocess.SubprocessError):
        ok = False
    print(ui["scheduler_ok" if ok else "scheduler_warn"])
    try:
        settings = sleep_settings()
    except (OSError, subprocess.SubprocessError):
        settings = {}
    if settings:
        print(
            ui["sleep"].format(
                minutes=", ".join(
                    f"{ui[source]} {m:g}" for source, m in settings.items()
                )
            )
        )
    else:
        print(ui["sleep_unknown"])
    if workdir is not None:
        print(
            ui["workdir_check"],
            workdir,
            os.access(workdir, os.R_OK | os.X_OK) and workdir.is_dir(),
        )
    if destination:
        print(
            ui["directory_check"],
            destination,
            bool(report_directory(destination, Path.home())),
        )
    for provider in providers:
        try:
            config = provider_config(provider, ui)
        except ValueError as error:
            print(error)
            continue
        print(provider, config["cli"], ui["quota_" + quota(config)])
