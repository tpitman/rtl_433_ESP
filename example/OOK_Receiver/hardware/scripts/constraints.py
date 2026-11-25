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
RF_GND_PARTS = {"C22", "C23", "C24", "Y1", "C29", "C30", "C26", "C27", "C11", "C12"}   # parts that get a GND via before routing (C26 and C27 CC1101 bypass, C11 SYS cap: post-route spots ran out)
GND_TIES = (("U1", ("16", "19"), "21"),)                                # CC1101 GND pins tied to its exposed pad
# Direction (degrees, 0 = right, 90 = down, 270 = up) in which plan_pad_vias tries the GND via of a part first. C24 (beside CC1101 pin 4) goes up, because the via the planner chose
# below it (2026-11-09) sat directly above CC1101 pin 3 and cut the CC_GDO2 escape.
GND_VIA_PREF = {"C24": 270}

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

# x of the CC1101 block and the SMA J2 (board centre, as on the ordered board; the whole block, matching column and J2 move together, J2 stays on the bottom edge). 28.0 was tried
# on 2026-11-09 to make room for the buck inductor: it shuffled the charger-area parts, broke SW_G routing and left CC1101 pins 9 and 11 7 to 9 mm from a decoupling cap.
# Defined here because ROUTING_CHANNELS below shifts with it. The RF isolation constants further down use it too.
RFX = 26.0

