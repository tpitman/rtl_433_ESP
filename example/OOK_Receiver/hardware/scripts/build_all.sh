#!/bin/sh
# Rebuilds everything from the scripts: schematic, netlist, board, routing and the verification gate.
#   hardware/scripts/build_all.sh           clean build, stops on the first failure
#   hardware/scripts/build_all.sh --keep    keep an existing build/ (skips the clean step)
set -e
cd "$(dirname "$0")"
KICAD=/Applications/KiCad/KiCad.app/Contents
KPY=$KICAD/Frameworks/Python.framework/Versions/Current/bin/python3
CLI=$KICAD/MacOS/kicad-cli
BUILD=../build
LOG=../../scratch

echo "== 1/6 router tools"
./setup_tools.sh

if [ "$1" != "--keep" ]; then
  echo "== 2/6 clean build/"
  rm -rf "$BUILD"
fi
mkdir -p "$BUILD" "$LOG"

echo "== 3/6 schematic + JLC BOM (design.py)"
python3 design.py

echo "== 4/6 netlist + ERC"
"$CLI" sch export netlist --format kicadsexpr -o "$BUILD/net.net" "$BUILD/TPMS_Board.kicad_sch" > /dev/null 2>&1
"$CLI" sch erc --severity-error --exit-code-violations -o "$BUILD/erc.rpt" "$BUILD/TPMS_Board.kicad_sch" > /dev/null 2>&1

echo "== 5/6 board + routing (pcb.py --route)"
"$KPY" pcb.py --route > "$LOG/run.log" 2>&1 || { echo "pcb.py failed, see scratch/run.log"; exit 1; }
tail -1 "$LOG/run.log"

echo "== 6/6 verification (verify.py)"
"$KPY" verify.py 2>&1 | grep -vE "Debug:|stdpbase|swig"
