# Valkyrie-4

Build package for a Voron 2.4 R2 (300 mm bed, "Vorlong +100y" frame) with a 4-tool StealthChanger.
Nothing is built yet.

- [README_BUILD_GUIDE.md](README_BUILD_GUIDE.md) — contents, the machine in numbers, build order.
- [PREMORTEM.md](PREMORTEM.md) — independent premortem of 2026-12-04: findings, fixes, owner actions.
- `python 05_Tools/gate.py` — checks the printed parts, the layout, the BOM, the Klipper configuration
  and the documents against the purchased hardware and each other (`--klipper` also runs the
  configuration in real Klipper).