# Routing channels (x0, y0, x1, y1 in mm): placement keeps parts out of them. Add one only for a net the router was shown to lose.
# The CC1101 channel (CCESC) is set inline in pcb.py because it must follow R24's placement.
ROUTING_CHANNELS = {
    "SPIESC": (36.3 + (RFX - 26.0), 9.0, 41.0 + (RFX - 26.0), 29.5),     # SPI bus from the ESP32 pins down its right side to the LIS3DH; shifted with the CC1101 block so FB1 (x RFX + 10) is not inside it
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

# Connector direction: footprint-name regex -> unit vector (dx, dy) of the mating face / wire entry at rotation 0, in the board's x-right, y-down frame.
# A footprint rotated by r degrees (KiCad: positive = counter-clockwise on screen) points at (dx*cos r + dy*sin r, -dx*sin r + dy*cos r): the +y face (0, 1)
# points right at r = 90, up at 180, left at 270; the -y face (0, -1) points down at r = 180. Checked against the footprint files and the 2026-10-26 board:
#   JST PH S2B-PH-K horizontal: pads at y = 0, body and wire entry run to y = +6.36 (the J4/J5 drill positions confirm the rotation sense).
#   Molex Micro-Fit 43045-0200 horizontal: pads at y = 0 and 3, body from y = +1.1 to -9.03, so the mating face is -y.
#   HRO TYPE-C-31-M-12: mating face +y at rotation 0 (J1 at rotation 0 sits flush with the bottom edge).
# Vertical parts (SMA J2, Micro-Fit 43045-0212) have no side face and are not listed.
CONNECTOR_FACE = {
    "^JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal$": (0, 1),
    "^Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal$": (0, -1),
    "^USB_C_Receptacle_HRO_TYPE-C-31-M-12$": (0, 1),
}
# Connectors whose face must point at a board edge, and which edge (the enclosure side the cable or plug enters from).
EDGE_CONNECTORS = {"J1": "bottom", "J3": "bottom", "J4": "right", "J5": "left"}
FACE_EDGE_TOL = 0.6     # mm: the face-side edge of the connector's courtyard must lie within this distance of the board edge

# Fixed link for a net the router would not complete: (ref, pad, bar pads, via offset below the pad, via offset right of the bar), mm. The BQ24072 SYS output has pin 5
# at the bottom-left of its QFN and pins 10/11 (joined by a PAD_BARS bar) on the right side; with the J3/J4/J5 changes the router left the two groups apart (2026-11-09).
# pcb.py adds a stub and via below the pad, a B.Cu run, and a via and stub right of the bar. The second via sits on the pad ends (0.46 mm) so the 1 mm corridor
# between U3 and the resistor column stays open for the ILIM and CHG pins; at 0.9 mm it blocked pin 12.
SYS_JUMPER = ("U3", "5", ("10", "11"), 0.9, 0.46)

# --- CC1101 receiver protection (2026-11-09). Reception is critical, so these are checked by verify.py (check_rf_isolation) and obeyed by the router (pcb.py route_keepouts).
# RFX (x of the CC1101 block and J2) is defined above, next to ROUTING_CHANNELS.
RF_COLUMN = (RFX - 5.0, 33.8, RFX + 5.5, 65.0)   # x0, y0, x1, y1: from below the CC1101 pins to the bottom edge. Left edge is 0.5 mm from the C32 pads (x 21.5)
RF_FEED_Y = 51.5        # mm: below this y the column is the antenna feed and J2: only the RF chain and GND, on ANY layer. Above it is the matching network
# Matching network section (y 33.8 to RF_FEED_Y): foreign nets may have NO top-layer copper, no inner-layer copper and no vias. Bottom-layer tracks are allowed only for the quiet DC
# nets below: the RF chain is over the solid In1 GND plane, so a bottom-layer track on the far side of that plane does not couple to it; vias through the plane would.
RF_COLUMN_BCU_OK = {"/BUCK_5V", "/VBAT", "/SYS_SW", "/SW_G", "/SW_J", "/VBAT_DIV", "/VBAT_SENSE", "+3V3", "/CHG_N", "/PGOOD_N", "/CHG_CE", "/LED1", "/LED2", "/LED1_A", "/LED2_A", "/LED3_A"}
RF_COLUMN_NETS = {"GND", "/ANT", "/RF_P", "/RF_N", "/RF_L2m", "/RF_L3m", "/RF_L2", "/RF_X", "/RF_L4m", "/RF_Y", "/RF_L5m", "/RF_Z"}
J2_CLEAR_NETS = {"/ANT"}   # inside J2's courtyard only the antenna feed, no GND vias, no other nets, on any layer
# Routed copper distance (mm) from each CC1101 supply pin (/+3V3_CC) to its nearest decoupling capacitor. Datasheet 7.8: as close as possible, power -> cap -> pin.
# The ordered board 2026-10-26 had 2.4, 5.8, 7.1, 5.6, 5.1, 4.5; the first rebuild had pins 9 and 11 at 10.5 and 12.5.
CC_SUPPLY_MAX = {"4": 3.0, "9": 6.0, "11": 7.5, "14": 6.0, "15": 5.5, "18": 6.5}   # pin 18 (DGUARD) was 4.5 on the ordered board; 6.0 accepted 2026-11-09, 6.5 after the supply feed rebuild, because it is the digital noise guard, not an RF supply pin
CC_FB_MAX = 10.0        # mm: the supply ferrite bead FB1 must stay within this distance of the CC1101
# Fixed supply trunk for CC1101 pins 9 and 11 (AVDD beside the crystal pins), which have no decoupling capacitor nearby: (via offset left of pin 9 in mm, via offset left of pin 11,
# F.Cu stub width, In2 trunk width). pcb.py cc_supply() runs a stub and via from each pin, a trunk on In2.Cu at the pin 9 via's x (45 degrees from pin 11's via up to that x),
# and a stub and via to C24 pad 1. Without it the router fed both pins from the far side of the chip on B.Cu (9 to 12 mm from a capacitor).
CC_TRUNK = (0.875, 0.6, 0.2, 0.25)
# Feed for that trunk from the supply side (2026-11-09): (via offset left of C23 pad 1, B.Cu run width). pcb.py cc_supply() runs a B.Cu track from the C24 pad 1 via to a via beside C23 pad 1
# (C23 is fed straight from FB1). Without it the router tied the trunk to pins 14/15 with a B.Cu link under RF pins 12 and 13, which breaks the datasheet's power -> capacitor -> pin
# rule (no direct link between neighbouring power pins).
CC_FEED = (1.0, 0.25)
# Fixed escape for CSn (U1 pin 7), which sits 0.25 mm from the crystal pad XOSC_Q1 (pin 8): (CS stub length, CS 45-degree run length, CS width, XO1 stub length, XO1 width), mm.
# The router ran both tracks side by side (0.20 mm gap, 2.4 mm closer than 1 mm). pcb.py cc_escape() sends CS up-left after the stub, XO1 straight left and then up-left to Y1 pad 1,
# so the gap is 0.33 mm at the pads and over 0.6 mm after 0.5 mm. The CS rest of the route is left to the router. CSn toggles on every SPI transfer (RSSI reads in rtl_433_ESP).
CC_CS_ESCAPE = (0.52, 0.7, 0.15, 1.075, 0.15)
# Fixed 45-degree link between the first two capacitors of the supply chain FB1 -> C28 -> C25 -> C26 -> C27 (pad 1 of each, ref pair). Without it the router fed C25..C27 and CC1101 pins
# 14/15 through the pin 11 trunk with a B.Cu link under RF pins 12/13 (second rebuild 2026-11-09). verify.py (check_rf_isolation) fails any copper path between supply pin groups
# {4, 9, 11}, {14, 15} and {18} that does not pass through a capacitor or FB1.
CC_CAP_LINK = ("C28", "C25")
CC_PIN_GROUPS = (("4", "9", "11"), ("14", "15"))   # pin 18 (DGUARD, right side, not a neighbour of these) is left out
# Crystal (Y1 and its caps): no via of another signal net closer than XTAL_VIA_CLEAR (edge to edge) to a track or pad of these nets. A CHG_N via sat 0.17 mm from the XOSC_Q2 track in the
# second rebuild 2026-11-09. A router keepout rectangle for this (XTAL_NO_VIA) pushed USB D+ across the RF matching network, so the router is not given one: verify.py checks the result.
XTAL_NETS = {"/XO1", "/XO2"}
XTAL_VIA_OK = {"/+3V3_CC"}   # the fixed supply trunk vias at CC1101 pins 9 and 11 sit 0.17 and 0.31 mm from the crystal pins by design (decoupled DC)
XTAL_VIA_CLEAR = 1.0
XTAL_NO_VIA = (RFX - 8.6, 28.6, RFX - 3.1, 34.4)
XTAL_KEEPOUT = False    # router rule area for XTAL_NO_VIA (off, see above)
# Margin around the ESP32 antenna keepout (x0, y0, x1, y1). These nets must have no copper there: digital signals near the module antenna.
ANT_MARGIN = (12.0, 0.0, 40.0, 9.0)
ANT_MARGIN_NO = ("/SPI_", "/CC_", "/USB_", "/UART_", "/ESP_", "/LIS_")
