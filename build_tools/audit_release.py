"""Fail a release build when Nexus AI application source/resources leak outside EXE."""
from pathlib import Path
import sys


root = Path(__file__).resolve().parent.parent / "dist" / "Nexus AI"
internal = root / "_internal"
errors = []

for name in ("ui", "frontend", "assets", "app", "core", "database", "providers", "widgets"):
    if (internal / name).exists():
        errors.append(str(internal / name))

for path in internal.rglob("*"):
    if not path.is_file():
        continue
    rel = path.relative_to(internal).as_posix()
    if path.suffix.lower() in {".py", ".pyc", ".pyo", ".ui", ".html", ".css", ".map"}:
        errors.append(rel)
    if path.suffix.lower() == ".js" and not rel.startswith("PySide6/"):
        errors.append(rel)

if errors:
    print("Release audit FAILED. Exposed application files:")
    for item in errors[:100]:
        print(" -", item)
    raise SystemExit(1)

print("Release audit passed: no exposed Nexus AI UI/frontend/assets source.")
