import json
import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from . import styles
from .i18n import LANGUAGES, catalog
from .project import check, digest, get, probe, put, run


def records(project, plan):
    result = {}
    for c in plan["clips"] + plan.get("audio", []):
        k = c["file"]
        if k not in result:
            p = project.media(k)
            info = probe(p)
            result[k] = [str(p), p.stat().st_size, p.stat().st_mtime_ns, info]
    return result


def build(project):
    """Render only the lightweight review proxy. Drafts reference original media."""
    snapshot = digest(project.plan)
    plan = get(project.plan)
    style = styles.active(project)
    if style and "canvas" in style:
        plan.setdefault("canvas", style["canvas"])
    clips = plan["clips"]
    check(clips, project.text["empty"])
    files = records(project, plan)
    w, h = plan.get("canvas", [2160, 3840])
    check(
        (w, h)
        in [(2160, 3840), (3840, 2160), (1080, 1920), (1920, 1080), (1080, 1080)],
        project.text["canvas"],
    )
    W, H = (540, 960) if h > w else ((960, 540) if w > h else (720, 720))
    total = 0
    for c in clips:
        n = c["frames"]
        k = c["file"]
        stream = next(
            (x for x in files[k][3]["streams"] if x["codec_type"] == "video"), None
        )
        check(
            stream is not None and 0 <= c.get("volume", 0) <= 2, project.text["volume"]
        )
        end = float(stream.get("duration", files[k][3]["format"]["duration"]))
        check(
            isinstance(n, int)
            and n > 0
            and 0 <= c["in"]
            and c["in"] + n / 30 <= end + 0.001,
            project.text["range"] + k,
        )
        check(c.get("rotate", 0) in [0, 90, -90, 180], project.text["rotation"])
        c["start"] = total
        total += n
    dur = total / 30
    for a in plan.get("audio", []):
        check(
            0 <= a.get("gain", 1) <= 2
            and float(files[a["file"]][3]["format"]["duration"]) >= dur - 0.001,
            project.text["audio"],
        )
    version = "V%03d" % (
        max(
            [int(v.name[1:]) for v in project.review.glob("V*") if v.name[1:].isdigit()]
            + [0]
        )
        + 1
    )
    with tempfile.TemporaryDirectory(dir=project.work) as tmp:
        tmp = Path(tmp)
        names = []
        for i, c in enumerate(clips):
            p = project.media(c["file"])
            n = c["frames"]
            t = n / 30
            rot = {0: "", -90: "transpose=2,", 90: "transpose=1,", 180: "hflip,vflip,"}[
                c.get("rotate", 0)
            ]
            vf = f"{rot}fps=30,scale={W}:{H}:force_original_aspect_ratio=increase:out_range=tv,crop={W}:{H},setsar=1,format=yuv420p"
            args = ["-ss", str(c["in"]), "-i", p]
            sound = any(
                s["codec_type"] == "audio" for s in files[c["file"]][3]["streams"]
            )
            if not sound:
                args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            run(
                *args,
                "-t",
                str(t),
                "-vf",
                vf,
                "-af",
                f"volume={float(c.get('volume', 0))},aresample=48000,apad",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-color_range",
                "tv",
                "-colorspace",
                "bt709",
                "-color_primaries",
                "bt709",
                "-color_trc",
                "bt709",
                tmp / f"{i}.mov",
            )
            names.append(f"file {i}.mov")
        (tmp / "list").write_text("\n".join(names))
        args = ["-f", "concat", "-safe", "0", "-i", tmp / "list"]
        filters = []
        audio = "[0:a]"
        for i, a in enumerate(plan.get("audio", []), 1):
            args += ["-i", project.media(a["file"])]
            filters.append(f"[{i}:a]volume={float(a.get('gain', 1))}[a{i}]")
            audio += f"[a{i}]"
        filters.append(
            audio
            + f"amix=inputs={len(filters) + 1}:normalize=0:duration=first,alimiter=limit=0.96:level=0:latency=1[out]"
        )
        run(
            *args,
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v",
            "-map",
            "[out]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            str(dur),
            "-movflags",
            "+faststart",
            tmp / "preview.mp4",
        )
        check(
            abs(float(probe(tmp / "preview.mp4")["format"]["duration"]) - dur) < 0.05,
            project.text["duration"],
        )
        check(
            snapshot == digest(project.plan) and files == records(project, plan),
            project.text["changed"],
        )
        out = project.review / version
        out.mkdir()
        shutil.move(tmp / "preview.mp4", out / "preview.mp4")
        put(
            out / "cut.json",
            dict(
                plan=plan,
                style=style,
                files=files,
                source=snapshot,
                video=digest(out / "preview.mp4"),
            ),
        )
        code = digest(out / "cut.json")[:8]
        keys = "title shots notes stamp placeholder changes approve hint copied manual revise authorize pending".split()
        messages = {tag: {key: catalog(tag)[key] for key in keys} for tag in LANGUAGES}
        payload = json.dumps(
            [
                project.path.name,
                version,
                code,
                [
                    [c["start"] / 30, c.get("label", Path(c["file"]).stem)]
                    for c in clips
                ],
                messages,
            ],
            ensure_ascii=False,
        ).replace("<", r"\u003c")
        (out / project.layout["review"]).write_text(
            Path(__file__)
            .with_name("review.html")
            .read_text(encoding="utf-8")
            .replace("PAGE_LANGUAGE", project.lang)
            .replace("DATA_HERE", payload),
            encoding="utf-8",
        )
        print(out / project.layout["review"], code)


