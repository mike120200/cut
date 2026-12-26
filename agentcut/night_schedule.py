"""Daily macOS and Windows timers for explicitly enabled tasks."""

import os
import signal
import subprocess
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from .i18n import catalog
from .night import draft_key, report_directory, report_path, save_report
from .night_checks import diagnostics, provider_config, quota, runtime
from .night_timers import (
    RETRY_MINUTES,
    START_WINDOW_MINUTES,
    MacTimers,
    WindowsTimers,
    windows_command,
)
from .project import check, get, put


def invoke(job, draft, ui):
    """Use the installed CLI's login without passing API keys or shell commands."""
    provider = job["provider"]
    prefix, env = runtime(job)
    prompt = ui["prompt"] + "\n\n" + draft["task"]
    with TemporaryDirectory() as tmp:
        answer = Path(tmp) / "answer.txt"
        if provider == "codex":
            command = [
                *prefix,
                "exec",
                "--sandbox",
                "read-only",
                "--ignore-user-config",
                "--ephemeral",
                "--skip-git-repo-check",
                "--output-last-message",
                str(answer),
                "-",
            ]
        elif provider == "agy":
            command = [
                *prefix,
                "--mode",
                "plan",
                "--sandbox",
                "--disable-slash-commands",
                "--settings",
                '{"toolPermission":"request-review"}',
                "-p",
                prompt,
            ]
        else:
            raise ValueError(ui["quota_auth"])
        with subprocess.Popen(
            command,
            cwd=job["workdir"],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE if provider == "agy" else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=sys.platform != "win32",
        ) as process:
            try:
                output, _ = process.communicate(
                    prompt.encode() if provider == "codex" else b"", timeout=1200
                )
            except subprocess.TimeoutExpired:
                try:
                    if sys.platform == "win32":
                        windows_command(
                            "taskkill.exe", "/T", "/F", "/PID", str(process.pid)
                        )
                        if process.poll() is None:
                            process.kill()
                    else:
                        os.killpg(process.pid, signal.SIGKILL)
                except (OSError, subprocess.SubprocessError):
                    if process.poll() is None:
                        process.kill()
                process.wait()
                return "failed", ui["timeout"]
        if process.returncode:
            return "failed", ui["exit"].format(code=process.returncode)
        if provider == "codex":
            result = answer.read_text(encoding="utf-8") if answer.is_file() else ""
        else:
            result = output.decode("utf-8", errors="replace")
        return ("completed", result) if result.strip() else ("failed", ui["no_result"])


def trigger(job, folder, event, now):
    draft = job["draft"]
    ui = catalog(draft["language"])["night"]
    report = draft["report"]
    clock = draft["start"] if event == "run" else report["time"]
    due = datetime.combine(now.date(), time.fromisoformat(clock))
    if due > now:
        due -= timedelta(days=1)
    day = (
        due.date()
        if event == "run"
        else due.date() - timedelta(days=report["day_offset"])
    )
    start = datetime.combine(day, time.fromisoformat(draft["start"]))
    if start < datetime.fromisoformat(job["since"]):
        return
    state = folder / f"{day}.json"
    saved = get(state) if state.exists() else {}
    started = datetime.fromisoformat(saved.get("started", start.isoformat()))
    if report_path(draft, day).exists():
        return
    report_at = datetime.combine(
        day + timedelta(days=report["day_offset"]), time.fromisoformat(report["time"])
    )
    expires = start + timedelta(minutes=START_WINDOW_MINUTES)
    deadline = min(expires, report_at)
    claim = folder / f"{day}.claimed"

    def skip_expired():
        reason = ui["start_expired" if expires <= report_at else "report_cutoff"]
        summary = saved.get("summary", ui["no_run"]) + " " + reason
        result = {**saved, "status": "skipped", "summary": summary}
        put(state, result)
        return result

    if (
        now >= deadline
        and not claim.exists()
        and (not saved or saved["status"] == "waiting")
    ):
        saved = skip_expired()
    if event == "report":
        status, summary = (
            saved.get("status", "skipped"),
            saved.get("summary", ui["no_run"]),
        )
        if status == "running" and now - started > timedelta(minutes=21):
            status, summary = "failed", ui["interrupted"]
        print(save_report(draft, day, status, summary, ui))
        return

    if claim.exists() or (saved and saved["status"] != "waiting"):
        return

    before = monotonic()
    availability = quota(job)
    checked = now + timedelta(seconds=monotonic() - before)
    if report_path(draft, day).exists() or claim.exists():
        return
    if checked >= deadline:
        skip_expired()
        return
    if availability != "ready":
        put(
            state,
            {
                "status": "waiting",
                "summary": ui["quota_" + availability],
                "checked": checked.isoformat(timespec="seconds"),
            },
        )
        return
    # Claim only once quota is available. Never replay a dispatched prompt.
    try:
        claim.touch(exist_ok=False, mode=0o600)
    except FileExistsError:
        return
    put(
        state,
        {"status": "running", "summary": ui["pending"], "started": checked.isoformat()},
    )
    try:
        status, summary = invoke(job, draft, ui)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        status, summary = "failed", ui["error"].format(error=type(exc).__name__)
    put(state, {"status": status, "summary": summary, "started": checked.isoformat()})


