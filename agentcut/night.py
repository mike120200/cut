"""Collect a daily schedule. Drafts never execute tasks or send notifications."""

import hashlib
import json
import os
import re
from datetime import timedelta
from pathlib import Path
from textwrap import indent

from .i18n import catalog, language
from .project import get, put


def report_directory(value, root):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    if not value.strip():
        return None
    try:
        path = (root / Path(value).expanduser()).resolve()
        parent = path
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        if parent.is_dir() and os.access(parent, os.W_OK | os.X_OK):
            return path
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def draft_key(draft):
    return hashlib.sha256(json.dumps(draft, sort_keys=True).encode()).hexdigest()[:20]


def report_path(draft, day):
    return (
        Path(draft["report"]["directory"])
        / f"{day}-agentcut-{draft_key(draft)[:10]}.md"
    )


def ask(value, prompt, valid, error, *, convert=str.strip):
    if value is not None:
        value = convert(value)
        if not valid(value):
            raise ValueError(error)
        return value
    while True:
        value = convert(input(prompt + " "))
        if valid(value):
            return value
        print(error)


def setup_night(args):
    lang = language(args.lang)
    ui = catalog(lang)["night"]
    print(ui["intro"])
    clock = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]").fullmatch
    try:
        start = ask(args.at, ui["start"], clock, ui["invalid_time"])
        task = ask(args.task, ui["task"], bool, ui["empty"])
        report = ask(
            args.report_at,
            ui["report"],
            lambda t: clock(t) and t != start,
            ui["invalid_report"],
        )
        root = args.root.expanduser().resolve()
        directory = ask(
            args.report_dir,
            ui["directory"],
            bool,
            ui["invalid_directory"],
            convert=lambda d: report_directory(d, root),
        )
        preference = args.also_notify
        if preference is None and not args.save:
            preference = input(ui["optional"] + " ")
        preference = (preference or "").strip()
        if preference.lower() in {"n", "no", "否", "不用", "不需要", "无"}:
            preference = ""
        if preference.lower() in {"y", "yes", "是", "需要", "要"}:
            preference = ask(None, ui["preference"], bool, ui["preference"])
        if args.also_notify is None and preference.lower() in {
            "邮件",
            "邮箱",
            "电子邮件",
            "飞书",
            "企业微信",
            "微信",
            "钉钉",
            "email",
            "slack",
            "telegram",
            "discord",
            "lark",
            "wechat",
        }:
            target = ask(None, ui["target"], bool, ui["target"])
            preference = f"{preference} · {target}"
        draft = {
            "enabled": False,
            "language": lang,
            "timezone": "local",
            "frequency": "daily",
            "start": start,
            "task": task,
            "report": {
                "time": report,
                "day_offset": int(report < start),
                "format": "markdown",
                "directory": str(directory),
            },
        }

        if preference:
            draft["report"]["also_notify"] = preference
        day = ui["next_day"] if report < start else ui["same_day"]
        print(
            ui["summary"].format(
                start=start,
                task=task,
                day=day,
                report=report,
                path=report_path(draft, "YYYY-MM-DD"),
            )
        )
        if preference:
            print(ui["preference_preview"].format(preference=preference))
        if not args.save and input(ui["confirm"] + " ").strip().lower() not in {
            "y",
            "yes",
            "是",
            "保存",
        }:
            print(ui["cancel"])
            return
    except (EOFError, KeyboardInterrupt):
        print(ui["cancel"])
        return

    folder = root / ".agentcut" / "night" / "drafts"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"{draft_key(draft)}.json"
    if not path.exists():
        put(path, draft)
    print(ui["saved"].format(path=path))
    if not args.save:
        print(ui["next_step"])


def write_report(args):
    draft = get(args.draft.expanduser())
    ui = catalog(args.lang or draft["language"])["night"]
    print(save_report(draft, args.date, args.status, args.summary, ui))


def save_report(draft, day, status, summary, ui):
    report = draft["report"]
    directory = report.get("directory")
    if not directory or not Path(directory).is_absolute():
        raise ValueError(ui["missing_directory"])
    if not summary.strip():
        raise ValueError(ui["empty_summary"])
    path = report_path(draft, day)
    if report_directory(directory, Path.home()) != path.parent:
        raise ValueError(ui["invalid_directory"])
    content = ui["markdown"].format(
        start=f"{day} {draft['start']}",
        scheduled=f"{day + timedelta(days=report['day_offset'])} {report['time']}",
        status=ui["status"][status],
        task=indent(draft["task"], "    "),
        summary=indent(summary.strip(), "    "),
    )
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        with path.open("x", encoding="utf-8") as file:
            file.write(content)
    except FileExistsError:
        raise ValueError(ui["exists"].format(path=path)) from None
    return path
