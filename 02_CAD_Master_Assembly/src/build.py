#!/usr/bin/env python3
"""Regenerate every generated CAD file of Valkyrie-4 from its OpenSCAD source.

    python3 02_CAD_Master_Assembly/src/build.py            # rebuild
    python3 02_CAD_Master_Assembly/src/build.py --check    # rebuild to a scratch folder and
                                                           # compare with the files in the repo

Sources -> outputs
    src/NN_*.scad                          -> 01_STLs_Print_Ready_V2/NN_*.stl
    voron24_stealthchanger_v2_master.scad  -> voron24_stealthchanger_v2_complete_assembly.stl/.obj/.mtl

Needs only Python 3.8+ and the `openscad` command (tested with OpenSCAD 2021.01).
"""
import argparse
import math
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
CAD = SRC.parent
ROOT = CAD.parent
PRINT_DIR = ROOT / "01_STLs_Print_Ready_V2"
MASTER = CAD / "voron24_stealthchanger_v2_master.scad"
ASSEMBLY = CAD / "voron24_stealthchanger_v2_complete_assembly"
SCRATCH = SRC / ".build"


def openscad(source, target, defines=()):
    exe = shutil.which("openscad")
    if exe is None:
        raise SystemExit("build.py: the `openscad` command was not found; install OpenSCAD 2021.01 or newer")
    cmd = [exe, "-q", "--export-format", "binstl", "-o", str(target)]
    for name, value in defines:
        cmd += ["-D", f'{name}="{value}"']
    cmd.append(str(source))
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0 or not target.exists():
        raise SystemExit(f"build.py: OpenSCAD failed on {source.name}:\n{done.stderr.strip()}")


def read_stl(path):
    """Triangles of a binary STL as a list of 3 x (x, y, z)."""
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
    if len(data) != 84 + 50 * count:
        raise SystemExit(f"build.py: {path} is not a binary STL")
    return [tuple(struct.unpack_from("<3f", data, 84 + 50 * i + 12 + 12 * k) for k in range(3)) for i in range(count)]


def normal(tri):
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = tri
    ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    return (nx / length, ny / length, nz / length) if length else (0.0, 0.0, 0.0)


def write_stl(path, triangles, title):
    out = bytearray(title.encode("ascii")[:80].ljust(80, b"\0"))
    out += struct.pack("<I", len(triangles))
    for tri in triangles:
        out += struct.pack("<3f", *normal(tri))
        for vertex in tri:
            out += struct.pack("<3f", *vertex)
        out += b"\0\0"
    path.write_bytes(bytes(out))


def measure(triangles):
    """(triangle count, volume, bounding box) - enough to tell two exports apart."""
    volume = 0.0
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for a, b, c in triangles:
        volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                   + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
        for vertex in (a, b, c):
            for k in range(3):
                lo[k] = min(lo[k], vertex[k])
                hi[k] = max(hi[k], vertex[k])
    return len(triangles), volume, lo + hi


def same(a, b):
    (na, va, ba), (nb, vb, bb) = measure(a), measure(b)
    return na == nb and math.isclose(va, vb, rel_tol=1e-6, abs_tol=1e-3) and all(
        math.isclose(p, q, abs_tol=1e-4) for p, q in zip(ba, bb))


def master_groups():
    """Material groups and colours, read from the master file so there is one definition."""
    text = MASTER.read_text()
    names = re.search(r"^groups = \[(.*?)\];", text, re.S | re.M)
    colours = re.search(r"^palette = \[(.*?)\];", text, re.S | re.M)
    if not names or not colours:
        raise SystemExit(f"build.py: `groups` / `palette` not found in {MASTER.name}")
    groups = re.findall(r'"(\w+)"', names.group(1))
    palette = [tuple(float(v) for v in rgb.split(",")) for rgb in re.findall(r"\[([^\[\]]+)\]", colours.group(1))]
    if len(groups) != len(palette) or not groups:
        raise SystemExit(f"build.py: {len(groups)} groups but {len(palette)} colours in {MASTER.name}")
    return list(zip(groups, palette))


