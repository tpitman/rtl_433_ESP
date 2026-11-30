# TPMS receiver board (ESP32-S3 + CC1101 + LIS3DH)

The scripts are the source of truth. Everything they generate lives in `build/`, which is git-ignored. The flow starts from no schematic and no board; nothing is edited by hand after the router.

## Build

    cd scripts && ./build_all.sh           # clean build, about 1 to 2 minutes
    ./build_all.sh --keep                  # keep an existing build/

`scripts/run.sh <task>` runs the same flow from any directory as one fixed command (tasks `verify`, `build`, `build-keep`, `fab`, `view`, `compare`, `netlen`, `rfzone`, `brief`, `zoom`, `pads`, `tracks`); add a task by editing that file. `compare` writes a side-by-side image of the newest `ordered_*` board and the current build to `compare/`; `netlen` prints routed length per net for the same pair; `rfzone` compares copper near the ESP32 antenna, nets near the CC1101 RF and crystal tracks, and the CC1101 supply routing; `brief` rebuilds and prints only failures (full log in `hardware/build_last.log`); `zoom X Y W H [layers]` renders one region at about 83 px per mm (board millimetres) to `build/zoom.svg.png`; `pads` lists pad coordinates around the CC1101 for hand routing.

Steps: router tools, clean `build/`, schematic + JLC BOM (`design.py`), netlist + ERC, board + routing (`pcb.py --route`), verification gate (`verify.py`), JLC outputs (`fab.py`).
`fab.py` only runs when the gate reports 0 FAIL. Router output is logged to `../scratch/run.log` (read the last "could not be routed" block when nets are left open).

Requirements: KiCad 10 at `/Applications/KiCad/KiCad.app` (its bundled Python runs `pcb.py` and `verify.py`), system `python3` with `openpyxl` (for `design.py`), and macOS arm64 for the downloaded router tools.
`setup_tools.sh` downloads Freerouting 2.5.0 and a Temurin JDK 25 into `scratch/tools/` (checksum-verified, nothing is installed system-wide).

## Files

- `scripts/design.py` - the circuit (parts, values, footprints, LCSC numbers, nets). Writes the schematic and the JLC BOM files. `HAND` lists the parts JLC does not place.
- `scripts/constraints.py` - every design requirement: power paths and widths, fixed bars/escapes/vias placed before routing, router limits, GND-return and RF-length limits, polarity table, JLC fabrication settings (`FAB`, `CPL_ROT`). Change a requirement here, not in the board.
- `scripts/pcb.py` - placement, RF chain, router setup, post-route vias, stackup and silk marks.
- `scripts/verify.py` - the gate: DRC at all severities, diode/LED polarity, connector direction at the board edge (`CONNECTOR_FACE`, `EDGE_CONNECTORS`), RF isolation (J2 footprint holds only the antenna feed, RF column, ESP32 antenna margin, CC1101 supply pin to capacitor distances and no copper joining supply pin groups 4/9/11 and 14/15 except through a capacitor or FB1, no foreign via within 1 mm of the crystal), power-path copper, GND return distances, antenna keepout and In1 plane, exposed-pad vias, RF net lengths.
- `scripts/fab.py` - JLC outputs (below).
- `scripts/release.py` - archives an approved order into `released/YYYY-MM-DD_HHMM/` (see below).
- `scripts/gen.py`, `scripts/symlib.py` - KiCad 10 schematic writer (seeded UUIDs, byte-identical output) and symbol library reader.
- `scripts/check_jlc_bom.py` - optional: checks every LCSC number in `build/jlc/BOM_JLC.csv` against the live JLC site.
- `scripts/view.sh` - renders the top copper and silk to `build/pcb.svg.png`.
- `footprints/TPMS_Board.pretty/` - hand-made footprints (not generated).
- `NOTES.md` - design decisions, findings and the to-do list. Read it first when picking this up.

## Ordering from JLCPCB (`build/fab/`)

- `TPMS_Board_gerbers.zip` - Gerbers, drill files, `.gbrjob` and `ORDER.txt`. Upload this for the PCB.
- `ORDER.txt` - every order-form setting. JLC reads the stackup only from the order form, so select impedance control with stackup `JLC04161H-7628`. The same stackup is in the board file, the `.gbrjob` and the bottom silk.
- `BOM_JLC.csv` / `.xlsx`, `CPL_JLC.csv` - assembly files. `BOM_HAND_ASSEMBLY.csv` - J2, J3, J4, J5, hand soldered after assembly.
- `TPMS_Board_layers.pdf`, `TPMS_Board_schematic.pdf` - review only.

At "Confirm Parts Placement" check every polarised part in JLC's 3D view. Part rotations and positions that JLC's models need corrected are in `CPL_ROT` and `CPL_SHIFT` in `constraints.py`; every rebuild keeps them.

Once an order is approved, run `python3 scripts/release.py "JLC order number"`. It re-checks the board with `verify.py` (and refuses if the scripts changed after the board was built), then copies the uploaded files, the KiCad board and schematic, and a `MANIFEST.txt` into `released/YYYY-MM-DD_HHMM/`. Commit that folder with your git tool; `--dry-run` shows what it would do. Later builds warn when the placement differs from the newest release.
The RF traces assume the 0.2104 mm prepreg of that stackup (0.38 mm is about 47 ohm).

## SYN480R datasheet (English copy)

`scripts/run.sh pdftr` writes `datasheets/SYN480R_DataSheet_EN.pdf` from the Chinese datasheet in `TPMS/SYN480R/` (outside this repo, read only). It keeps the original pages, images, table fills and colours and replaces only the Chinese text, using the English text in `scripts/pdftr_text.py` (`pdftr.py`, needs PyMuPDF). `run.sh pdftr-dump` lists the Chinese lines and `run.sh pdftr-png` renders original and English pages to `scratch/pdftr/` for a visual check. The source "%" signs on page 6 are tiny images; they were read as "60%" humidity.

## Reviewing the board by image

    kicad-cli pcb export svg --layers "F.Cu,Edge.Cuts" --mode-single --exclude-drawing-sheet --page-size-mode 2 -o x.svg build/TPMS_Board.kicad_pcb
    qlmanage -t -s 8000 -o . x.svg        # about 100 px per mm, board origin at the top-left corner

Crop to regions of about 20 mm before viewing. Images show geometry only; nets and polarity are checked by `verify.py` and ERC.
