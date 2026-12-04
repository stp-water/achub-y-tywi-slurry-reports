"""Point the frontend at the live backend in one step (run once when deploying).

Usage:  python3 set_api_address.py https://api.example.org

It updates the three places that hold the backend address: js/config.js and the
Content-Security-Policy line in index.html and admin/index.html.
"""
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).parent
FILES = ["js/config.js", "index.html", "admin/index.html"]


def main(new: str) -> None:
    u = urlparse(new)
    if u.scheme != "https" or not u.netloc or u.path not in ("", "/"):
        sys.exit("Please give just the backend address starting with https://, e.g. https://api.example.org")
    new = f"https://{u.netloc}"
    config = (HERE / "js/config.js").read_text(encoding="utf-8")
    m = re.search(r'API_BASE = "([^"]+)"', config)
    if not m:
        sys.exit("Could not find API_BASE in js/config.js")
    old = m.group(1)
    for name in FILES:
        path = HERE / name
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count == 0:
            sys.exit(f"{name}: the current address {old} was not found; nothing changed in this file")
        path.write_text(text.replace(old, new), encoding="utf-8")
        print(f"{name}: {old} -> {new} ({count} place{'s' if count > 1 else ''})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
