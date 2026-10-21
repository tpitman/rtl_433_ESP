#!/bin/sh
# Renders the board's top copper/silk to build/pcb.png for visual review
B="$(dirname "$0")/../build"
K=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
$K pcb export svg --layers "${1:-F.Cu,B.Cu,F.Courtyard,F.Silkscreen,Edge.Cuts}" --mode-single --exclude-drawing-sheet --page-size-mode 2 -o "$B/pcb.svg" "$B/TPMS_Board.kicad_pcb" >/dev/null 2>&1
qlmanage -t -s 2200 -o "$B" "$B/pcb.svg" >/dev/null 2>&1
echo "$B/pcb.svg.png"
