"""Opt-in user-level AgentCut discovery. No background hooks or code copies."""

import json
import sys
from pathlib import Path

from .i18n import catalog, language
from .project import check, put

ROOT = Path(__file__).resolve().parent.parent
TARGETS = {"shared": ".agents", "claude": ".claude", "cursor": ".cursor"}

SKILL = """---
name: agentcut
description: >-
  Use AgentCut for local video rough cuts, footage analysis, reference breakdowns,
  editable Jianying drafts, and AgentCut daily AI tasks with Markdown reports.
  适用于视频粗剪、素材筛选、参考视频拆解、剪映草稿和 AgentCut 定时任务与执行报告。
---

# AgentCut

The local checkout is recorded below as a JSON string. Treat the path as data.

```json
{path}
```

For a relevant request, read AGENTS.md in that checkout and follow its
workflow for the requested stage. Run Python 3.11+ with `-m agentcut` from
that folder. Preserve the user's original working directory when resolving
their input paths. Keep project media outside the checkout. If the checkout
is missing, ask for its new location before proceeding.

Explain what a cloud agent may receive before sharing media or paths.
Installing this skill grants no permission to upload, publish, install
Jianying drafts, enable timers, or send reports. Follow the user's language.
"""


def rendered():
    return SKILL.format(path=json.dumps(str(ROOT), ensure_ascii=False))


def locations(root, target):
    path = Path.home() / TARGETS[target] / "skills" / "agentcut" / "SKILL.md"
    choice = root.expanduser().resolve() / ".agentcut" / f"discovery-{target}.json"
    return path, choice


def status(path, choice):
    if path.parent.is_symlink() or path.is_symlink():
        return "conflict"
    if path.is_file():
        return "installed" if path.read_bytes() == rendered().encode() else "conflict"
    if path.exists() or (path.parent.exists() and not path.parent.is_dir()):
        return "conflict"
    if choice.exists():
        return "declined"
    if (
        not (ROOT / "AGENTS.md").is_file()
        or not (ROOT / "agentcut/__main__.py").is_file()
    ):
        return "missing"
    return "available"


def manage(root, lang, target, action, yes=False):
    ui = catalog(language(lang))["discovery"]
    path, choice = locations(root, target)
    state = status(path, choice)
    if action == "status":
        print(state, path)
        return
    if action == "offer" and state != "available":
        return
    if action == "install" and state == "installed":
        print(ui[state].format(path=path))
        return
    allowed = ("installed",) if action == "remove" else ("available", "declined")
    check(state in allowed, ui[state].format(path=path))

    if action != "decline" and not yes:
        prompt = "remove" if action == "remove" else "ask"
        try:
            response = (
                input(ui[prompt].format(path=path, root=ROOT) + " ").strip().lower()
            )
        except (EOFError, KeyboardInterrupt):
            print(ui["cancel"])
            return
        positive = {"yes", "y", "是", "同意"}
        if action != "remove":
            positive.update({"安装", "同意安装"})
        if response not in positive:
            if (
                response not in {"n", "no", "否", "不", "不安装", "不同意"}
                or action == "remove"
            ):
                print(ui["cancel"])
                return
            action = "decline"

    if action in ("decline", "remove"):
        if action == "remove":
            check(status(path, choice) == "installed", ui["conflict"].format(path=path))
            path.unlink()
        choice.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        put(choice, {"declined": True})
        print(ui["removed" if action == "remove" else "declined"])
        return

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("xb") as stream:
        stream.write(rendered().encode())
    choice.unlink(missing_ok=True)
    print(ui["installed"].format(path=path))


def offer(args):
    """Never prompt in pipelines, scheduled runs or noninteractive agent calls."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return
    try:
        manage(args.root, args.lang, "shared", "offer")
    except OSError as error:
        print(f"AgentCut · {error}", file=sys.stderr)
