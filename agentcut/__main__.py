import argparse
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

from . import styles
from .analysis import analyze, reference, sample, search
from .discovery import TARGETS, manage, offer
from .edit import build, deliver
from .i18n import LANGUAGES
from .project import DEFAULT_ROOT, Project, check


def main():
    parser = argparse.ArgumentParser(
        prog="agentcut", description="AgentCut · Local video editing for agents"
    )
    parser.add_argument(
        "--root", type=Path, default=Path(os.environ.get("AGENTCUT_HOME", DEFAULT_ROOT))
    )
    parser.add_argument(
        "--lang",
        choices=LANGUAGES,
        help="Language for this command. With init, save it as the project default.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    commands.add_parser("demo")
    skill = commands.add_parser(
        "global-skill", help="Manage optional AgentCut discovery"
    )
    skill.add_argument("action", choices=["status", "install", "decline", "remove"])
    skill.add_argument("--target", choices=TARGETS, default="shared")
    skill.add_argument(
        "--yes", action="store_true", help="Use explicit approval already given"
    )
    night = commands.add_parser("night", help="Plan a daily task and its report")
    actions = night.add_subparsers(dest="action", required=True)
    doctor = actions.add_parser(
        "doctor", help="Check timers, power settings and available quotas"
    )
    doctor.add_argument("--provider", choices=["codex", "agy"])
    doctor.add_argument("--workdir", type=Path)
    doctor.add_argument("--report-dir", type=Path)
    setup = actions.add_parser("setup")
    setup.add_argument("--at", metavar="HH:MM")
    setup.add_argument("--task")
    setup.add_argument("--report-at", metavar="HH:MM")
    setup.add_argument(
        "--report-dir", metavar="DIRECTORY", help="Markdown report folder"
    )
    setup.add_argument(
        "--also-notify", metavar="PREFERENCE", help="Optional delivery preference only"
    )
    setup.add_argument("--save", action="store_true", help="Save a disabled draft")
    report = actions.add_parser(
        "report", help="Write a Markdown report from a known result"
    )
    report.add_argument("draft", type=Path)
    report.add_argument(
        "--date", type=date.fromisoformat, required=True, help="Task start date"
    )
    report.add_argument(
        "--status", required=True, choices=["completed", "failed", "skipped", "running"]
    )
    report.add_argument("--summary", required=True)
    enable = actions.add_parser(
        "enable", help="Install daily Windows or macOS timers for a saved draft"
    )
    enable.add_argument("draft", type=Path)
    enable.add_argument("--provider", choices=["codex", "agy"], required=True)
    enable.add_argument(
        "--workdir", type=Path, required=True, help="Approved AI working directory"
    )
    enable.add_argument(
        "--preview", action="store_true", help="Check settings without installing"
    )
    for name in ("status", "disable"):
        actions.add_parser(name).add_argument("draft", type=Path)
    trigger = actions.add_parser("trigger", help="Run a registered timer when due")
    trigger.add_argument("draft", type=Path)
    trigger.add_argument("event", choices=["run", "report"])
    for cmd in [
        "init",
        "styles",
        "use-style",
        "save-style",
        "save-reference-style",
        "add",
        "scan",
        "analyze",
        "reference",
        "sample",
        "search",
        "render",
        "draft",
        "install",
    ]:
        p = commands.add_parser(cmd)
        p.add_argument("name")
        if cmd == "use-style":
            p.add_argument("title", help="Exact Chinese style name, or none")
        if cmd == "save-reference-style":
            p.add_argument("manifests", type=Path, nargs="+")
        if cmd in ("save-style", "save-reference-style"):
            p.add_argument("--title", required=cmd == "save-reference-style")
            p.add_argument("--summary", required=True)
            p.add_argument("--rule", action="append", required=True)
        if cmd == "add":
            p.add_argument("paths", type=Path, nargs="+")
        if cmd in ("analyze", "search"):
            p.add_argument("--om", type=Path, required=cmd == "search")
        if cmd == "search":
            p.add_argument("query")
        if cmd == "sample":
            p.add_argument("path", type=Path)
            p.add_argument("--start", type=float, default=0)
            p.add_argument("--end", type=float)
            p.add_argument("--count", type=int, default=12)
        if cmd == "reference":
            p.add_argument("path", type=Path)
            p.add_argument("--threshold", type=float, default=0.3)
        if cmd in ("draft", "install", "save-style"):
            p.add_argument("version")
            p.add_argument("code")
        if cmd == "install":
            p.add_argument(
                "--library",
                type=Path,
                default=Path.home()
                / "Movies/JianyingPro/User Data/Projects/com.lveditor.draft",
            )
    a = parser.parse_args()
    cmd = a.command
    if cmd == "global-skill":
        return manage(a.root, a.lang, a.target, a.action, a.yes)
    if cmd in {"doctor", "demo", "init"} or (
        cmd == "night" and a.action == "setup" and not a.save
    ):
        offer(a)
    if cmd == "night":
        from .night import setup_night, write_report

        if a.action == "doctor":
            from .i18n import catalog, language
            from .night_checks import diagnostics

            return diagnostics(
                catalog(language(a.lang))["night"],
                [a.provider] if a.provider else ["codex", "agy"],
                a.workdir.expanduser().resolve() if a.workdir else None,
                str(a.root.expanduser().resolve() / a.report_dir.expanduser())
                if a.report_dir
                else None,
            )
        if a.action == "report":
            return write_report(a)
        if a.action == "setup":
            return setup_night(a)
        from .night_schedule import schedule

        return schedule(a)
    if cmd == "demo":
        from .demo import demo

        return demo(a.root, a.lang)
    if cmd == "doctor":
        print("Python", sys.version.split()[0], "workspace", a.root)
        for tool in ["ffmpeg", "ffprobe"]:
            print(tool, shutil.which(tool))
            check(shutil.which(tool), "Install FFmpeg first")
        return
    project = Project(a.root, a.name, cmd == "init", a.lang)
    if cmd == "init":
        for p in (project.path, project.src, project.brief, project.refs):
            print(p, p.as_uri())
        styles.show(project)
    elif cmd == "styles":
        styles.show(project)
    elif cmd == "use-style":
        styles.choose(project, a.title)
    elif cmd == "save-reference-style":
        styles.save_reference(project, a.manifests, a.title, a.summary, a.rule)
    elif cmd == "save-style":
        styles.save(project, a.version, a.code, a.title, a.summary, a.rule)
    elif cmd == "add":
        project.add(a.paths)
    elif cmd == "scan":
        project.scan()
    elif cmd == "analyze":
        analyze(project, a.om)
    elif cmd == "search":
        search(project, a.om, a.query)
    elif cmd == "reference":
        manifest = reference(project, a.path, a.threshold)
        print(manifest, manifest.with_name("index.html"))
        print(project.text["offer_reference"])
    elif cmd == "sample":
        sample(project, a.path, a.start, a.end, a.count)
    elif cmd == "render":
        build(project)
    else:
        deliver(
            project, a.version, a.code, cmd == "install", getattr(a, "library", None)
        )


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        OSError,
        KeyError,
        ImportError,
        subprocess.CalledProcessError,
    ) as e:
        sys.exit(f"AgentCut · {e}")
