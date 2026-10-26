"""Design constraints shared by the router flow (pcb.py) and the checks (verify.py). Edit here, then rebuild."""

# Power paths: (net, from ref, to ref, nominal A, fault/limit A, what it feeds). Net names without the leading '/'.
POWER_PATHS = [
    ("VIN_RAW", "J3", "F1", 0.35, 1.10, "12 V in to polyfuse; fuse holds 1.1 A"),
    ("VIN_FUSED", "F1", "Q1", 0.35, 1.10, "polyfuse to reverse-protect FET"),
    ("VIN_PROT", "Q1", "U4", 0.35, 1.10, "reverse-protect FET to buck input"),
    ("BUCK_SW", "U4", "L1", 0.55, 0.80, "buck switch node, 0.75 A peak"),
    ("BUCK_5V", "L1", "D5", 0.50, 0.50, "buck output to OR diode"),
    ("VIN_CHG", "D5", "U3", 0.50, 0.50, "charger input, ILIM 0.45 A"),
    ("VIN_CHG", "D6", "U3", 0.50, 0.50, "charger input from USB"),
    ("VBUS", "J1", "D6", 0.50, 1.50, "USB-C VBUS"),
    ("SYS", "U3", "Q3", 0.35, 1.50, "charger output, system load"),
    ("SYS_SW", "Q3", "U5", 0.35, 0.60, "to the 3.3 V LDO"),
    ("VBAT", "U3", "Q2", 0.50, 1.00, "battery charge 0.49 A / discharge"),
    ("BATT_RAW", "Q2", "J4", 0.50, 1.00, "reverse-protect FET to battery connector"),
]
POWER_WIDTH = 0.30      # mm, router class width for POWER_PATHS nets. 0.40 mm leaves the USB-C VBUS pads unrouted.
POWER_LAYERS = ("F.Cu", "B.Cu")

# Copper assumptions for the checks (JLC default 4-layer)
T_OUTER, T_INNER = 35e-6, 17.5e-6

# Fabrication order (JLCPCB). Stackup values are from https://jlcpcb.com/impedance (4-layer, 1.6 mm, JLC04161H-7628); recheck there before an order.
# JLC reads the stackup only from the order form, so fab.py writes it into ORDER.txt, and pcb.py into the board file and the bottom silk.
FAB = {
    "layers": 4, "thickness": 1.6, "stackup": "JLC04161H-7628", "finish": "ENIG",   # ENIG for the 0.5 mm pitch QFN and LGA; HASL also works
    "outer_cu_oz": 1, "inner_cu_oz": 0.5, "impedance_ohm": 50, "rf_width_mm": 0.38,
    "prepreg": ("7628", 0.2104, 4.4), "core": (1.065, 4.6), "cu_outer": 0.035, "cu_inner": 0.0152, "mask": 0.01,
}
SILK_MIN = 1.0, 0.15    # JLC minimum silk text height and stroke width, mm

# CPL corrections for JLC, found by comparing JLC's placement viewer with our pads (2026-10-26). Add an entry only after the viewer shows a part wrong.
# CPL_ROT: footprint-name regex -> degrees added to KiCad's rotation. SOT-23 turned 180; the SOT-23-5/-6 and HSOP-8 bodies were a clockwise quarter turn off
# (270 assumes JLC counts positive rotation counter-clockwise; if the viewer then shows them 180 off, use 90).
CPL_ROT = {"^SOT-23$": 180, "^SOT-23-[56]$": 270, "HSOP-8": 270}
# CPL_SHIFT: footprint-name regex -> (dx, dy) mm in the board's x-right, y-down frame, rotation 0 parts only. JLC's origin for the ESP32-S3 module is the centre of its
# pad array, 3.77 mm below KiCad's footprint origin, so its placement point moves down by that much. J1: the viewer shows JLC's contact tails about 1.4 mm further toward
# the mating face than our pads (measured from pixels, +-0.3 mm), so its placement point moves 1.4 mm toward the board interior.
CPL_SHIFT = {"^ESP32-S3-WROOM-1$": (0.0, 3.77), "^USB_C_Receptacle_HRO_TYPE-C-31-M-12$": (0.0, -1.4)}
RISE_C = 10             # continuous rise allowed at the nominal current
RISE_FAULT_C = 40       # rise allowed at the fault/limit current, which is transient (PTC fuse, charger current limit)

# Parts whose GND pads get a fixed via next to them before routing (short return paths)
RF_GND_PARTS = {"C22", "C23", "C24", "Y1", "C29", "C30", "C26", "C11", "C12"}   # parts that get a GND via before routing (C26 CC1101 bypass, C11 SYS cap: post-route spots ran out)
GND_TIES = (("U1", ("16", "19"), "21"),)                                # CC1101 GND pins tied to its exposed pad

