"""
Downloads extra Google Fonts (latin + vietnamese subsets only) into
frontend/dist/vendor/fonts and appends @font-face rules to fonts.css.
Run once:  .venv\\Scripts\\python.exe build_tools\\fetch_fonts.py
"""
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "frontend" / "dist" / "vendor" / "fonts"
CSS_FILE = FONT_DIR / "fonts.css"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# family -> google css2 spec
FAMILIES = {
    "Oswald": "Oswald:wght@400..700",
    "Roboto Slab": "Roboto+Slab:wght@400..700",
    "Josefin Sans": "Josefin+Sans:wght@400..700",
    "Comfortaa": "Comfortaa:wght@400..700",
    "Dancing Script": "Dancing+Script:wght@400..700",
    "Pacifico": "Pacifico",
    "Caveat": "Caveat:wght@400..700",
    "Lobster": "Lobster",
    "Baloo 2": "Baloo+2:wght@400..700",
    "Source Code Pro": "Source+Code+Pro:wght@400..700",
    "Patrick Hand": "Patrick+Hand",
    "Archivo Black": "Archivo+Black",
    "Bitter": "Bitter:wght@400..700",
    "Barlow": "Barlow:wght@400;500;600;700",
}
KEEP = ("latin", "vietnamese")


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def main() -> int:
    existing = CSS_FILE.read_text(encoding="utf-8") if CSS_FILE.exists() else ""
    added = []
    for family, spec in FAMILIES.items():
        if f"font-family: '{family}'" in existing:
            print("skip (already bundled):", family)
            continue
        css = get(f"https://fonts.googleapis.com/css2?family={spec}&display=swap").decode("utf-8")
        blocks = re.findall(r"/\*\s*([\w-]+)\s*\*/\s*(@font-face\s*\{.*?\})", css, flags=re.S)
        got = 0
        for subset, block in blocks:
            if subset not in KEEP:
                continue
            url = re.search(r"url\((https://[^)]+\.woff2)\)", block).group(1)
            weight = re.search(r"font-weight:\s*([^;]+);", block).group(1).strip().replace(" ", "-")
            fname = f"{family.replace(' ', '')}-{subset}-{weight}.woff2"
            (FONT_DIR / fname).write_bytes(get(url))
            block = re.sub(r"url\([^)]+\)", f"url(./vendor/fonts/{fname})", block)
            added.append(block)
            got += 1
        print(f"{family}: {got} files")
        if got == 0:
            print("  WARNING: no latin/vietnamese subset found for", family)
    if added:
        CSS_FILE.write_text(existing.rstrip() + "\n" + "\n".join(added) + "\n", encoding="utf-8")
    print("done, appended", len(added), "@font-face rules")
    return 0


if __name__ == "__main__":
    sys.exit(main())
