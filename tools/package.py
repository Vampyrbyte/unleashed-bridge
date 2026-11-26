#!/usr/bin/env python3
"""Builds dist/unleashed-bridge_<version>.zip from mod/, in the layout Factorio expects
(one top folder named <name>_<version>). Only the mod ships: tests and tools stay out."""

import json
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
MOD = ROOT / "mod"


def main() -> None:
    info = json.loads((MOD / "info.json").read_text(encoding="utf-8"))
    top = f"{info['name']}_{info['version']}"
    out = ROOT / "dist" / f"{top}.zip"
    out.parent.mkdir(exist_ok=True)
    files = sorted(p for p in MOD.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, f"{top}/{p.relative_to(MOD).as_posix()}")
    print(f"{out.relative_to(ROOT)}: {len(files)} files")


if __name__ == "__main__":
    main()
