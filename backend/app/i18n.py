"""Loads the translation files (one per language) from backend/translations/."""
import json
from functools import lru_cache

from .settings import BACKEND_DIR

SUPPORTED = ("en",)  # add "cy" when the Welsh file exists


@lru_cache
def load(lang: str = "en") -> dict:
    if lang not in SUPPORTED:
        lang = "en"
    with open(BACKEND_DIR / "translations" / f"{lang}.json", encoding="utf-8") as f:
        return json.load(f)


def all_sign_codes() -> list[str]:
    t = load("en")
    return [s["code"] for track in ("A", "B") for s in t["signs"][track]]


def sign_label(code: str, lang: str = "en") -> str:
    t = load(lang)
    for track in ("A", "B"):
        for s in t["signs"][track]:
            if s["code"] == code:
                return s["label"]
    return code


def error_message(code: str, lang: str = "en", **kwargs) -> str:
    msg = load(lang)["errors"].get(code) or load(lang)["errors"]["SERVER_ERROR"]
    try:
        return msg.format(**kwargs)
    except (KeyError, IndexError):
        return msg
