import json
import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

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


def build(project, master=None):
    snapshot = digest(project.plan)
    plan = get(project.plan)
    clips = plan["clips"]
    check(clips, "缺少镜头")
    files = records(project, plan)
    w, h = plan.get("canvas", [2160, 3840])
    check(
        (w, h)
        in [(2160, 3840), (3840, 2160), (1080, 1920), (1920, 1080), (1080, 1080)],
        "画幅不支持",
    )
    W, H = (540, 960) if h > w else ((960, 540) if w > h else (720, 720))
    if master:
        W, H = w, h
    total = 0
    for c in clips:
        n = c["frames"]
        k = c["file"]
        stream = next(
            (x for x in files[k][3]["streams"] if x["codec_type"] == "video"), None
        )
        check(
            stream is not None and 0 <= c.get("volume", 0) <= 2, "请检查镜头类型或音量"
        )
        end = float(stream.get("duration", files[k][3]["format"]["duration"]))
        check(
            isinstance(n, int)
            and n > 0
            and 0 <= c["in"]
            and c["in"] + n / 30 <= end + 0.001,
            "源片范围错误 " + k,
        )
        check(c.get("rotate", 0) in [0, 90, -90, 180], "旋转角度错误")
        c["start"] = total
        total += n
    dur = total / 30
    for a in plan.get("audio", []):
        check(
            0 <= a.get("gain", 1) <= 2
            and float(files[a["file"]][3]["format"]["duration"]) >= dur - 0.001,
            "音轨长度或音量错误",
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
            "预览时长不匹配",
        )
        check(
            snapshot == digest(project.plan) and files == records(project, plan),
            "渲染过程中素材或剪辑单改变，请重试",
        )
        if master:
            check(not master.exists(), "输出已经存在")
            shutil.move(tmp / "preview.mp4", master)
            print(master)
            return
        out = project.review / version
        out.mkdir()
        shutil.move(tmp / "preview.mp4", out / "preview.mp4")
        put(
            out / "cut.json",
            dict(
                plan=plan,
                files=files,
                source=snapshot,
                video=digest(out / "preview.mp4"),
            ),
        )
        code = digest(out / "cut.json")[:8]
        payload = json.dumps(
            [
                project.path.name,
                version,
                code,
                [
                    [c["start"] / 30, c.get("label", Path(c["file"]).stem)]
                    for c in clips
                ],
            ],
            ensure_ascii=False,
        ).replace("<", r"\u003c")
        (out / "审片.html").write_text(
            Path(__file__)
            .with_name("review.html")
            .read_text(encoding="utf-8")
            .replace("DATA_HERE", payload),
            encoding="utf-8",
        )
        print(out / "审片.html", code)


def approved(project, version, code):
    check(re.fullmatch("V[0-9]+", version), "版本号错误")
    v = project.review / version
    check(not v.is_symlink() and v.is_dir(), "找不到指定审片版本")
    file = v / "cut.json"
    check(digest(file)[:8] == code, "版本确认码不符")
    data = get(file)
    plan = data["plan"]
    check(
        data["source"] == digest(project.plan)
        and data["files"] == records(project, plan)
        and data["video"] == digest(v / "preview.mp4"),
        "素材、剪辑单或预览有变化，请重新审片",
    )
    return plan, data


def deliver(project, version, code, install, lib):
    plan, data = approved(project, version, code)
    import pyJianYingDraft as j

    w, h = plan.get("canvas", [2160, 3840])
    script = j.ScriptFile(w, h, 30, True)
    script.append_track(j.TrackSpec(j.TrackType.video, "原片"))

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
            "原片",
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
    check(not target.exists(), "相同版本已生成，不重复写入")
    if install:
        check((lib / "root_meta_info.json").is_file(), "未找到剪映本地库")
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
            "源文件丢失",
        )
        os.rename(p, target)
    put(
        project.delivery / (name + ("-已放入.json" if install else "-文件版.json")),
        dict(
            version=version,
            code=code,
            path=str(target),
            status="文件已生成，剪映打开待验证",
        ),
    )
    print(target)