def write_obj(path, groups):
    lines = [f"mtllib {path.with_suffix('.mtl').name}"]
    offset = 0
    for name, triangles in groups:
        index = {}
        faces = []
        vertices = []
        for tri in triangles:
            face = []
            for vertex in tri:
                key = tuple(round(c, 3) for c in vertex)
                if key not in index:
                    index[key] = len(vertices) + 1
                    vertices.append(key)
                face.append(index[key] + offset)
            faces.append(face)
        lines += [f"g {name}", f"usemtl {name}"]
        lines += ["v %.3f %.3f %.3f" % v for v in vertices]
        lines += ["f %d %d %d" % tuple(f) for f in faces]
        offset += len(vertices)
    path.write_text("\n".join(lines) + "\n")


def write_mtl(path, groups):
    blocks = []
    for name, (r, g, b) in groups:
        blocks.append("\n".join([
            f"newmtl {name}", "Ka %.3f %.3f %.3f" % (0.3 * r, 0.3 * g, 0.3 * b),
            "Kd %.3f %.3f %.3f" % (r, g, b), "Ks 0.25 0.25 0.25", "Ns 40", "d 1.0", ""]))
    path.write_text("\n".join(blocks))


def build(print_dir, assembly):
    SCRATCH.mkdir(exist_ok=True)
    try:
        parts = sorted(SRC.glob("[0-9][0-9]_*.scad"))
        if not parts:
            raise SystemExit("build.py: no NN_*.scad part sources found")
        for source in parts:
            raw = SCRATCH / (source.stem + ".stl")
            openscad(source, raw)
            write_stl(print_dir / raw.name, read_stl(raw), f"Valkyrie-4 {source.stem} (source: src/{source.name})")
            print(f"  {source.name} -> {raw.name}")
        groups = []
        for name, colour in master_groups():
            raw = SCRATCH / f"assembly_{name}.stl"
            openscad(MASTER, raw, [("part", name)])
            groups.append((name, colour, read_stl(raw)))
        write_stl(assembly.with_suffix(".stl"), [t for _, _, tris in groups for t in tris],
                  "Valkyrie-4 layout model (source: voron24_stealthchanger_v2_master.scad)")
        write_obj(assembly.with_suffix(".obj"), [(n, t) for n, _, t in groups])
        write_mtl(assembly.with_suffix(".mtl"), [(n, c) for n, c, _ in groups])
        print(f"  {MASTER.name} -> {assembly.name}.stl/.obj/.mtl ({len(groups)} material groups)")
        return [source.stem + ".stl" for source in parts]
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)


def check():
    """Rebuild into a scratch folder; fail if a file in the repository does not match its source."""
    fresh = SRC / ".check"
    shutil.rmtree(fresh, ignore_errors=True)
    (fresh / "parts").mkdir(parents=True)
    try:
        names = build(fresh / "parts", fresh / ASSEMBLY.name)
        stale = []
        for name in names:
            if not (PRINT_DIR / name).exists() or not same(read_stl(PRINT_DIR / name), read_stl(fresh / "parts" / name)):
                stale.append(f"01_STLs_Print_Ready_V2/{name}")
        unknown = sorted(p.name for p in PRINT_DIR.glob("*.stl") if p.name not in names)
        if not ASSEMBLY.with_suffix(".stl").exists() or not same(
                read_stl(ASSEMBLY.with_suffix(".stl")), read_stl((fresh / ASSEMBLY.name).with_suffix(".stl"))):
            stale.append(ASSEMBLY.with_suffix(".stl").name)
        for suffix in (".obj", ".mtl"):
            repo = ASSEMBLY.with_suffix(suffix)
            if not repo.exists() or repo.read_text() != (fresh / ASSEMBLY.name).with_suffix(suffix).read_text():
                stale.append(repo.name)
        for name in stale:
            print(f"STALE: {name} does not match its OpenSCAD source - run build.py")
        for name in unknown:
            print(f"NO SOURCE: 01_STLs_Print_Ready_V2/{name} has no src/{Path(name).stem}.scad")
        return 1 if stale or unknown else 0
    finally:
        shutil.rmtree(fresh, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="compare the repository files with a fresh export")
    if parser.parse_args().check:
        sys.exit(check())
    build(PRINT_DIR, ASSEMBLY)
