"""Loads the translation files (one per language) from backend/translations/."""
import json
from functools import lru_cache

from .settings import BACKEND_DIR

SUPPORTED = ("en", "cy")  # English and Welsh (cy.json holds only the public wording)


def pick(lang: str | None) -> str:
    return lang if lang in SUPPORTED else "en"


def _read(lang: str) -> dict:
    with open(BACKEND_DIR / "translations" / f"{lang}.json", encoding="utf-8") as f:
        return json.load(f)


def _over(base, extra):
    """Welsh on top of English: anything missing from cy.json falls back to English."""
    if isinstance(base, dict) and isinstance(extra, dict):
        return {k: _over(v, extra.get(k)) for k, v in base.items()}
    return base if extra is None else extra


@lru_cache
def load(lang: str = "en") -> dict:
    lang = pick(lang)
    return _read("en") if lang == "en" else _over(_read("en"), _read(lang))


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


def error_message(code: str, lang: str | None = "en", **kwargs) -> str:
    lang = pick(lang)
    msg = load(lang)["errors"].get(code) or load(lang)["errors"]["SERVER_ERROR"]
    try:
        return msg.format(**kwargs)
    except (KeyError, IndexError):
        return msg
