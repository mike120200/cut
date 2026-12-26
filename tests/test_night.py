import plistlib
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from agentcut import night_checks, night_schedule, night_timers
from agentcut.__main__ import main
from agentcut.project import get


def setup_cli(root, monkeypatch, *args, lang="zh-CN"):
    monkeypatch.setattr(
        sys,
        "argv",
        ["agentcut", "--root", str(root), "--lang", lang, "night", "setup", *args],
    )
    main()


def test_overnight_draft(tmp_path, monkeypatch, capsys):
    answers = iter(
        [
            "24:00",
            "23:30",
            " ",
            "检查新增素材",
            "25:11",
            "08:00",
            "",
            "报告 目录",
            "是",
            "飞书的剪辑群",
            "是",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    setup_cli(tmp_path, monkeypatch)
    preview = capsys.readouterr().out
    assert "次日 08:00" in preview
    (path,) = (tmp_path / ".agentcut/night/drafts").glob("*.json")
    data = get(path)
    assert data["enabled"] is False
    assert data["start"] == "23:30" and data["task"] == "检查新增素材"
    assert data["report"] == {
        "time": "08:00",
        "day_offset": 1,
        "format": "markdown",
        "directory": str(tmp_path / "报告 目录"),
        "also_notify": "飞书的剪辑群",
    }
    assert "飞书的剪辑群" in preview
    assert not (tmp_path / "报告 目录").exists()
    command = [
        "night",
        "report",
        str(path),
        "--date",
        "2026-12-31",
        "--status",
        "completed",
        "--summary",
        "分析 12 个素材",
    ]
    monkeypatch.setattr(sys, "argv", ["agentcut", *command])
    main()
    (report,) = (tmp_path / "报告 目录").glob("*.md")
    assert str(report).replace("2026-12-31", "YYYY-MM-DD") in preview
    contents = report.read_text()
    assert "2027-01-01 08:00" in contents and "分析 12 个素材" in contents
    with pytest.raises(ValueError, match="未覆盖"):
        main()
    assert report.read_text() == contents


def test_repeat_save(tmp_path, monkeypatch, capsys):
    for _ in range(2):
        setup_cli(
            tmp_path,
            monkeypatch,
            "--at",
            "01:00",
            "--task",
            "Review new footage",
            "--report-at",
            "08:00",
            "--report-dir",
            str(tmp_path / "reports"),
            "--save",
            lang="en-US",
        )
    assert "same day at 08:00" in capsys.readouterr().out
    (path,) = tmp_path.rglob("*.json")
    assert get(path)["report"]["day_offset"] == 0


def test_cancel(tmp_path, monkeypatch):
    answers = iter(["01:00", "测试", "08:00", "reports", "", ""])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    setup_cli(tmp_path, monkeypatch)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("report", ["01:00", "12:60", "8am", "25:00"])
def test_invalid_report(tmp_path, monkeypatch, report):
    with pytest.raises(ValueError, match="HH:MM"):
        setup_cli(
            tmp_path,
            monkeypatch,
            "--at",
            "01:00",
            "--task",
            "测试",
            "--report-at",
            report,
        )
    assert not list(tmp_path.iterdir())


def test_required_directory(tmp_path, monkeypatch):
    existing = tmp_path / "file"
    existing.write_text("original")
    for directory in ("", str(existing), str(existing / "reports")):
        with pytest.raises(ValueError, match="文件夹"):
            setup_cli(
                tmp_path,
                monkeypatch,
                "--at",
                "01:00",
                "--task",
                "检查",
                "--report-at",
                "08:00",
                "--report-dir",
                directory,
                "--save",
            )
    assert existing.read_text() == "original"


@pytest.fixture
def task(tmp_path, monkeypatch):
    if sys.platform == "win32":
        pytest.skip("macOS LaunchAgent test")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sys, "platform", "darwin")
    answers = iter(["23:30", "检查内容", "08:00", "~/报告", "", "y"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    setup_cli(tmp_path, monkeypatch)
    (draft,) = tmp_path.rglob("*.json")
    assert "also_notify" not in get(draft)["report"]
    cli = tmp_path / "codex"
    cli.write_text("""#!/bin/sh
if [ "$1" = login ]; then echo 'Logged in using ChatGPT' >&2; exit 0; fi
while [ "$1" != --output-last-message ]; do shift; done
cat > "$2"
""")
    cli.chmod(0o700)
    monkeypatch.setattr(night_checks.shutil, "which", lambda provider: str(cli))
    monkeypatch.setattr(night_schedule, "diagnostics", lambda *args: None)
    monkeypatch.setattr(night_schedule, "quota", lambda job: "ready")
    registered = set()

    def launch(action, *args):
        if action == "bootstrap":
            data = plistlib.loads(Path(args[-1]).read_bytes())
            registered.add(data["Label"])
        if action == "print":
            return int(args[0].split("/")[-1] not in registered)
        if action == "bootout":
            registered.remove(args[0].split("/")[-1])
        return 0

    monkeypatch.setattr(night_timers, "launch", launch)

    def call(action, *extra):
        cmd = ["agentcut", "night", action, str(draft)]
        if action == "enable":
            cmd += ["--provider", "codex", "--workdir", str(tmp_path)]
        monkeypatch.setattr(sys, "argv", cmd + list(extra))
        main()

    return call, registered


def test_timer_lifecycle(task, tmp_path, monkeypatch):
    call, registered = task
    call("enable", "--preview")
    assert not registered and not list(tmp_path.rglob("*.plist"))
    call("enable")
    call("enable")
    call("status")
    assert len(registered) == 2
    for p in tmp_path.rglob("*.plist"):
        plist = plistlib.loads(p.read_bytes())
        event = plist["ProgramArguments"][-1]
        when = plist["StartCalendarInterval"]
        if event == "run":
            assert len(when) == 13
            assert when[-1] == {"Hour": 0, "Minute": 30}
            when = when[0]
        assert (when["Hour"], when["Minute"]) == (
            (23, 30) if event == "run" else (8, 0)
        )
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["since"] = "2026-12-29T18:00:00"
    run = datetime(2026, 12, 31, 23, 30)
    report = datetime(2027, 1, 1, 8, 0)
    night_schedule.trigger(job, active.parent, "run", run)
    state = get(active.parent / "2026-12-31.json")
    assert state["status"] == "completed" and "检查内容" in state["summary"]
    monkeypatch.setattr(
        night_schedule, "invoke", lambda *_: pytest.fail("duplicate call")
    )
    night_schedule.trigger(job, active.parent, "run", run)
    for _ in range(2):
        night_schedule.trigger(job, active.parent, "report", report)
    (result,) = (tmp_path / "报告").glob("*.md")
    assert "已完成" in result.read_text()
    call("disable")
    assert not active.exists() and not registered and result.exists()
    call("trigger", "run")
    assert not list(tmp_path.rglob("*.plist"))


def test_failed_install(task, tmp_path, monkeypatch):
    call, registered = task
    original = night_timers.launch

    def launch(action, *args):
        if action == "bootstrap" and registered:
            return 1
        return original(action, *args)

    monkeypatch.setattr(night_timers, "launch", launch)
    with pytest.raises(ValueError, match="系统任务计划"):
        call("enable")
    assert not list(tmp_path.rglob("*.plist")) and not registered
    assert not list(tmp_path.rglob("active.json"))


@pytest.mark.parametrize("minute", [30, 50])
def test_failure_report(task, tmp_path, monkeypatch, minute):
    call, _ = task
    call("enable")
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["since"] = "2026-12-29T18:00:00"

    def fail(*_):
        raise OSError("details must not appear in reports")

    monkeypatch.setattr(night_schedule, "invoke", fail)
    night_schedule.trigger(
        job, active.parent, "run", datetime(2026, 12, 31, 23, minute)
    )
    night_schedule.trigger(job, active.parent, "report", datetime(2027, 1, 1, 8, 0))
    (report,) = (tmp_path / "报告").glob("*.md")
    assert "运行失败" in report.read_text() and "details" not in report.read_text()


def test_windows_timers(tmp_path, monkeypatch):
    root = tmp_path / "示例 & work"
    setup_cli(
        root,
        monkeypatch,
        "--at",
        "01:07",
        "--task",
        "private-input",
        "--report-at",
        "09:08",
        "--report-dir",
        "reports",
        "--save",
    )
    (draft,) = root.rglob("*.json")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(
        night_checks.shutil, "which", lambda name: str(tmp_path / "codex.exe")
    )
    monkeypatch.setattr(night_schedule, "diagnostics", lambda *args: None)
    definitions = {}

    def win(tool, *args):
        if tool == "whoami.exe":
            return SimpleNamespace(
                returncode=0, stdout=b'"User","S-1-5-21-1234-1234-1001"'
            )
        action, _, label, *rest = args
        if action == "/Create":
            assert label not in definitions
            xml = ET.fromstring(Path(rest[-1]).read_bytes())
            assert xml.get("version") == "1.3"
            ns = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
            assert xml.findtext(".//" + ns + "LogonType") == "InteractiveToken"
            assert xml.findtext(".//" + ns + "RunLevel") == "LeastPrivilege"
            assert xml.findtext(".//" + ns + "StartWhenAvailable") == "true"
            assert xml.find(".//" + ns + "WakeToRun") is None
            trigger = xml.find(".//" + ns + "CalendarTrigger")
            assert trigger[0].tag == ns + "StartBoundary"
            interval = xml.findtext(".//" + ns + "Interval")
            assert interval == ("PT5M" if label.endswith(".run") else None)
            duration = xml.findtext(".//" + ns + "Duration")
            assert duration == ("PT60M" if label.endswith(".run") else None)
            command = xml.findtext(".//" + ns + "Arguments")
            assert str(draft) in command and "private-input" not in command
            definitions[label] = xml.findtext(".//" + ns + "StartBoundary")
        elif action == "/Delete":
            del definitions[label]
        else:
            assert action == "/Query"
            return SimpleNamespace(returncode=int(label not in definitions))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(night_timers, "windows_command", win)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "agentcut",
            "night",
            "enable",
            str(draft),
            "--provider",
            "codex",
            "--workdir",
            str(tmp_path),
        ],
    )
    main()
    main()
    assert sorted(t[-8:] for t in definitions.values()) == ["01:07:00", "09:08:00"]
    monkeypatch.setattr(sys, "argv", ["agentcut", "night", "disable", str(draft)])
    main()
    assert not definitions


def test_optional_destination(tmp_path, monkeypatch):
    answers = iter(["01:00", "审查清单", "07:00", "报告", "飞书", "剪辑群", "是"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    setup_cli(tmp_path, monkeypatch)
    (draft,) = tmp_path.rglob("*.json")
    assert get(draft)["report"]["also_notify"] == "飞书 · 剪辑群"


def test_google_command_and_auth_failure(task, tmp_path):
    call, _ = task
    call("enable")
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["provider"] = "agy"
    cli = Path(job["cli"])
    cli.write_text("""#!/bin/sh
if [ "$1" = usage ]; then echo '{"ok": true}'; exit 0; fi
[ "$1" = --mode ] && [ "$2" = plan ] && echo "Analysis ready"
""")
    ui = night_schedule.catalog("en-US")["night"]
    assert night_schedule.invoke(job, job["draft"], ui) == (
        "completed",
        "Analysis ready\n",
    )
    cli.write_text("#!/bin/sh\nexit 1\n")
    for provider in ("agy", "codex"):
        job["provider"] = provider
        assert night_checks.quota(job) in {"unknown", "auth"}


def test_quota_recovery(task, monkeypatch, tmp_path, capsys):
    call, _ = task
    call("enable")
    assert "请勿合盖" in capsys.readouterr().out
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["since"] = "2026-12-29T18:00:00"
    responses = iter(["empty", "unknown", "ready"])
    monkeypatch.setattr(night_schedule, "quota", lambda job: next(responses))
    calls = []

    def execute(*args):
        calls.append(args)
        return "completed", "ok"

    monkeypatch.setattr(night_schedule, "invoke", execute)
    for now in [datetime(2026, 12, 31, 23, 30), datetime(2027, 1, 1, 0, 10)]:
        night_schedule.trigger(job, active.parent, "run", now)
        assert not calls and not list(active.parent.glob("*.claimed"))
        assert get(active.parent / "2026-12-31.json")["status"] == "waiting"
    for minute in (15, 20):
        night_schedule.trigger(
            job, active.parent, "run", datetime(2027, 1, 1, 0, minute)
        )
    assert len(calls) == 1
    assert get(active.parent / "2026-12-31.json")["status"] == "completed"


@pytest.mark.parametrize("events", [("report", "run"), ("run", "report")])
def test_quota_deadline(task, monkeypatch, tmp_path, events):
    call, _ = task
    call("enable")
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["since"] = "2026-12-29T18:00:00"
    monkeypatch.setattr(night_schedule, "quota", lambda job: "empty")
    night_schedule.trigger(job, active.parent, "run", datetime(2026, 12, 31, 23, 30))
    monkeypatch.setattr(
        night_schedule, "quota", lambda job: pytest.fail("quota after deadline")
    )
    for event in events:
        night_schedule.trigger(job, active.parent, event, datetime(2027, 1, 1, 8))
    (report,) = tmp_path.rglob("*.md")
    assert "额度不足" in report.read_text() and "已跳过" in report.read_text()


def test_quota_formats():
    bucket = {"primary": {"usedPercent": 72}, "secondary": {"usedPercent": 100}}
    data = {"rateLimitsByLimitId": {"codex": bucket}}
    assert night_checks.codex_quota(data) == "empty"
    bucket["secondary"]["usedPercent"] = 2
    assert night_checks.codex_quota(data) == "ready"
    data["ordinaryUsageAllowed"] = False
    assert night_checks.codex_quota(data) == "empty"
    assert night_checks.codex_quota({"rateLimits": {}}) == "unknown"
    assert (
        night_checks.google_quota(
            {"quotas": [{"remainingFraction": 0.4}, {"remaining": "0%"}]}
        )
        == "empty"
    )
    assert night_checks.google_quota({"quotas": [{"remaining_count": 2}]}) == "ready"
    assert night_checks.google_quota({"credits": {"remaining": 32}}) == "unknown"
    assert night_checks.google_quota({"quotas": [{"remaining": 1}, {}]}) == "unknown"


def test_short_windows():
    assert night_timers.calendar("run", "23:59", "00:02") == [
        {"Hour": 23, "Minute": 59}
    ]
    assert night_timers.calendar("run", "01:02", "01:13")[-1]["Minute"] == 12


def test_sleep_diagnostics(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(
        night_checks.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            stdout=b"Battery Power:\n sleep 5\n displaysleep 1\nAC Power:\n sleep 0\n"
        ),
    )
    assert night_checks.sleep_settings() == {"battery": 5, "ac": 0}
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(
        night_checks,
        "windows_command",
        lambda *a: SimpleNamespace(returncode=0, stdout=b"AC 0x00000000 DC 0x0000012c"),
    )
    assert night_checks.sleep_settings() == {"ac": 0, "battery": 5}


def test_rpc_handshake(tmp_path):
    script = tmp_path / "probe.py"
    script.write_text("""import sys,json
assert json.loads(input())["method"] == "initialize"
print('{"id":1,"result":{}}',flush=True)
assert json.loads(input())["method"] == "initialized"
assert json.loads(input())["method"] == "account/rateLimits/read"
print('{"id":2,"result":{"rateLimits":{"primary":{"usedPercent":42}}}}',flush=True)
""")
    data = night_checks.codex_limits([sys.executable, str(script)], None, tmp_path)
    assert night_checks.codex_quota(data) == "ready"


def test_first_wake_within_hour_runs_once(task, tmp_path, monkeypatch):
    call, _ = task
    call("enable")
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["since"] = "2026-12-29T18:00:00"
    calls = []

    def execute(*args):
        calls.append(args)
        return "completed", "补跑完成"

    monkeypatch.setattr(night_schedule, "invoke", execute)
    for minute in (25, 30):
        night_schedule.trigger(
            job, active.parent, "run", datetime(2027, 1, 1, 0, minute)
        )
    assert len(calls) == 1
    night_schedule.trigger(job, active.parent, "report", datetime(2027, 1, 1, 8))
    (report,) = tmp_path.rglob("*.md")
    assert report.name.startswith("2026-12-31") and "补跑完成" in report.read_text()


@pytest.mark.parametrize("waiting", [True, False])
@pytest.mark.parametrize("minute", [30, 35])
def test_one_hour_cutoff(task, tmp_path, monkeypatch, waiting, minute):
    call, _ = task
    call("enable")
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["since"] = "2026-12-29T18:00:00"
    if waiting:
        monkeypatch.setattr(night_schedule, "quota", lambda job: "empty")
        night_schedule.trigger(job, active.parent, "run", datetime(2027, 1, 1, 0, 25))
    monkeypatch.setattr(night_schedule, "quota", lambda job: pytest.fail("expired"))
    night_schedule.trigger(job, active.parent, "run", datetime(2027, 1, 1, 0, minute))
    assert get(active.parent / "2026-12-31.json")["status"] == "skipped"
    assert not list(active.parent.glob("*.claimed"))
    night_schedule.trigger(job, active.parent, "report", datetime(2027, 1, 1, 8))
    (report,) = tmp_path.rglob("*.md")
    assert "满 1 小时" in report.read_text()
    if waiting:
        assert "额度不足" in report.read_text()


def test_earlier_report_cutoff(task, tmp_path, monkeypatch):
    call, _ = task
    call("enable")
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["since"] = "2026-12-29T18:00:00"
    job["draft"]["report"]["time"] = "00:05"
    monkeypatch.setattr(night_schedule, "quota", lambda job: pytest.fail("expired"))
    night_schedule.trigger(job, active.parent, "report", datetime(2027, 1, 1, 0, 5))
    (report,) = tmp_path.rglob("*.md")
    assert "已到报告时间" in report.read_text()


def test_expiry_during_quota_check(task, tmp_path, monkeypatch):
    call, _ = task
    call("enable")
    (active,) = tmp_path.rglob("active.json")
    job = get(active)
    job["since"] = "2026-12-29T18:00:00"
    clock = iter([0, 3])
    monkeypatch.setattr(night_schedule, "monotonic", lambda: next(clock))
    monkeypatch.setattr(
        night_schedule, "invoke", lambda *_: pytest.fail("late dispatch")
    )
    night_schedule.trigger(job, active.parent, "run", datetime(2027, 1, 1, 0, 29, 59))
    assert get(active.parent / "2026-12-31.json")["status"] == "skipped"
