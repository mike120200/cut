import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .analysis import analyze, reference, sample, search
from .edit import approved, build, deliver
from .project import DEFAULT_ROOT, Project, check


def main():
    parser = argparse.ArgumentParser(
        prog="agentcut", description="AgentCut · 本地视频工作流"
    )
    parser.add_argument(
        "--root", type=Path, default=Path(os.environ.get("AGENTCUT_HOME", DEFAULT_ROOT))
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    commands.add_parser("demo")
    for cmd in [
        "init",
        "add",
        "scan",
        "analyze",
        "reference",
        "sample",
        "search",
        "render",
        "export",
        "draft",
        "install",
    ]:
        p = commands.add_parser(cmd)
        p.add_argument("name")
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
        if cmd in ("export", "draft", "install"):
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

        return demo(a.root)
    if cmd == "doctor":
        print("Python", sys.version.split()[0], "workspace", a.root)
        for tool in ["ffmpeg", "ffprobe"]:
            print(tool, shutil.which(tool))
            check(shutil.which(tool), "请先安装 FFmpeg")
        return
    project = Project(a.root, a.name, cmd == "init")
    if cmd == "init":
        for p in (project.path, project.src, project.brief, project.refs):
            print(p, p.as_uri())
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
    elif cmd == "sample":
        sample(project, a.path, a.start, a.end, a.count)
    elif cmd == "render":
        build(project)
    elif cmd == "export":
        approved(project, a.version, a.code)
        build(project, project.delivery / f"{a.version}_{a.code}.mp4")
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
