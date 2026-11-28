"""Refresh the viewer catalog from Valkyrie-4's CAD and print directories."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
assembly, = (ROOT / "02_CAD_Master_Assembly").glob("*.obj")
parts = sorted((ROOT / "01_STLs_Print_Ready_V2").glob("*.stl"))


def url(path):
    return "../../" + path.relative_to(ROOT).as_posix()


catalog = {
    "assembly": url(assembly),
    "assemblySTL": url(assembly.with_suffix(".stl")),
    "materials": url(assembly.with_suffix(".mtl")),
    "parts": [{"label": p.stem.split("_", 1)[1].replace("_", " ")
               .replace("abs ", "ABS ").replace("ebb36 can", "EBB36 CAN")
               .replace("tzv6", "TZ-V6").replace("raspberry pi", "Raspberry Pi")
               .replace("sherpa", "Sherpa").replace(" v2", " V2"), "url": url(p)}
              for p in parts],
}
(HERE / "viewer/manifest.json").write_text(json.dumps(catalog, indent=2) + "\n")
