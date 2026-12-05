#!/usr/bin/env python3
"""Run the Valkyrie-4 Klipper configuration in real Klipper, without hardware.

    python3 05_Tools/klipper_sim/run_sim.py [--keep]

What it does
  1. Fetches pinned copies of Klipper, klipper-toolchanger-easy, Klipper's MCU dictionaries
     (STM32F446 = Octopus V1.1, STM32G0B1 = EBB36) and mainsail.cfg into 05_Tools/.cache/
     (about 300 MB, needs network the first time, git, gcc and `uv` or `python3 -m venv`).
  2. Lays the files of 03_Klipper_Config_RPi/ out exactly as on the Raspberry Pi after
     klipper-toolchanger-easy's install.sh (TAP on each tool).
  3. Runs Klipper in batch mode with valkyrie_sim.py standing in for the docks and OptoTaps,
     and checks each scenario below: the configuration as shipped must load, home and refuse
     every un-calibrated tool change; with calibrated values a complete 4-tool print cycle must
     run with every pick-up and drop-off in the right dock.

Batch mode proves syntax, pin names, macro logic and travel limits.  It does not prove wiring,
motor directions or the measured positions - those are the owner's start-up checks.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
ROOT = TOOLS.parent
CONFIG = ROOT / "03_Klipper_Config_RPi"
CACHE = TOOLS / ".cache"

KLIPPER = ("https://github.com/Klipper3d/klipper.git", "e6c3e65fd583f2759f60dbec20a559e45d08fbd3")
KTC_EASY = ("https://github.com/jwellman80/klipper-toolchanger-easy.git", "e881fe40949a3999b0d63f59c22df589474eae9b")
# Dictionaries of the Klipper regression suite, https://github.com/Klipper3d/klipper/issues/1438
DICTIONARIES = ("https://github.com/user-attachments/files/33361355/klipper-dict-20261012.tar.gz",
                "853c632a718f10bc33537971c28f19ae521ed6023ea35508251bb5da687849e5")
MAINSAIL_CFG = ("https://raw.githubusercontent.com/mainsail-crew/mainsail-config/"
                "ff3869a621db17ce3ef660adbbd3fa321995ac42/client.cfg",
                "29d4c97b099e481c25c0a875b3f0696850a6aafa67775aee8d05e8682352ffb4")
MCU_DICTS = [("", "stm32f446.dict")] + [(f"et{n}=", "stm32g0b1.dict") for n in range(4)]
# The files install.sh links into ~/printer_data/config/toolchanger/readonly-configs/ (option 1).
READONLY = ["homing.cfg", "tool_detection.cfg", "toolchanger.cfg", "toolchanger-macros.cfg",
            "calibrate-offsets.cfg", "crash-detection.cfg", "user-configs/toolchanger-include.cfg"]

# Values a finished machine would have.  They stand in for the owner's measurements.
CALIBRATED = """
[stepper_y]
position_min: -130
[stepper_z]
position_max: 275
[tool T0]
params_park_x: 15.0
params_park_y: -114.0
params_park_z: 264.0
[tool T1]
params_park_x: 105.0
params_park_y: -114.0
params_park_z: 264.0
[tool T2]
params_park_x: 195.0
params_park_y: -114.0
params_park_z: 264.0
[tool T3]
params_park_x: 285.0
params_park_y: -114.0
params_park_z: 264.0
[tool_probe T0]
z_offset: -1.0
[gcode_macro VALKYRIE_SETUP]
variable_probe_calibrated: 1
variable_docks_calibrated: 1
[gcode_macro _CALIBRATION_SWITCH]
variable_x: 210.0
variable_y: 298.0
variable_z: 5.0
"""
# The defect of the original package: dock X in frame coordinates (365) on a 300 mm axis.
FRAME_COORDINATES = CALIBRATED + """
[tool T3]
params_park_x: 365.0
"""
PREPARE = ["G28", "QUAD_GANTRY_LEVEL", "G28 Z"]
PRINT = ["G90", "G1 X5 Y5 Z0.2 F12000", "G1 X295 Y5 E10 F3000", "G1 X295 Y295 E20", "G1 X5 Y295 E30", "G1 X5 Y5 E40"]


def pick_up(*tools):
    """Expected dock events for a chain of tool changes starting with tools[0] on the shuttle."""
    events = []
    for old, new in zip(tools, tools[1:]):
        events += [("dropoff", old), ("pickup", new)]
    return events


SCENARIOS = [
    dict(name="shipped: loads, homes, levels and meshes with T0", overlay="",
         gcode=PREPARE + ["BED_MESH_CALIBRATE", "T0", "VALKYRIE_SETUP"] + PRINT, events=[]),
    dict(name="shipped: T1 is refused until the docks are calibrated", overlay="",
         gcode=["G28", "T1"], error="dock positions are not calibrated", events=[]),
    dict(name="shipped: PRINT_START is refused until the probe is calibrated", overlay="",
         gcode=["PRINT_START BED_TEMP=105 TOOL_TEMP=250"], error="probe offset of T0 is not calibrated", events=[]),
    dict(name="shipped: SELECT_TOOL (bypassing T1) stops on the out-of-range dock", overlay="",
         gcode=["G28", "SELECT_TOOL T=1"], error="Move out of range", events=[]),
    dict(name="shipped: CALIBRATE_ALL_OFFSETS stops until the probe position is entered", overlay="",
         gcode=["G28", "CALIBRATE_ALL_OFFSETS"], error="Move out of range", events=[]),
    dict(name="calibrated: every tool is docked and picked up in turn", overlay=CALIBRATED,
         gcode=PREPARE + ["T1", "T2", "T3", "T0"], events=pick_up(0, 1, 2, 3, 0)),
    dict(name="calibrated: PRINT_START on T2, change to T1 while printing, PRINT_END", overlay=CALIBRATED,
         gcode=["PRINT_START BED_TEMP=105 TOOL_TEMP=250 TOOL=2"] + PRINT + ["M104 S250 T1", "T1"] + PRINT
               + ["PRINT_END", "PREHEAT_TOOLS TEMP=150", "STANDBY_ALL_TOOLS"],
         events=pick_up(0, 2, 1, 0)),
    dict(name="calibrated: PRINT_START without a tool temperature is refused", overlay=CALIBRATED,
         gcode=["PRINT_START BED_TEMP=105"], error="below min_extrude_temp", events=[]),
    dict(name="calibrated: a tool that starts in the wrong place is detected", overlay=CALIBRATED, mounted=2,
         gcode=PREPARE + ["T0"], events=pick_up(2, 0)),
    dict(name="calibrated: a tool change on a printer that was never homed is refused", overlay=CALIBRATED,
         gcode=["T1"], error="toolchanger status is uninitialized", events=[]),
    dict(name="calibrated: a tool change with the tool detected but the axes not homed is refused", overlay=CALIBRATED,
         gcode=["INITIALIZE_TOOLCHANGER", "T1"], error="axis not homed", events=[]),
    dict(name="calibrated: a tool that is missing from its dock stops the printer at pick-up", overlay=CALIBRATED, absent=1,
         gcode=PREPARE + ["T1"], error="No tool detected", events=[("dropoff", 0)]),
    dict(name="regression: dock X given in frame coordinates (365 mm) is rejected", overlay=FRAME_COORDINATES,
         gcode=PREPARE + ["T3"], error="Move out of range", events=[("dropoff", 0)]),
]


def run(cmd, **kwargs):
    done = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kwargs)
    if done.returncode != 0:
        raise SystemExit(f"run_sim.py: command failed: {' '.join(str(c) for c in cmd)}\n{done.stdout}{done.stderr}")
    return done.stdout


def download(url, target, sha256):
    if not target.exists():
        with urllib.request.urlopen(url, timeout=120) as reply:
            target.write_bytes(reply.read())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != sha256:
        target.unlink()
        raise SystemExit(f"run_sim.py: {url} has sha256 {digest}, expected {sha256}")


def git_head(target):
    done = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=target, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def checkout(name, repo):
    """Shallow checkout of one pinned commit."""
    url, commit = repo
    target = CACHE / name
    if not (target / ".git").exists():
        target.mkdir(parents=True, exist_ok=True)
        run(["git", "init", "-q"], cwd=target)
        run(["git", "remote", "add", "origin", url], cwd=target)
    if git_head(target) != commit:
        run(["git", "fetch", "-q", "--depth", "1", "origin", commit], cwd=target)
        run(["git", "checkout", "-q", "--detach", "FETCH_HEAD"], cwd=target)
    return target


def ensure_cache():
    for tool in ("git", "gcc"):
        if shutil.which(tool) is None:
            raise SystemExit(f"run_sim.py: `{tool}` is required")
    CACHE.mkdir(exist_ok=True)
    klipper = checkout("klipper", KLIPPER)
    ktc = checkout("klipper-toolchanger-easy", KTC_EASY)
    tarball = CACHE / "klipper-dict.tar.gz"
    download(DICTIONARIES[0], tarball, DICTIONARIES[1])
    if not (CACHE / "dict" / "stm32g0b1.dict").exists():
        with tarfile.open(tarball) as archive:
            archive.extractall(CACHE, filter="data")
    download(MAINSAIL_CFG[0], CACHE / "mainsail.cfg", MAINSAIL_CFG[1])

    # Klipper's own build of its C helper breaks on paths with spaces, so build it here.
    chelper = klipper / "klippy" / "chelper"
    if not (chelper / "c_helper.so").exists():
        sources = re.search(r"SOURCE_FILES = \[(.*?)\]", (chelper / "__init__.py").read_text(), re.S)
        files = re.findall(r"'([^']+)'", sources.group(1))
        run(["gcc", "-Wall", "-g", "-O2", "-shared", "-fPIC", "-flto", "-fwhole-program",
             "-fno-use-linker-plugin", "-o", "c_helper.so"] + files, cwd=chelper)

    extras = klipper / "klippy" / "extras"
    for module in list((ktc / "klipper" / "extras").glob("*.py")) + [HERE / "valkyrie_sim.py"]:
        shutil.copyfile(module, extras / module.name)

    python = CACHE / "venv" / "bin" / "python"
    if not python.exists():
        requirements = ["-r", klipper / "scripts" / "klippy-requirements.txt", "numpy"]
        if shutil.which("uv"):
            run(["uv", "venv", "--quiet", CACHE / "venv"])
            run(["uv", "pip", "install", "--quiet", "--python", python] + requirements)
        else:
            run([sys.executable, "-m", "venv", CACHE / "venv"])
            run([python, "-m", "pip", "install", "--quiet"] + requirements)
    return klipper, ktc, python


def lay_out(run_dir, ktc, scenario):
    """The config directory as it is on the Raspberry Pi, plus the simulation overlay."""
    shutil.rmtree(run_dir, ignore_errors=True)
    shutil.copytree(CONFIG, run_dir, ignore=shutil.ignore_patterns("host"))
    shutil.copyfile(CACHE / "mainsail.cfg", run_dir / "mainsail.cfg")
    readonly = run_dir / "toolchanger" / "readonly-configs"
    readonly.mkdir()
    for name in READONLY:
        shutil.copyfile(ktc / "examples" / "easy-additions" / name, readonly / Path(name).name)
    overlay = scenario["overlay"] + (f"\n[valkyrie_sim]\nmounted_tool: {scenario.get('mounted', 0)}\n"
                                     f"absent_tool: {scenario.get('absent', -1)}\nlog: sim_events.jsonl\n")
    (run_dir / "sim_overlay.cfg").write_text(overlay)
    with open(run_dir / "printer.cfg", "a") as printer_cfg:
        printer_cfg.write("\n[include sim_overlay.cfg]\n")
    (run_dir / "test.gcode").write_text("\n".join(scenario["gcode"]) + "\n")


def play(scenario, index, klipper, ktc, python):
    run_dir = CACHE / "run" / f"{index:02d}"
    lay_out(run_dir, ktc, scenario)
    cmd = [python, klipper / "klippy" / "klippy.py", "printer.cfg", "-i", "test.gcode", "-o", "mcu_output.bin", "-v"]
    for prefix, name in MCU_DICTS:
        cmd += ["-d", f"{prefix}{CACHE / 'dict' / name}"]
    done = subprocess.run([str(c) for c in cmd], cwd=run_dir, capture_output=True, text=True, timeout=600)
    (run_dir / "klippy.log").write_text(done.stdout + done.stderr)
    log = run_dir / "sim_events.jsonl"
    records = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    errors = [r["text"] for r in records if r["kind"] == "gcode" and r["text"].startswith("!!")]
    events = [(r["kind"], r["tool"]) for r in records if r["kind"] in ("pickup", "dropoff")]
    problems = []
    if not records:
        tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-6:])
        problems.append(f"Klipper did not start:\n{tail}")
    wanted = scenario.get("error")
    if wanted is None:
        if errors or done.returncode != 0:
            problems.append(f"unexpected error (exit {done.returncode}): {errors[:2]}")
    elif not any(wanted in e for e in errors):
        problems.append(f"expected an error containing {wanted!r}, got {errors[:2]} (exit {done.returncode})")
    if events != scenario["events"]:
        problems.append(f"dock events {events} != expected {scenario['events']}")
    return problems


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", action="store_true", help="keep 05_Tools/.cache/run/ for inspection")
    args = parser.parse_args()
    klipper, ktc, python = ensure_cache()
    failed = 0
    for index, scenario in enumerate(SCENARIOS, 1):
        problems = play(scenario, index, klipper, ktc, python)
        print(f"{'FAIL' if problems else 'PASS'}  {scenario['name']}")
        for problem in problems:
            print(f"      {problem}")
        failed += bool(problems)
    if not args.keep:
        shutil.rmtree(CACHE / "run", ignore_errors=True)
    print(f"klipper_sim: {len(SCENARIOS) - failed}/{len(SCENARIOS)} scenarios passed "
          f"(Klipper {KLIPPER[1][:7]}, klipper-toolchanger-easy {KTC_EASY[1][:7]})")
    sys.exit(1 if failed else 0)
