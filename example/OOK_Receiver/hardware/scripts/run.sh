#!/bin/sh
# Fixed task runner for the hardware scripts. Run it directly: <this file> <task>
# Only the tasks listed below run; add a new task here, in version control, so it shows up in a diff.
#   verify      run verify.py (DRC, power paths, polarity, orientation) on build/TPMS_Board.kicad_pcb
#   build       clean build of everything (build_all.sh)
#   build-keep  build without cleaning build/ (build_all.sh --keep)
#   fab         write the JLC fabrication outputs (fab.py); the board must already pass verify
#   view        render the board to build/pcb.svg.png for visual review (view.sh)
#   compare     side-by-side image of the newest ordered_* board and the current build: hardware/compare/ordered_vs_new.png (compare.py)
#   netlen      routed length per net, newest ordered_* board against the current build (netlen.py)
#   rfzone      copper near the ESP32 antenna, nets near the CC1101 RF/crystal tracks, FB1 and the CC1101 supply path, ordered against current (rfzone.py)
#   brief       clean build, then print only the failures, the RF/connector check lines, RESULT and the DRC error list (no passing power-path lines)
#   zoom        zoomed render of a region of the current build: run.sh zoom X Y W H [layers] (mm from the board corner, layers e.g. F.Cu,In2.Cu,Edge.Cuts; default F.Cu,B.Cu,courtyards,silk,edge) -> hardware/build/zoom.svg.png (zoom.py)
#   pads        coordinates, size and net of every pad of U1 and the parts around it, for hand routing (pads.py)
#   tracks      tracks, vias and pads inside a window of the current build: run.sh tracks X0 Y0 X1 Y1 (mm), for hand routing (tracks.py)
#   stamps      modification times of the source scripts, build/ outputs, the KiCad files in hardware/ and the ordered_* boards, newest last, to see what changed since the last build
#   package     zip of the current build for an outside reviewer: KiCad project, schematic and board plus BOM and placement CSVs -> hardware/review/TPMS_review_package.zip (outside build/, so a rebuild keeps it)
set -e
cd "$(dirname "$0")"
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3

case "$1" in
  verify)     "$KPY" verify.py ;;
  build)      /bin/sh build_all.sh ;;
  build-keep) /bin/sh build_all.sh --keep ;;
  fab)        python3 fab.py ;;
  view)       /bin/sh view.sh ;;
  compare)    python3 compare.py ;;
  netlen)     "$KPY" netlen.py ;;
  rfzone)     "$KPY" rfzone.py ;;
  zoom)       python3 zoom.py "$2" "$3" "$4" "$5" "$6" ;;
  pads)       "$KPY" pads.py ;;
  tracks)     "$KPY" tracks.py "$2" "$3" "$4" "$5" ;;
  stamps)     ls -lTtr *.py *.sh ../build/TPMS_Board.kicad_pcb ../build/TPMS_Board.kicad_sch ../build/net.net ../build/fab ../*.kicad_* ../ordered_*/TPMS_Board.kicad_pcb ../ordered_*/TPMS_Board.kicad_sch 2>/dev/null || true ;;
  package)    mkdir -p ../review
              zip -j -FS ../review/TPMS_review_package.zip ../build/TPMS_Board.kicad_pro ../build/TPMS_Board.kicad_sch ../build/TPMS_Board.kicad_pcb ../build/fab/BOM_JLC.csv ../build/fab/BOM_HAND_ASSEMBLY.csv ../build/fab/CPL_JLC.csv ../build/fab/placement_raw.csv
              unzip -l ../review/TPMS_review_package.zip ;;
  brief)      /bin/sh build_all.sh > ../build_last.log 2>&1 || true
              grep -E "crystal: no signal via|FAIL|RESULT|supply pin|J2 footprint|RF column|ESP32 antenna margin|faces the|gate failed|fab outputs|WARN" ../build_last.log || true
              grep -E "^\[(clearance|courtyards_overlap|unconnected_items|shorting_items|solder_mask_bridge)" -A3 ../build/drc.rpt || true ;;
  *)          echo "usage: run.sh verify|build|build-keep|fab|view|compare|netlen|rfzone|brief|zoom X Y W H|pads|tracks X0 Y0 X1 Y1|stamps|package"; exit 2 ;;
esac
