# TPMS receiver board (ESP32-S3 + CC1101 + LIS3DH)

The scripts are the source of truth. Everything they generate lives in `build/`, which is git-ignored.

## Tracked

- `scripts/design.py` – the circuit (parts, values, footprints, LCSC numbers, nets). Writes the schematic and BOM files.
- `scripts/gen.py` – KiCad 10 schematic writer. UUIDs are seeded, so output is byte-identical between runs.
- `scripts/symlib.py` – reads KiCad's symbol libraries.
- `scripts/check_jlc_bom.py` – checks every LCSC number in `build/jlc/BOM_JLC.csv` against the live JLC site.
- `footprints/TPMS_Board.pretty/` – hand-made footprints (not generated).

## Generated (`build/`, ignored)

KiCad project, schematic, ERC report, and `jlc/` (`BOM_JLC.csv`/`.xlsx`, `BOM_HAND_ASSEMBLY.csv`).

## Regenerate

    cd scripts && python3 design.py        # writes build/*
    python3 check_jlc_bom.py               # optional live JLC check

Requires KiCad 10 at `/Applications/KiCad/KiCad.app` (symbol libraries) and `openpyxl`.

## JLC assembly

- `BOM_JLC.*` – parts JLC assembles.
- `BOM_HAND_ASSEMBLY.csv` – J2, J3, J4 (through-hole), ordered separately and hand-soldered. The set is `HAND` in `design.py`.
