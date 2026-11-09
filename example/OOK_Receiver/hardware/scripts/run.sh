#!/bin/sh
# Fixed task runner for the hardware scripts. Run: /bin/sh <this file> <task>
# Only the tasks listed below run; add a new task here, in version control, so it shows up in a diff.
#   verify      run verify.py (DRC, power paths, polarity, orientation) on build/TPMS_Board.kicad_pcb
#   build       clean build of everything (build_all.sh)
#   build-keep  build without cleaning build/ (build_all.sh --keep)
#   fab         write the JLC fabrication outputs (fab.py); the board must already pass verify
set -e
cd "$(dirname "$0")"
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3

case "$1" in
  verify)     "$KPY" verify.py ;;
  build)      /bin/sh build_all.sh ;;
  build-keep) /bin/sh build_all.sh --keep ;;
  fab)        python3 fab.py ;;
  *)          echo "usage: /bin/sh run.sh verify|build|build-keep|fab"; exit 2 ;;
esac
