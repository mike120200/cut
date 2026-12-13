"""Generate an offline fixture without distributing any media."""

from .analysis import reference
from .edit import build
from .i18n import catalog, language
from .project import Project, check, put, run


def demo(root, lang=None):
    name = "AgentCut-Demo"
    check(
        not (root.expanduser() / name).exists(),
        catalog(language(lang))["existing"],
    )
    p = Project(root, name, True, lang)
    source = p.src / "color.mov"
    run(
        "-f",
        "lavfi",
        "-i",
        "color=0x254239:s=360x640:r=30:d=2",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=s=360x640:r=30:d=3",
        "-f",
        "lavfi",
        "-i",
        "color=0xFFCA85:s=360x640:r=30:d=2",
        "-filter_complex",
        "[0:v][1:v][2:v]concat=n=3:v=1:a=0",
        "-c:v",
        "libx264",
        source,
    )
    run(
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=330:duration=6",
        "-af",
        "tremolo=f=2:d=1,afade=t=out:st=5:d=1",
        p.src / "tone.wav",
    )
    put(
        p.plan,
        {
            "canvas": [1080, 1920],
            "clips": [
                {"file": source.name, "in": t, "frames": n, "label": label}
                for t, n, label in [
                    (0.5, 45, p.text["green"]),
                    (2, 90, p.text["pattern"]),
                    (5, 45, p.text["yellow"]),
                ]
            ],
            "audio": [{"file": "tone.wav", "gain": 0.35}],
        },
    )
    p.scan()
    print(reference(p, source).with_name("index.html"))
    build(p)