# Fixed bars joining adjacent same-net pads of fine-pitch parts before routing: (ref, pins, width mm).
# The power class is 0.30 mm but these pads are 0.26 mm tall, and the router would not join them.
PAD_BARS = [
    ("U3", ("10", "11"), 0.25),                                  # BQ24072 SYS output pins
    ("J1", ("A4", "B9"), 0.30), ("J1", ("A9", "B4"), 0.30),      # USB-C VBUS: A4 sits on B9 and A9 on B4 (same position), so each stacked pair gets a stub toward the board interior
]

# GND vias placed inside exposed pads before routing: ref -> (pad, offset mm of the corner vias, centre via too). The CC1101 datasheet (7.8) asks for several vias
# in the exposed die pad (the EM reference uses 5), and the BQ24072 is a linear charger that dissipates up to about 0.7 W through its pad. Vias are tented (board setup).
EP_VIAS = {"U1": ("21", 0.6, True)}

# Fixed fan-out for the interleaved USB-C data pads (row order D+ D- D+ D- at 0.5 mm pitch, so the two D+ pads cannot be joined on F.Cu):
# each pad gets a 0.15 mm stub straight toward the board interior ending in a via, D+ at one distance and D- at another so the vias stagger.
PAD_ESCAPES = [
    ("J1", ("B6", "A6"), 0.75),   # D+ vias 0.75 mm past the pad end
    ("J1", ("A7", "B7"), 1.65),   # D- vias 1.65 mm past the pad end
]

# Routing limits. DRC_CLEARANCE is the board rule; the router works to ROUTER_CLEARANCE for ordinary signals so its rounding cannot land under the rule
# (one BUCK_COMP track came out 1.9 um short). MIN_TRACK is our own floor, above the JLC 4-layer minimum of 0.09 mm; the router only goes below
# the 0.15-0.20 mm class width for a short pin exit between fine-pitch pads (USBLC6 U6 pad 1).
DRC_CLEARANCE = 0.15
ROUTER_CLEARANCE = 0.17
MIN_TRACK = 0.11

# Routing channels (x0, y0, x1, y1 in mm): placement keeps parts out of them. Add one only for a net the router was shown to lose.
# The CC1101 channel (CCESC) is set inline in pcb.py because it must follow R24's placement.
ROUTING_CHANNELS = {
    "SPIESC": (36.3, 9.0, 41.0, 29.5),     # SPI bus from the ESP32 pins down its right side to the LIS3DH
    "J1ESC": (38.0, 51.0, 42.0, 55.7),     # fan-out above the CC, D+ and D- pads only (x 38.1 to 41.9); the VBUS pads at x 37.55 and 42.45 keep their parts close
}

# Checks: GND pad to nearest GND via, mm. Pre-placing more fixed vias made routing worse, so these are verified, not forced.
POWER_GND_PARTS = {"D2", "C2", "C3", "C7", "C8", "D1", "C11", "C12"}   # buck loop, input and output caps, TVS
RF_PARTS = {"U1", "Y1", "C22", "C23", "C24", "C25", "C26", "C27", "C28", "C29", "C30", "C31", "C33", "C34", "C35", "C39"}
XTAL_PARTS = {"Y1", "C29", "C30"}                                        # 26 MHz crystal loop tolerates a longer return than the 433 MHz bypass caps
MAX_GND_VIA_DIST = {"RF": 2.2, "XTAL": 2.5, "POWER": 2.5, "ALL": 4.0}
RETURN_MATTERS = {"C", "U", "Y", "D", "Q", "J", "F", "L"}                # reference prefixes that are checked; R, LED, SW and TP carry DC or mA signals, so a longer GND return does not matter
ALLOWED_WARNINGS = {"silk_edge_clearance", "silk_over_copper", "silk_overlap", "via_dangling", "holes_co_located"}   # cosmetic or inherent to the footprints

# Longest routed length (mm) of each hand-routed RF net, about 10 % over the 2026-10-26 layout, so a placement change cannot stretch the matching network unnoticed.
# /RF_X is the long one: C32 and L7 sit either side of the L2/L6/C31 column and the trace runs under it.
RF_NET_MAX = {"RF_P": 6.4, "RF_N": 6.4, "RF_X": 16.5, "RF_Y": 7.0, "RF_Z": 4.2, "ANT": 9.0}

# Polarity: ref -> (anode net, cathode net). KiCad D_* and LED symbols and footprints have pin/pad 1 = cathode, 2 = anode.
# design.py's two(ref, ..., a, b) puts a on pin 1, so the cathode net comes FIRST in those calls. Bidirectional TVS (D3) is not listed.
DIODE_ORIENT = {
    "D1": ("GND", "VIN_PROT"),       # 24 V TVS clamps VIN_PROT to GND
    "D2": ("GND", "BUCK_SW"),        # buck catch diode
    "D4": ("Q1_G", "VIN_PROT"),      # gate clamp limits Vsg of Q1
    "D5": ("BUCK_5V", "VIN_CHG"),    # buck into the charger input
    "D6": ("VBUS", "VIN_CHG"),       # USB into the charger input
    "LED1": ("LED1_A", "GND"),
    "LED2": ("LED2_A", "GND"),
    "LED3": ("LED3_A", "CHG_N"),     # BQ24072 CHG pulls CHG_N low to light it
}
