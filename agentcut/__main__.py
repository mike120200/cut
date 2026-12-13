import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import styles
from .analysis import analyze, reference, sample, search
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
