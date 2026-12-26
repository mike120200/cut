"""User-level daily timers. No task contents or secrets in OS definitions."""

import os
import plistlib
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import date, time
from pathlib import Path
from tempfile import TemporaryDirectory

from .project import check

ROOT = Path(__file__).resolve().parent.parent


RETRY_MINUTES = 5
START_WINDOW_MINUTES = 60


def window_minutes(start, end):
    def minute(clock):
        value = time.fromisoformat(clock)
        return value.hour * 60 + value.minute

    return (minute(end) - minute(start)) % 1440


def calendar(event, clock, report):
    start = window_minutes("00:00", clock)
    if event == "report":
        return {"Hour": start // 60, "Minute": start % 60}
    # A tick at the one-hour boundary records the skip without querying quota.
    stop = min(window_minutes(clock, report), START_WINDOW_MINUTES + 1)
    return [
        {"Hour": ((start + offset) // 60) % 24, "Minute": (start + offset) % 60}
        for offset in range(0, stop, RETRY_MINUTES)
    ]


def command(path, event):
    return [sys.executable, "-m", "agentcut", "night", "trigger", str(path), event]


def launch(*args):
    return subprocess.run(
        ["/bin/launchctl", *args], capture_output=True, timeout=15
    ).returncode


class MacTimers:
    def __init__(self, error):
        self.error = error
        self.domain = f"gui/{os.getuid()}"
        self.base = Path.home() / "Library/LaunchAgents"

    def loaded(self, label):
        return launch("print", f"{self.domain}/{label}") == 0

    def remove(self, label):
        if self.loaded(label):
            check(launch("bootout", f"{self.domain}/{label}") == 0, self.error)
        (self.base / f"{label}.plist").unlink(missing_ok=True)

    def install(self, label, event, clock, path, folder, report):
        self.base.mkdir(parents=True, exist_ok=True)
        plist = self.base / f"{label}.plist"
        spec = {
            "Label": label,
            "ProgramArguments": command(path, event),
            "WorkingDirectory": str(ROOT),
            "StartCalendarInterval": calendar(event, clock, report),
            "StandardOutPath": str(folder / f"{event}.log"),
            "StandardErrorPath": str(folder / f"{event}.log"),
            "Umask": 0o077,
        }
        payload = plistlib.dumps(spec)
        with plist.open("xb") as stream:
            stream.write(payload)
        try:
            check(launch("bootstrap", self.domain, str(plist)) == 0, self.error)
        except BaseException:
            self.remove(label)
            raise


def windows_command(tool, *args):
    executable = Path(os.environ["SystemRoot"]) / "System32" / tool
    return subprocess.run(
        [str(executable), *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
    )


def task_xml(sid, event, clock, path, report):
    task = ET.Element(
        "Task",
        version="1.3",
        xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task",
    )
    trigger = ET.SubElement(ET.SubElement(task, "Triggers"), "CalendarTrigger")
    ET.SubElement(trigger, "StartBoundary").text = f"{date.today()}T{clock}:00"
    duration = min(window_minutes(clock, report), START_WINDOW_MINUTES)
    if event == "run" and duration > RETRY_MINUTES:
        repetition = ET.SubElement(trigger, "Repetition")
        ET.SubElement(repetition, "Interval").text = f"PT{RETRY_MINUTES}M"
        ET.SubElement(repetition, "Duration").text = f"PT{duration}M"
        ET.SubElement(repetition, "StopAtDurationEnd").text = "false"
    ET.SubElement(ET.SubElement(trigger, "ScheduleByDay"), "DaysInterval").text = "1"
    principal = ET.SubElement(
        ET.SubElement(task, "Principals"), "Principal", id="Author"
    )
    ET.SubElement(principal, "UserId").text = sid
    ET.SubElement(principal, "LogonType").text = "InteractiveToken"
    ET.SubElement(principal, "RunLevel").text = "LeastPrivilege"
    settings = ET.SubElement(task, "Settings")
    for key, value in {
        "MultipleInstancesPolicy": "IgnoreNew",
        "DisallowStartIfOnBatteries": "false",
        "StopIfGoingOnBatteries": "false",
        "StartWhenAvailable": "true",
        "ExecutionTimeLimit": "PT30M",
    }.items():
        ET.SubElement(settings, key).text = value
    action = ET.SubElement(ET.SubElement(task, "Actions", Context="Author"), "Exec")
    exe, *args = command(path, event)
    ET.SubElement(action, "Command").text = exe
    ET.SubElement(action, "Arguments").text = subprocess.list2cmdline(args)
    ET.SubElement(action, "WorkingDirectory").text = str(ROOT)
    return ET.tostring(task, encoding="utf-16", xml_declaration=True)


class WindowsTimers:
    def __init__(self, error):
        self.error = error

    def loaded(self, label):
        return windows_command("schtasks.exe", "/Query", "/TN", label).returncode == 0

    def remove(self, label):
        if self.loaded(label):
            result = windows_command("schtasks.exe", "/Delete", "/TN", label, "/F")
            check(result.returncode == 0, self.error)

    def install(self, label, event, clock, path, folder, report):
        user = windows_command("whoami.exe", "/user", "/fo", "csv", "/nh")
        sid = re.search(rb"S-1-(?:[0-9]+-)+[0-9]+", user.stdout)
        check(user.returncode == 0 and sid, self.error)
        with TemporaryDirectory() as tmp:
            xml = Path(tmp) / "timer.xml"
            xml.write_bytes(
                task_xml(sid.group().decode("ascii"), event, clock, path, report)
            )
            result = windows_command(
                "schtasks.exe", "/Create", "/TN", label, "/XML", str(xml)
            )
            check(result.returncode == 0, self.error)
