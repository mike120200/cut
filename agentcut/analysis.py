"""Local cut detection, cached thumbnails and optional OpenMontage adapters."""

import hashlib
import html
import importlib.util
import re
import subprocess as sp

from .project import VIDEO, check, get, probe, put, run


def module(root, name):
    path = root.resolve() / "lib" / f"{name}.py"
    check(path.is_file(), f"Missing OpenMontage module {name}")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def reference(project, path, threshold=0.30):
    path = path.expanduser().resolve()
    check(path.is_file() and path.suffix.lower() in VIDEO, project.text["local"])
    check(0 < threshold < 1, project.text["threshold"])
    duration = float(probe(path)["format"]["duration"])
    key = hashlib.sha256(
        repr(
            (
                str(path),
                path.stat().st_size,
                path.stat().st_mtime_ns,
                threshold,
                project.lang,
            )
        ).encode()
    ).hexdigest()[:16]
    folder = project.work / project.layout["storyboards"] / key
    folder.mkdir(parents=True, exist_ok=True)
    manifest = folder / "shots.json"
    if manifest.exists() and (folder / "index.html").exists():
        return manifest
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        path,
        "-an",
        "-vf",
        f"setpts=PTS-STARTPTS,scale=320:-2,format=rgb24,select='gt(scene,{threshold})',metadata=print:file=-",
        "-f",
        "null",
        "-",
    ]
    raw = sp.check_output(cmd, text=True)
    times = [0.0]
    for t in re.findall(r"pts_time:([0-9.]+)", raw):
        if float(t) - times[-1] >= 0.2 and duration - float(t) >= 0.2:
            times.append(float(t))
    times.append(duration)
    shots = []
    cards = []
    for i, (a, b) in enumerate(zip(times, times[1:]), 1):
        t = (a + b) / 2
        thumb = folder / f"{i:04}.jpg"
        run(
            "-ss",
            str(t),
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            "scale=320:-2",
            "-q:v",
            "3",
            thumb,
        )
        if not thumb.exists():
            run(
                "-ss",
                str(a),
                "-i",
                path,
                "-frames:v",
                "1",
                "-vf",
                "scale=320:-2",
                thumb,
            )
        check(thumb.is_file(), project.text["extract"])
        shots.append(
            dict(start=a, end=b, seconds=round(b - a, 4), sample=t, image=thumb.name)
        )
        cards.append(
            f'<a href="{html.escape(path.as_uri(), quote=True)}#t={a},{b}"><img src="{thumb.name}" alt="{project.text["shot"]} {i}"><p>{i:02}　{a:.2f} – {b:.2f} s　·　{b - a:.2f} s</p></a>'
        )
    put(
        manifest,
        dict(file=str(path), threshold=threshold, duration=duration, shots=shots),
    )
    page = """<!doctype html><html lang="LANGUAGE"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
 <title>REPORT_TITLE</title><style>body{max-width:1120px;margin:4vh auto;padding:16px;background:#101416;color:#ede8db;font:16px system-ui}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px}a{color:#c9eabe;background:#1e2628;padding:12px;border-radius:12px;text-decoration:none}img{width:100%;height:250px;object-fit:contain}p{font-size:14px}</style>"""
    page = page.replace("LANGUAGE", project.lang).replace(
        "REPORT_TITLE", project.text["report"]
    )
    summary = project.text["summary"].format(
        duration=duration, count=len(shots), avg=duration / len(shots)
    )
    page += f"<h1>{html.escape(path.name)}</h1><p>{summary}</p><main>"
    (folder / "index.html").write_text(
        page + "".join(cards) + "</main>", encoding="utf-8"
    )
    return manifest


def analyze(project, om=None):
    rows = project.scan()
    paths = [project.media(k) for k in rows]
    if om:
        # Don't allow upstream defaults to write frames next to original media.
        review = module(om, "source_media_review").review_source_media(
            paths, {}, tool_registry={}
        )
        put(project.work / "openmontage.json", review)
    index = {}
    for k, p in zip(rows, paths):
        if p.suffix.lower() in VIDEO:
            index[k] = str(reference(project, p).relative_to(project.work))
    put(project.work / project.layout["index"], index)
    print(project.work / project.layout["index"])


def search(project, om, query):
    import numpy as np

    clip = module(om, "clip_embedder")
    q = clip.embed_texts([query])[0]
    hits = []
    for key, relative in get(project.work / project.layout["index"]).items():
        manifest = project.work / relative
        shots = get(manifest)["shots"]
        cache = manifest.with_name("clip-vit-base-patch32.npy")
        if not cache.exists():
            images = [manifest.parent / x["image"] for x in shots]
            vectors = np.concatenate(
                [
                    clip.embed_images(images[i : i + 16])
                    for i in range(0, len(images), 16)
                ]
            )
            np.save(cache, vectors)
        scores = np.load(cache, allow_pickle=False) @ q
        hits.extend(
            (float(score), key, shot["sample"]) for score, shot in zip(scores, shots)
        )
    for score, key, t in sorted(hits, reverse=True)[:10]:
        print(f"{score:.3f} {key} @ {t:.3f}s")


def sample(project, path, start, end, count):
    """Sample a bounded interval, including long takes with no cuts."""
    path = path.expanduser().resolve()
    check(path.is_file() and path.suffix.lower() in VIDEO, project.text["video"])
    duration = float(probe(path)["format"]["duration"])
    stop = duration if end is None else end
    check(
        0 <= start < stop <= duration and 1 <= count <= 40,
        project.text["interval"],
    )
    info = path.stat()
    key = hashlib.sha256(
        repr((str(path), info.st_size, info.st_mtime_ns, start, stop, count)).encode()
    ).hexdigest()[:16]
    folder = project.work / project.layout["samples"] / key
    folder.mkdir(parents=True, exist_ok=True)
    times = []
    for i in range(count):
        t = round(start + (stop - start) * (i + 0.5) / count, 6)
        name = f"{i:02}.jpg"
        if not (folder / name).is_file():
            run(
                "-ss",
                str(t),
                "-i",
                path,
                "-frames:v",
                "1",
                "-vf",
                "scale=320:220:force_original_aspect_ratio=decrease,pad=320:220:(ow-iw)/2:(oh-ih)/2",
                "-q:v",
                "3",
                folder / name,
            )
        if not (folder / name).exists():
            break
        times.append({"time": t, "image": name})
    check(times, project.text["earlier"])
    cols = min(len(times), 4)
    rows = (len(times) + cols - 1) // cols
    run(
        "-i",
        folder / "%02d.jpg",
        "-vf",
        f"tile={cols}x{rows}:padding=3",
        "-frames:v",
        "1",
        "-q:v",
        "2",
        folder / "sheet.jpg",
    )
    put(folder / "times.json", {"file": str(path), "samples": times})
    print(folder / "sheet.jpg", folder / "times.json")
