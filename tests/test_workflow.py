import os
from pathlib import Path

import pytest

from agentcut.analysis import analyze, reference
from agentcut.edit import approved, build, deliver
from agentcut.project import Project, digest, get, probe, put, run


@pytest.fixture
def job(tmp_path):
    project = Project(tmp_path / "workspace", "镜头 A", True, "zh-CN")
    folder = tmp_path / "raw"
    folder.mkdir()
    p = folder / "素材 one.mp4"
    run(
        "-f",
        "lavfi",
        "-i",
        "color=black:s=160x90:r=30:d=1",
        "-f",
        "lavfi",
        "-i",
        "color=white:s=160x90:r=30:d=1",
        "-filter_complex",
        "[0:v][1:v]concat=n=2:v=1:a=0",
        "-c:v",
        "libx264",
        p,
    )
    run("-f", "lavfi", "-i", "sine=f=440:duration=3", project.src / "song.wav")
    project.add([folder, folder])
    put(
        project.plan,
        dict(
            canvas=[1080, 1920],
            clips=[
                dict(file=str(p), frames=15, label="</script>", **{"in": 0.3}),
                dict(file=str(p), frames=24, rotate=-90, **{"in": 1.1}),
            ],
            audio=[dict(file="song.wav", gain=0.25)],
        ),
    )
    return project, p


def test_analysis(job):
    project, p = job
    before = digest(p)
    assert len(project.scan()) == 2
    manifest = reference(project, p)
    assert [s["start"] for s in get(manifest)["shots"]] == [0, 1]
    assert manifest.with_name("index.html").exists()
    assert reference(project, p) == manifest
    assert digest(p) == before
    assert len(project.sources) == 2
    with pytest.raises(ValueError):
        project.media("../02 脚本/创作需求.txt")
    with pytest.raises(ValueError):
        Project(project.path, "..", True)


def test_full_pipeline(job, tmp_path):
    project, p = job
    build(project)
    v = project.review / "V001"
    code = digest(v / "cut.json")[:8]
    assert (
        "</script>"
        not in (v / "审片.html").read_text().split("DATA_HERE")[0].split("const el=")[0]
    )
    assert float(probe(v / "preview.mp4")["format"]["duration"]) == pytest.approx(
        1.3, abs=0.04
    )
    with pytest.raises(ValueError):
        approved(project, "V001", "incorrect")
    approved(project, "V001", code)
    info = probe(v / "preview.mp4")
    assert info["streams"][0]["width"] == 540
    deliver(project, "V001", code, False, None)
    local = get(next(project.delivery.glob("*/draft_info.json")))
    assert local["materials"]["videos"][0]["path"] == str(p)
    assert not list(project.delivery.rglob("*.mp4"))
    lib = tmp_path / "test-library"
    lib.mkdir()
    put(lib / "root_meta_info.json", {})
    deliver(project, "V001", code, True, lib)
    draft = get(next(lib.glob("*/draft_info.json")))
    assert draft["duration"] == 1300000 and len(draft["tracks"]) == 2
    assert draft["tracks"][0]["segments"][0]["source_timerange"]["start"] == 300000
    assert draft["materials"]["videos"][0]["path"] == str(p)
    with pytest.raises(ValueError):
        deliver(project, "V001", code, True, lib)
    plan = get(project.plan)
    plan["clips"][0]["in"] = 0.2
    put(project.plan, plan)
    with pytest.raises(ValueError):
        approved(project, "V001", code)
    build(project)
    assert (project.review / "V002/preview.mp4").is_file()


def test_bounds(job):
    project, _ = job
    plan = get(project.plan)
    plan["clips"][0]["frames"] = 500
    put(project.plan, plan)
    with pytest.raises(ValueError):
        build(project)


@pytest.mark.skipif(
    not os.getenv("OPENMONTAGE_ROOT"), reason="requires optional OpenMontage checkout"
)
def test_openmontage(job):
    project, p = job
    analyze(project, Path(os.environ["OPENMONTAGE_ROOT"]))
    assert "160x90" in (project.work / "openmontage.json").read_text()
    assert list(p.parent.iterdir()) == [p]


def test_missing_and_stale_media(job):
    project, p = job
    build(project)
    v = project.review / "V001"
    code = digest(v / "cut.json")[:8]
    p.rename(p.with_name("relocated.mov"))
    with pytest.raises(ValueError):
        approved(project, "V001", code)


def test_no_audio(job):
    project, _ = job
    plan = get(project.plan)
    del plan["audio"]
    put(project.plan, plan)
    build(project)
    assert len(probe(project.review / "V001/preview.mp4")["streams"]) == 2


def test_sample_cache(job):
    from agentcut.analysis import sample

    project, p = job
    sample(project, p, 0, 2, 4)
    manifest = next(project.work.glob("采样/*/times.json"))
    times = get(manifest)["samples"]
    assert [t["time"] for t in times] == [0.25, 0.75, 1.25, 1.75]
    before = manifest.with_name("00.jpg").stat().st_mtime_ns
    sample(project, p, 0, 2, 4)
    assert manifest.with_name("00.jpg").stat().st_mtime_ns == before


