"""Only the project directory is writable. External sources remain in place."""

import hashlib
import json
import os
import subprocess as sp
import tempfile
from pathlib import Path

from .i18n import catalog, language

VIDEO = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}
AUDIO = {".flac", ".mp3", ".aac", ".m4a", ".wav", ".ogg"}
BRIEFS = {".md", ".docx", ".txt", ".srt", ".pdf"}
DEFAULT_ROOT = Path.home() / "AgentCut-Workspace"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def put(path, value):
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf-8", delete=False
    ) as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
    os.replace(f.name, path)


def get(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(*args):
    sp.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], check=True)


def probe(path):
    return json.loads(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,width,height,duration:stream_side_data=rotation",
                "-of",
                "json",
                path,
            ]
        )
    )


class Project:
    def __init__(self, root, name, create=False, lang=None):
        self.text = catalog(language(lang))
        check(
            name not in ("", ".", "..")
            and Path(name).name == name
            and not any(c in name for c in "/\\:\n\r"),
            self.text["bad_name"],
        )
        self.path = root.expanduser().resolve() / name
        check(not self.path.is_symlink(), self.text["link"])
        self.config = self.path / "project.json"
        existing = self.config.is_file()
        check(create or existing, self.text["init"])
        config = (
            get(self.config)
            if existing
            else {"sources": [], "layout": language(lang), "language": language(lang)}
        )
        # Projects created before 0.2 always used Chinese filenames.
        layout = config.get("layout", "zh-CN")
        self.layout = catalog(layout)
        self.lang = lang or config.get("language", layout)
        self.text = catalog(self.lang)
        self.src, self.brief, self.work, self.review, self.delivery, self.refs = [
            self.path / x for x in self.layout["folders"]
        ]
        for folder in [
            self.src,
            self.brief,
            self.work,
            self.review,
            self.delivery,
            self.refs,
        ]:
            check(not folder.is_symlink(), self.text["folder_link"])
            if create:
                folder.mkdir(exist_ok=True, parents=True)
            check(folder.is_dir(), self.text["init"])
        self.plan = self.work / self.layout["plan"]
        if create:
            if not existing or lang:
                put(self.config, {**config, "layout": layout, "language": self.lang})
            template = self.brief / self.layout["template"]
            if not template.exists():
                template.write_text(self.text["brief"], encoding="utf-8")
        self.sources = [self.src] + [Path(x) for x in config["sources"]]

    def add(self, paths):
        for path in paths:
            p = path.expanduser().resolve()
            check(
                p.is_dir()
                and not self.path.is_relative_to(p)
                and not p.is_relative_to(self.path),
                self.text["external"],
            )
            if p not in self.sources:
                self.sources.append(p)
        put(
            self.config,
            {**get(self.config), "sources": [str(p) for p in self.sources[1:]]},
        )
        for p in self.sources:
            print(p)

    def media(self, key):
        path = Path(key)
        path = (path if path.is_absolute() else self.src / path).resolve()
        check(
            path.is_file() and any(path.is_relative_to(p) for p in self.sources),
            self.text["missing"] + key,
        )
        return path

    def scan(self):
        rows = {}
        scripts = []
        errors = {}
        for folder in [*self.sources, self.brief]:
            check(folder.is_dir(), self.text["offline"] + str(folder))
            for p in sorted(folder.rglob("*")):
                if (
                    not p.is_file()
                    or p.is_symlink()
                    or not p.resolve().is_relative_to(folder)
                ):
                    continue
                ext = p.suffix.lower()
                if ext in BRIEFS:
                    scripts.append(str(p))
                if folder == self.brief or ext not in VIDEO | AUDIO:
                    continue
                k = str(p.relative_to(self.src) if folder == self.src else p)
                try:
                    rows[k] = probe(p)
                except sp.CalledProcessError:
                    errors[k] = self.text["probe_error"]
        put(
            self.work / self.layout["inventory"],
            {"media": rows, "scripts": scripts, "errors": errors},
        )
        print(
            self.work / self.layout["inventory"],
            self.text["scan_summary"].format(count=len(rows), errors=len(errors)),
        )
        return rows