def schedule(args):
    path = args.draft.expanduser().resolve()
    # The job identifier is scoped to the workspace even for identical drafts.
    check(
        path.parent.name == "drafts"
        and path.parent.parent.name == "night"
        and path.stem.isalnum()
        and len(path.stem) == 20,
        "Use the path printed by night setup",
    )
    folder = path.parent.parent / "jobs" / path.stem
    settings = folder / "active.json"
    if args.action == "trigger":
        if settings.exists():
            trigger(get(settings), folder, args.event, datetime.now())
        return
    ui = catalog(get(path)["language"] if path.exists() else args.lang or "en-US")[
        "night"
    ]
    if args.action == "enable":
        draft = get(path)
        check(path.stem == draft_key(draft), ui["changed"])
        workdir = args.workdir.expanduser().resolve()
        check(workdir.is_dir(), ui["workdir"])
        config = provider_config(args.provider, ui)
        destination = draft["report"].get("directory")
        check(destination and Path(destination).is_absolute(), ui["missing_directory"])
        check(
            report_directory(destination, workdir) == Path(destination),
            ui["invalid_directory"],
        )
        print(
            ui["plan"].format(
                provider=config["cli"],
                workdir=workdir,
                start=draft["start"],
                task=draft["task"],
                report=draft["report"]["time"],
                directory=destination,
            )
        )
        if draft["report"].get("also_notify"):
            print(
                ui["preference_preview"].format(
                    preference=draft["report"]["also_notify"]
                )
            )
        diagnostics(ui, [args.provider], workdir, destination)
        print(ui["retry"])
        if args.preview:
            return
    check(sys.platform in {"darwin", "win32"}, ui["platform"])
    timers = (WindowsTimers if sys.platform == "win32" else MacTimers)(
        ui["launch_error"]
    )
    prefix = "local.agentcut.night." + draft_key(str(path))
    labels = {event: f"{prefix}.{event}" for event in ("run", "report")}
    loaded = {event: timers.loaded(label) for event, label in labels.items()}
    if args.action == "status":
        print(ui["status_line"].format(enabled=settings.exists(), **loaded))
        if settings.exists():
            job = get(settings)
            print(job["provider"], job["workdir"], job["draft"]["report"]["directory"])
            records = sorted(folder.glob("????-??-??.json"))
            if records:
                latest = get(records[-1])
                print(records[-1].stem, ui["status"][latest["status"]])
                if latest["status"] == "waiting":
                    print(latest["checked"], latest["summary"])
        print(folder)
        return
    if args.action == "disable":
        settings.unlink(missing_ok=True)
        for label in labels.values():
            timers.remove(label)
        print(ui["disabled"])
        return

    if settings.exists():
        current = get(settings)
        check(
            all(loaded.values())
            and current.get("retry_minutes") == RETRY_MINUTES
            and current["provider"] == args.provider
            and current["workdir"] == str(workdir),
            ui["conflict"],
        )
        print(ui["enabled"], ui["awake"], sep="\n")
        return
    check(not any(loaded.values()), ui["conflict"])
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    job = {
        **config,
        "draft": draft,
        "workdir": str(workdir),
        "since": datetime.now().isoformat(),
        "retry_minutes": RETRY_MINUTES,
    }
    created = []
    try:
        for event, label in labels.items():
            clock = draft["start"] if event == "run" else draft["report"]["time"]
            timers.install(label, event, clock, path, folder, draft["report"]["time"])
            created.append(label)
            check(timers.loaded(label), ui["launch_error"])
        put(settings, job)
    except BaseException:
        for label in created:
            timers.remove(label)
        raise
    print(ui["enabled"], ui["awake"], sep="\n")
