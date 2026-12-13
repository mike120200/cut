"""Reusable personal editing skills, isolated from application instructions."""

import hashlib
import json
import math
import re
import statistics
import tempfile
from pathlib import Path

from .project import check, digest, get, put


def library(project):
    directory = project.path.parent / ".agentcut" / "skills"
    check(
        not directory.parent.is_symlink() and not directory.is_symlink(),
        project.text["folder_link"],
    )
    return directory


def available(project):
    items = []
    for entry in sorted(library(project).glob("style-*/style.json")):
        skill = entry.parent / "SKILL.md"
        if (
            entry.parent.is_symlink()
            or entry.is_symlink()
            or skill.is_symlink()
            or not skill.is_file()
        ):
            continue
        items.append((get(entry), skill))
    return sorted(items, key=lambda row: row[0]["title"])


def show(project):
    items = available(project)
    if not items:
        return
    current = get(project.config).get("style")
    print(project.text["one_style" if len(items) == 1 else "many_styles"])
    for i, (item, _) in enumerate(items, 1):
        selected = " *" if current == item["title"] else ""
        print(f"{i}. {item['title']} · {item['summary']}{selected}")
    print(project.text["no_style"])


def choose(project, title):
    cfg = get(project.config)
    if title == "none":
        put(project.config, {**cfg, "style": None})
        print(project.text["no_style"])
        return
    match = next(
        ((item, path) for item, path in available(project) if item["title"] == title),
        None,
    )
    check(match, project.text["unknown_style"])
    item, path = match
    put(project.config, {**cfg, "style": title})
    print(title, path)


def active(project):
    title = get(project.config).get("style")
    if not title:
        return None
    for item, path in available(project):
        if item["title"] == title:
            return {**item, "digest": digest(path)}
    raise ValueError(project.text["unknown_style"])


def suggest(plan):
    w, h = plan.get("canvas", [2160, 3840])
    framing = "竖屏" if h > w else ("横屏" if w > h else "方形")
    median = statistics.median(c["frames"] for c in plan["clips"]) / 30
    pace = "轻快短切" if median < 2 else ("自然叙事" if median < 4 else "舒缓长镜")
    return framing + pace


def save(project, version, code, title, summary, rules):
    # Read the delivered snapshot, never a later edit of the working plan.
    check(
        re.fullmatch(r"V[0-9]+", version) and re.fullmatch("[a-f0-9]{8}", code),
        project.text["version"],
    )
    snapshot = project.review / version / "cut.json"
    stem = f"{project.path.name}_{version}_{code}"
    receipts = [
        project.delivery / (stem + project.layout[k]) for k in ("placed", "packaged")
    ]
    check(any(p.is_file() for p in receipts), project.text["undelivered"])
    check(digest(snapshot)[:8] == code, project.text["code"])
    plan = get(snapshot)["plan"]
    seconds = [c["frames"] / 30 for c in plan["clips"]]
    return _write_style(
        project,
        title or suggest(plan),
        summary,
        rules,
        seconds,
        plan.get("canvas", [2160, 3840]),
    )


def save_reference(project, manifests, title, summary, rules):
    root = (project.work / project.layout["storyboards"]).resolve()
    error = project.text["bad_reference"]
    seconds = []
    for path in dict.fromkeys(p.expanduser().resolve() for p in manifests):
        check(
            path.name == "shots.json"
            and path.parent.parent == root
            and re.fullmatch("[a-f0-9]{16}", path.parent.name)
            and path.is_file()
            and path.with_name("index.html").is_file(),
            error,
        )
        data = get(path)
        shots = data.get("shots") if isinstance(data, dict) else None
        check(isinstance(shots, list) and shots, error)
        for shot in shots:
            value = shot.get("seconds") if isinstance(shot, dict) else None
            check(
                type(value) in (float, int) and math.isfinite(value) and value > 0,
                error,
            )
            seconds.append(value)
    check(seconds, error)
    return _write_style(project, title, summary, rules, seconds)


def _write_style(project, title, summary, rules, seconds, canvas=None):
    title = title.strip()
    check(
        re.fullmatch(r"[\u3400-\u9fffA-Za-z0-9· -]{2,32}", title)
        and re.search(r"[\u3400-\u9fff]", title),
        project.text["title_required"],
    )
    check(
        bool(rules)
        and all(
            s.strip()
            and len(s) <= 350
            and not re.search(r"[\r\n]|https?://|(?:^|\s)[/~]|[A-Za-z]:[\\/]", s)
            for s in [summary, *rules]
        ),
        project.text["bad_rules"],
    )
    directory = library(project)
    directory.mkdir(parents=True, exist_ok=True)
    slug = "style-" + hashlib.sha256(title.encode()).hexdigest()[:16]
    target = directory / slug
    check(not target.exists(), project.text["duplicate_style"])
    meta = dict(
        title=title,
        summary=summary,
        median_seconds=round(statistics.median(seconds), 3),
    )
    framing = ""
    if canvas:
        meta["canvas"] = canvas
        framing = f"- Preferred canvas: {canvas[0]} × {canvas[1]}.\n"
    description = json.dumps(
        f"Apply the {title} editing style when the user selects it. {summary}",
        ensure_ascii=False,
    )
    body = f"""---
name: {slug}
description: {description}
---

# {title}

Use these defaults only for an explicitly selected style. The current brief takes priority.
Keep the subject, footage and timings specific to the new project.

{framing}- Reference cut length (median): {meta["median_seconds"]} seconds. Adapt to complete actions.
"""
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        folder = Path(tmp) / slug
        (folder / "agents").mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            body + "".join(f"- {r.strip()}\n" for r in rules), encoding="utf-8"
        )
        # JSON string literals also work as quoted YAML scalars.
        label = json.dumps(title, ensure_ascii=False)
        desc = json.dumps(summary, ensure_ascii=False)
        (folder / "agents/openai.yaml").write_text(
            f"interface:\n  display_name: {label}\n  short_description: {desc}\n",
            encoding="utf-8",
        )
        put(folder / "style.json", meta)
        folder.rename(target)
    print(title, target / "SKILL.md")
    return target
