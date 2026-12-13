"""Choose a project language independently of its immutable on-disk layout."""

import json
import locale
import os
from functools import lru_cache
from pathlib import Path

LANGUAGES = ("en-US", "zh-CN")


def language(explicit=None):
    value = explicit or os.environ.get("AGENTCUT_LANG") or locale.getlocale()[0] or "en"
    return "zh-CN" if value.lower().startswith("zh") else "en-US"


@lru_cache
def catalog(lang):
    if lang not in LANGUAGES:
        raise ValueError(f"Unsupported language: {lang}")
    return json.loads(
        (Path(__file__).parent / "locales" / f"{lang}.json").read_text(encoding="utf-8")
    )
