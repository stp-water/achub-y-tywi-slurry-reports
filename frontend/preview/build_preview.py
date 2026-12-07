"""Build the clickable PREVIEW of the frontend (not the real website).

Usage:  python3 preview/build_preview.py <seed.js> <output-folder>

Copies the real frontend, points it at a pretend server that runs inside the
browser (preview/mock-server.js), and adds a banner saying it is a preview.
seed.js holds sample reports made with the real backend.
"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parent
PREVIEW_API = "https://api.preview.invalid"
# The same Leaflet 1.9.4 files as vendor/leaflet (sha256 checked identical on 7 Dec 2026),
# loaded from cdnjs with integrity hashes, because preview pages may only load libraries from set hosts.
CDN = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4"
LEAFLET = {
    "leaflet.js": "sha384-cxOPjt7s7Iz04uaHJceBmS+qpjv2JkIHNVcuOrM+YHwZOmJGBXI00mdUXEq65HTH",
    "leaflet.css": "sha384-sHL9NAb7lN7rfvG5lfHpm643Xkcjzp4jFvuavGOndn6pjVqS6ny56CAt3nsEVT4H",
}

FORM_BANNER = """<div class="preview-banner" role="note">
  <p><strong>Preview of the report form.</strong> Nothing you enter is sent anywhere. In this preview the map pictures and your phone's location don't load: tap the map or press "Put pin at map centre".</p>
  <p><a href="admin/index.html">Open the admin preview</a> · <a href="#" data-preview-reset>Start again</a></p>
</div>
"""
ADMIN_BANNER = """<div class="preview-banner" role="note">
  <p><strong>Preview of the admin area.</strong> Log in with username <strong>demo</strong> and password <strong>preview-password</strong>. Sample reports are marked SAMPLE DATA. Export buttons can't save files in the preview.</p>
  <p><a href="../index.html">Back to the report form</a> · <a href="#" data-preview-reset>Start again</a></p>
</div>
"""


def replace_once(text, old, new, where):
    if text.count(old) != 1:
        sys.exit(f"{where}: expected one '{old[:40]}'")
    return text.replace(old, new)


def main(seed: Path, out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in ("index.html", "admin", "css", "js"):  # Leaflet comes from cdnjs in the preview (see LEAFLET)
        src = FRONTEND / name
        (shutil.copytree if src.is_dir() else shutil.copy2)(src, out / name)
    (out / "preview").mkdir()
    for name in ("mock-server.js", "preview.css"):
        shutil.copy2(HERE / name, out / "preview" / name)
    shutil.copy2(seed, out / "preview" / "seed.js")

    for page, prefix, banner in (("index.html", "", FORM_BANNER), ("admin/index.html", "../", ADMIN_BANNER)):
        p = out / page
        t = p.read_text(encoding="utf-8")
        t = t.replace("http://localhost:8000", PREVIEW_API)
        t = replace_once(t, "script-src 'self'; style-src 'self';", f"script-src 'self' {CDN}/; style-src 'self' {CDN}/;", page)
        t = replace_once(t, f'<link rel="stylesheet" href="{prefix}vendor/leaflet/leaflet.css">',
                         f'<link rel="stylesheet" href="{CDN}/leaflet.css" integrity="{LEAFLET["leaflet.css"]}" crossorigin="anonymous">', page)
        t = replace_once(t, f'<script defer src="{prefix}vendor/leaflet/leaflet.js"></script>',
                         f'<script defer src="{CDN}/leaflet.js" integrity="{LEAFLET["leaflet.js"]}" crossorigin="anonymous"></script>', page)
        t = replace_once(t, "</head>", f'  <link rel="stylesheet" href="{prefix}preview/preview.css">\n'
                         f'  <script src="{prefix}preview/seed.js"></script>\n'
                         f'  <script src="{prefix}preview/mock-server.js"></script>\n</head>', page)
        t = replace_once(t, "<title>", "<title>Preview: ", page) if "<title>" in t else t
        body = "<body>" if page == "index.html" else '<body class="admin">'
        t = replace_once(t, body, body + "\n" + banner, page)
        if page == "admin/index.html":  # "#settings" is reserved by claude.ai
            t = replace_once(t, 'href="#settings" data-route="settings"', 'href="#admin-settings" data-route="admin-settings"', page)
        p.write_text(t, encoding="utf-8")

    cfg = out / "js" / "config.js"
    cfg.write_text(replace_once(cfg.read_text(encoding="utf-8"), "http://localhost:8000", PREVIEW_API, "config.js"), encoding="utf-8")
    adm = out / "js" / "admin" / "admin.js"
    adm.write_text(replace_once(adm.read_text(encoding="utf-8"), 'if (name === "settings")', 'if (name === "admin-settings")', "admin.js"), encoding="utf-8")
    print(f"Preview built in {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