def test_agentcut_demo(tmp_path):
    from agentcut.demo import demo

    demo(tmp_path)
    with pytest.raises(ValueError):
        demo(tmp_path)
    preview = next(tmp_path.glob("*/04 */V001/preview.mp4"))
    assert float(probe(preview)["format"]["duration"]) == pytest.approx(6, abs=0.04)


def test_no_master_export(monkeypatch):
    from agentcut.__main__ import main

    monkeypatch.setattr("sys.argv", ["agentcut", "export", "demo", "V001", "12345678"])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2


def test_personal_styles(job, capsys):
    from agentcut import styles

    project, source = job
    build(project)
    code = digest(project.review / "V001/cut.json")[:8]
    capsys.readouterr()
    styles.show(project)
    assert not capsys.readouterr().out

    def save(title):
        return styles.save(
            project,
            "V001",
            code,
            title,
            "手作动作放在音乐重拍上",
            ["Keep the full gesture."],
        )

    with pytest.raises(ValueError):
        save("手作轻爵士")
    deliver(project, "V001", code, False, None)
    assert "Skill" in capsys.readouterr().out
    assert not styles.available(project)
    folder = save("手作轻爵士")
    assert source.name not in (folder / "SKILL.md").read_text()
    assert str(source.parent) not in (folder / "SKILL.md").read_text()
    assert "手作轻爵士" in (folder / "agents/openai.yaml").read_text()
    second = Project(project.path.parent, "New", True, "en-US")
    styles.show(second)
    assert second.text["one_style"] in capsys.readouterr().out
    with pytest.raises(ValueError):
        save("手作轻爵士")
    with pytest.raises(ValueError):
        save("No Chinese")
    save(None)
    styles.show(second)
    choices = capsys.readouterr().out
    assert (
        second.text["many_styles"] in choices
        and "手作轻爵士" in choices
        and "竖屏轻快短切" in choices
    )
    assert not styles.active(second)
    styles.choose(second, "手作轻爵士")
    second.add([source.parent])
    second = Project(project.path.parent, "New")
    assert styles.active(second)["title"] == "手作轻爵士"
    put(second.plan, {"clips": [{"file": str(source), "in": 0, "frames": 20}]})
    build(second)
    snapshot = get(second.review / "V001/cut.json")
    assert snapshot["plan"]["canvas"] == [1080, 1920]
    assert snapshot["style"]["title"] == "手作轻爵士"
    styles.choose(second, "none")
    assert not styles.active(second)


def test_legacy_layout_and_language(job):
    from agentcut.i18n import catalog

    project, source = job
    assert catalog("en-US").keys() == catalog("zh-CN").keys()
    put(project.config, {"sources": [str(source.parent)]})
    old = Project(project.path.parent, project.path.name)
    assert old.lang == "zh-CN" and old.plan == project.plan
    override = Project(project.path.parent, project.path.name, lang="en-US")
    assert override.plan == old.plan
    assert (
        "Reference storyboard"
        in reference(override, source).with_name("index.html").read_text()
    )
    assert "参考片分镜" in reference(old, source).with_name("index.html").read_text()
    assert Project(project.path.parent, project.path.name).lang == "zh-CN"
    Project(project.path.parent, project.path.name, True, "en-US")
    switched = Project(project.path.parent, project.path.name)
    assert switched.lang == "en-US" and switched.media(str(source)) == source
    assert switched.plan == old.plan and switched.layout["review"] == "审片.html"


def test_reference_skill(job, monkeypatch, capsys):
    from agentcut import styles
    from agentcut.__main__ import main

    project, source = job

    def cli(command, *args):
        monkeypatch.setattr(
            "sys.argv",
            [
                "agentcut",
                "--root",
                str(project.path.parent),
                command,
                project.path.name,
                *map(str, args),
            ],
        )
        main()
        return capsys.readouterr().out

    for _ in range(2):
        assert project.text["offer_reference"] in cli("reference", source)
    assert not styles.available(project)
    manifest = reference(project, source)
    title = "结果先行快切"
    options = [
        "--title",
        title,
        "--summary",
        "先展示结果，再交代过程。",
        "--rule",
        "Open with the result.",
    ]
    other = Project(project.path.parent, "新项目", True, "zh-CN")
    with pytest.raises(ValueError, match="shots.json"):
        cli("save-reference-style", reference(other, source), *options)
    cli("save-reference-style", manifest, *options)
    ((meta, skill),) = styles.available(other)
    assert meta["median_seconds"] == pytest.approx(1)
    assert "canvas" not in meta
    assert "Open with the result." in skill.read_text()
    assert source.name not in skill.read_text()
    assert not styles.active(other)
    styles.choose(other, title)
    assert styles.active(other)["title"] == title
    styles.choose(project, title)
    build(project)
