ORDERED COPY - DO NOT EDIT OR OVERWRITE

This is the exact board, schematic and fabrication output that was ordered from JLCPCB on 2026-10-26 at 15:18:36.
It is a copy of hardware/build/ as it was then (build files dated 2026-10-26 14:45 to 15:09; nothing was rebuilt between the fab outputs and the order).

Open in KiCad: TPMS_Board.kicad_pcb and TPMS_Board.kicad_sch (the board needs KiCad 10; it references KICAD10_3DMODEL_DIR).
Review PDFs: fab/TPMS_Board_schematic.pdf and fab/TPMS_Board_layers.pdf.
Uploaded files: fab/TPMS_Board_gerbers.zip, fab/BOM_JLC.csv (or .xlsx), fab/CPL_JLC.csv. Order settings: fab/ORDER.txt.

Known differences from what was actually built (not in these files):
- JLC engineers adjusted part placement during their review. That adjustment is only in JLC's system, not in fab/CPL_JLC.csv.
- hardware/scripts/design.py was changed after this order (2026-11-04: D6 changed from SS210 C14996 to SS34 C8678). A rebuild from the scripts does not reproduce this board, and the router result is not reproducible anyway.
- Known connector errors on this board: J4 and J5 (JST) face into the board instead of the edge. J2 to J5 are hand soldered.
