import json
import sys
from pathlib import Path

import pytest

from agentcut import discovery
from agentcut.__main__ import main


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "用户 home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    assert Path.home() == home
    return home


def run(home, monkeypatch, *args):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "agentcut",
            "--root",
            str(home / "work"),
            "--lang",
            "zh-CN",
            "global-skill",
            *args,
        ],
    )
    main()


@pytest.mark.parametrize(
    ("target", "name"),
    [("shared", ".agents"), ("claude", ".claude"), ("cursor", ".cursor")],
)
def test_skill_lifecycle(home, monkeypatch, capsys, target, name):
    skill = home / name / "skills/agentcut/SKILL.md"
    target_flag = ["--target", target]
    run(home, monkeypatch, "status", *target_flag)
    assert f"available {skill}" in capsys.readouterr().out
    assert not list(home.iterdir())
    monkeypatch.setattr("builtins.input", lambda _: "y")
    run(home, monkeypatch, "install", *target_flag)
    content = skill.read_text(encoding="utf-8")
    location = json.loads(content.split("```json\n")[1].split("\n```")[0])
    assert Path(location) == discovery.ROOT
    assert (Path(location) / "AGENTS.md").is_file()
    assert list(skill.parent.iterdir()) == [skill]
    before = skill.stat().st_mtime_ns
    monkeypatch.setattr(
        "builtins.input", lambda _: pytest.fail("unexpected confirmation")
    )
    run(home, monkeypatch, "install", *target_flag)
    assert skill.stat().st_mtime_ns == before
    other = skill.parent / "notes.txt"
    other.write_text("keep")
    run(home, monkeypatch, "remove", "--yes", *target_flag)
    assert not skill.exists() and other.read_text() == "keep"
    run(home, monkeypatch, "status", *target_flag)
    assert "declined" in capsys.readouterr().out


def test_first_use(home, monkeypatch):
    def first_use():
        monkeypatch.setattr(
            sys,
            "argv",
            ["agentcut", "--root", str(home / "work"), "--lang", "zh-CN", "doctor"],
        )
        main()

    monkeypatch.setattr("agentcut.__main__.shutil.which", lambda _: "present")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    choices = iter(["", "n"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    first_use()
    assert not list(home.iterdir())
    first_use()
    first_use()
    assert not (home / ".agents").exists()
    run(home, monkeypatch, "install", "--yes")
    first_use()
    assert (home / ".agents/skills/agentcut/SKILL.md").is_file()


def test_edited_skill_is_preserved(home, monkeypatch):
    run(home, monkeypatch, "install", "--yes")
    path = home / ".agents/skills/agentcut/SKILL.md"
    path.write_text("personal version")
    for action in ("install", "remove"):
        with pytest.raises(ValueError, match="保留原文件"):
            run(home, monkeypatch, action, "--yes")
    assert path.read_text() == "personal version"


def test_no_implicit_consent(home, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "")
    run(home, monkeypatch, "install")
    assert not list(home.iterdir())
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("unexpected prompt"))
    monkeypatch.setattr("agentcut.__main__.shutil.which", lambda _: "present")
    monkeypatch.setattr(sys, "argv", ["agentcut", "doctor"])
    main()
    assert not list(home.iterdir())
