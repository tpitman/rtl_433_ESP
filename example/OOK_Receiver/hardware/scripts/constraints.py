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
RISE_C = 10             # continuous rise allowed at the nominal current
RISE_FAULT_C = 40       # rise allowed at the fault/limit current, which is transient (PTC fuse, charger current limit)

# Parts whose GND pads get a fixed via next to them before routing (short return paths)
RF_GND_PARTS = {"C22", "C23", "C24", "Y1"}
GND_TIES = (("U1", ("16", "19"), "21"),)                                # CC1101 GND pins tied to its exposed pad

# Checks: GND pad to nearest GND via, mm. Pre-placing more fixed vias made routing worse, so these are verified, not forced.
POWER_GND_PARTS = {"D2", "C2", "C3", "C7", "C8", "D1", "C11", "C12"}   # buck loop, input and output caps, TVS
RF_PARTS = {"U1", "Y1", "C22", "C23", "C24", "C25", "C26", "C27", "C28", "C29", "C30", "C31", "C33", "C34", "C35", "C39"}
XTAL_PARTS = {"Y1", "C29", "C30"}                                        # 26 MHz crystal loop tolerates a longer return than the 433 MHz bypass caps
MAX_GND_VIA_DIST = {"RF": 2.0, "XTAL": 2.5, "POWER": 2.5, "ALL": 3.5}
RETURN_MATTERS = {"C", "U", "Y", "D", "Q", "J", "F", "L"}                # reference prefixes that are checked; R, LED, SW and TP carry DC or mA signals, so a longer GND return does not matter
ALLOWED_WARNINGS = {"silk_edge_clearance", "silk_over_copper", "silk_overlap", "via_dangling", "holes_co_located"}   # cosmetic or inherent to the footprints
