#!/usr/bin/env python3
"""Create a bounded inventory of the recovered Android Kotlin/Gradle source for safe integration."""
from pathlib import Path
root = Path("SmartFarmAI")
out = []
for p in sorted(root.rglob("*")):
    if p.is_file() and (p.suffix in {".kt", ".kts", ".gradle"} or p.name == "AndroidManifest.xml"):
        rel = p.relative_to(root).as_posix()
        out.append(f"FILE {rel} ({p.stat().st_size} bytes)")
        if p.name in {"MainActivity.kt", "FarmDatabase.kt", "FarmDao.kt", "Models.kt", "build.gradle.kts", "AndroidManifest.xml"}:
            text = p.read_text(encoding="utf-8", errors="replace")
            out.append("----- BEGIN " + rel + " -----")
            out.append(text[:18000])
            out.append("----- END " + rel + " -----")
Path("android-source-inventory.txt").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out[:500]))