def approved(project, version, code):
    check(re.fullmatch("V[0-9]+", version), project.text["version"])
    v = project.review / version
    check(not v.is_symlink() and v.is_dir(), project.text["not_found"])
    file = v / "cut.json"
    check(digest(file)[:8] == code, project.text["code"])
    data = get(file)
    plan = data["plan"]
    check(
        data["source"] == digest(project.plan)
        and data["files"] == records(project, plan)
        and data["video"] == digest(v / "preview.mp4"),
        project.text["stale"],
    )
    return plan, data


def deliver(project, version, code, install, lib):
    plan, data = approved(project, version, code)
    import pyJianYingDraft as j

    w, h = plan.get("canvas", [2160, 3840])
    script = j.ScriptFile(w, h, 30, True)
    script.append_track(j.TrackSpec(j.TrackType.video, project.text["track"]))

    def us(frames):
        return round(frames * 1000000 / 30)

    materials = {}
    for c in plan["clips"]:
        k = c["file"]
        p = project.media(k)
        if k not in materials:
            a = j.VideoMaterial(str(p))
            a.duration = round(float(data["files"][k][3]["format"]["duration"]) * 1e6)
            materials[k] = a
        a = materials[k]
        start = us(c["start"])
        length = us(c["start"] + c["frames"]) - start
        stream = next(
            x for x in data["files"][k][3]["streams"] if x["codec_type"] == "video"
        )
        rot = c.get("rotate", 0)
        meta = next(
            (
                x["rotation"]
                for x in stream.get("side_data_list", [])
                if "rotation" in x
            ),
            0,
        )
        x, y = stream["width"], stream["height"]
        if meta % 180:
            x, y = y, x
        ratio = x / y / (w / h)
        scale = (
            max(ratio, 1 / ratio)
            if rot % 180 == 0
            else max(w / y, h / x) / min(w / x, h / y)
        )
        settings = j.ClipSettings(rotation=rot, scale_x=scale, scale_y=scale)
        script.add_segment(
            j.VideoSegment(
                a,
                j.Timerange(start, length),
                source_timerange=j.Timerange(round(c["in"] * 1e6), length),
                clip_settings=settings,
                volume=c.get("volume", 0),
            ),
            project.text["track"],
        )
    for i, a in enumerate(plan.get("audio", [])):
        label = str(i + 1) + " " + Path(a["file"]).stem
        script.append_track(j.TrackSpec(j.TrackType.audio, label))
        script.add_segment(
            j.AudioSegment(
                str(project.media(a["file"])),
                j.Timerange(0, script.duration),
                volume=a.get("gain", 1),
            ),
            label,
        )
    name = project.path.name + "_" + version + "_" + code
    target = (lib if install else project.delivery) / name
    check(not target.exists(), project.text["exists"])
    if install:
        check((lib / "root_meta_info.json").is_file(), project.text["library"])
    m = get(Path(j.__file__).parent / "assets/draft_meta_info.json")
    d = json.loads(script.dumps())
    now = time.time_ns() // 1000
    uid = str(uuid.uuid4()).upper()
    d.update(id=uid, name=name, create_time=now, update_time=now)
    for k in ["platform", "last_modified_platform"]:
        d[k] = dict(
            app_id=3704,
            app_source="lv",
            app_version="5.9.0",
            os="windows" if os.name == "nt" else "mac",
        )
    m.update(
        draft_id=uid,
        draft_name=name,
        draft_fold_path=str(target),
        draft_root_path=str(target.parent),
        draft_cover=str(target / "draft_cover.jpg"),
        draft_json_file=str(target / "draft_info.json"),
        tm_duration=d["duration"],
        tm_draft_create=now,
        tm_draft_modified=now,
    )
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        p = Path(tmp) / name
        p.mkdir()
        for fn in ["draft_info.json", "draft_content.json"]:
            put(p / fn, d)
        put(p / "draft_meta_info.json", m)
        run(
            "-i",
            project.review / version / "preview.mp4",
            "-frames:v",
            "1",
            "-q:v",
            "2",
            p / "draft_cover.jpg",
        )
        check(
            all(
                Path(x["path"]).is_file()
                for kind in ["videos", "audios"]
                for x in d["materials"][kind]
            ),
            project.text["lost"],
        )
        os.rename(p, target)
    put(
        project.delivery / (name + project.layout["placed" if install else "packaged"]),
        dict(
            version=version,
            code=code,
            path=str(target),
            status=project.text["status"],
        ),
    )
    print(target)
    print(project.text["offer_save"].format(title=styles.suggest(plan)))
