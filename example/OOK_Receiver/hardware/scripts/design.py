import os, json, re, csv
import gen
from gen import Sch

s = Sch()

# Parts that JLC does not assemble (hand-soldered through-hole connectors)
HAND = {"J2", "J3", "J4", "J5"}

# (prefix, package, clean value) -> LCSC, Basic/Preferred parts
LCSC = {}
for pk, vals in {
    "R0603": {"1k": "C21190", "1.8k": "C4177", "3.6k": "C22980", "5.1k": "C23186", "10k": "C25804", "22k": "C31850",
              "56k": "C23206", "1M": "C22935", "68k": "C23231", "100k": "C25803", "200k": "C25811", "220k": "C22961"},
    "R0402": {"56k": "C25796"},
    "C0603": {"100nF": "C14663", "100nF 50V": "C14663", "1uF": "C15849", "22pF": "C1653", "4.7nF": "C53987"},
    "C0402": {"10nF": "C15195", "220pF": "C1530", "22pF C0G": "C1555", "3.3pF C0G": "C1565", "4.7pF C0G": "C1569"},
    "C0805": {"10uF": "C15850", "22uF 10V": "C45783", "4.7uF": "C1779"},
    "C1206": {"4.7uF 50V": "C29823"},
    "L0402": {"10nH": "C27147", "15nH": "C27143"},
}.items():
    for v, c in vals.items():
        LCSC[(pk, v)] = c

def clean(v):
    return re.sub(r" \(.*\)", "", v).replace(" 1%", "").strip()

def lookup(ref, value, fp):
    m = re.search(r"_(\d{4})_", fp)
    if not m or ref[0] not in "RCL" or ref.startswith(("LED", "L1", "FB")):
        return ""
    key = (ref[0] + m.group(1), clean(value))
    assert key in LCSC, "no LCSC for %s %s" % (ref, key)
    return LCSC[key]

_sym = s.sym
def _wrapped(lib, name, ref, value, x, y, fp="", lcsc="", **kw):
    return _sym(lib, name, ref, value, x, y, fp, lcsc or lookup(ref, value, fp), **kw)
s.sym = _wrapped
R6, C6, C8, C12 = ("Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0603_1608Metric",
                   "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_1206_3216Metric")
R4, C4 = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric"

class Flow:
    def __init__(self, x, y, dx=25.4, dy=22.86, cols=8):
        self.x0, self.y0, self.dx, self.dy, self.cols, self.n = x, y, dx, dy, cols, 0
    def pos(self):
        c, r = self.n % self.cols, self.n // self.cols
        self.n += 1
        return self.x0 + c * self.dx, self.y0 + r * self.dy

def two(flow, lib, name, ref, val, a, b, fp="", lcsc=""):
    x, y = flow.pos()
    s.sym(lib, name, ref, val, x, y, fp=fp, lcsc=lcsc, nets={"1": a, "2": b})

def R(fl, ref, val, a, b, fp=R6): two(fl, "Device", "R", ref, val, a, b, fp)
def C(fl, ref, val, a, b, fp=C6): two(fl, "Device", "C", ref, val, a, b, fp)

def title(x, y, t, sub=""):
    s.text(x, y, t, 3.81)
    if sub:
        s.text(x, y + 5.08, sub, 1.78)

# ------------------------------------------------------------------ 12 V INPUT
title(30, 30, "1. 12 V VEHICLE INPUT + PROTECTION", "J3 -> F1 PTC -> Q1 reverse-polarity P-FET -> D1 TVS -> VIN_PROT")
s.sym("Connector_Generic", "Conn_01x02", "J3", "Micro-Fit 12V_IN (right angle 43045-0200)", 40, 60, "Connector_Molex:Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal", "C122431", nets={"1": "VIN_RAW", "2": "GND"})
s.sym("Transistor_FET", "Q_PMOS_GDS", "Q1", "AOD409", 100, 60, "Package_TO_SOT_SMD:TO-252-3_TabPin2", "C36220", nets={"1": "Q1_G", "2": "VIN_FUSED", "3": "VIN_PROT"})
f1 = Flow(30, 90, cols=9)
two(f1, "Device", "Polyfuse", "F1", "SMD1812B110TF/33", "VIN_RAW", "VIN_FUSED", "Fuse:Fuse_1812_4532Metric", "C269134")
two(f1, "Device", "D_Zener", "D4", "BZT52C12 (gate clamp)", "VIN_PROT", "Q1_G", "Diode_SMD:D_SOD-123", "C19077410")
R(f1, "R3", "100k", "Q1_G", "GND")
two(f1, "Device", "D_Zener", "D1", "SMBJ24A", "VIN_PROT", "GND", "Diode_SMD:D_SMB", "C19077578")
C(f1, "C2", "4.7uF 50V", "VIN_PROT", "GND", C12)
C(f1, "C3", "4.7uF 50V", "VIN_PROT", "GND", C12)
C(f1, "C4", "100nF 50V", "VIN_PROT", "GND")
s.text(30, 145, "Q1 body diode blocks reverse polarity. R3 holds the gate low; D4 limits Vgs to 12 V. D1 sits after Q1 so a reversed supply never forward-biases it.", 1.78)

# ------------------------------------------------------------------ BUCK
title(30, 165, "2. 12 V -> 5 V BUCK (TPS54360B)", "fsw ~500 kHz, Vout = 0.8*(1+56k/10k) = 5.28 V. Compensation calculated from datasheet; verify on bench")
s.sym("Regulator_Switching", "TPS54360DDA", "U4", "TPS54360BDDAR", 80, 205, "Package_SO:Texas_HSOP-8-1EP_3.9x4.9mm_P1.27mm", "C524806",
      nets={"1": "BUCK_BOOT", "2": "VIN_PROT", "3": "VIN_PROT", "4": "BUCK_RT", "5": "BUCK_FB", "6": "BUCK_COMP", "7": "GND", "8": "BUCK_SW", "9": "GND"},
      label_dirs={"3": "L"})
f2 = Flow(130, 195, cols=7)
C(f2, "C5", "100nF", "BUCK_BOOT", "BUCK_SW")
two(f2, "Device", "L", "L1", "10uH YSPI0630A-100M", "BUCK_SW", "BUCK_5V", "TPMS_Board:L_YSPI0630A_7.1x6.6mm", "C497871")
two(f2, "Device", "D_Schottky", "D2", "SS210", "BUCK_SW", "GND", "Diode_SMD:D_SMA", "C14996")
R(f2, "R6", "200k (RT ~490kHz)", "BUCK_RT", "GND")
R(f2, "R7", "56k", "BUCK_5V", "BUCK_FB")
R(f2, "R8", "10k", "BUCK_FB", "GND")
R(f2, "R9", "22k", "BUCK_COMP", "BUCK_COMP2")
C(f2, "C6", "4.7nF", "BUCK_COMP2", "GND")
C(f2, "C37", "22pF", "BUCK_COMP", "GND")
C(f2, "C7", "22uF 10V", "BUCK_5V", "GND", C8)
C(f2, "C8", "22uF 10V", "BUCK_5V", "GND", C8)

# ------------------------------------------------------------------ USB + 5V OR
title(30, 270, "3. USB-C + 5 V SOURCE OR-ING", "USB VBUS and the 12 V buck are diode-ORed onto VIN_CHG (charger input)")
s.sym("Connector", "USB_C_Receptacle_USB2.0_16P", "J1", "TYPE-C-31-M-12", 60, 320, "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", "C165948",
      nets={"A1": "GND", "A4": "VBUS", "A5": "CC1", "A6": "USB_DP_C", "B6": "USB_DP_C", "A7": "USB_DN_C", "B7": "USB_DN_C", "B5": "CC2", "SH": "GND", "A8": "NC", "B8": "NC"})
s.sym("Power_Protection", "USBLC6-2SC6", "U6", "USBLC6-2SC6", 140, 320, "Package_TO_SOT_SMD:SOT-23-6", "C7519",
      nets={"1": "USB_DP_C", "6": "USB_DP", "3": "USB_DN_C", "4": "USB_DN", "2": "GND", "5": "VBUS"})
f3 = Flow(30, 360, cols=9)
R(f3, "R10", "5.1k", "CC1", "GND")
R(f3, "R11", "5.1k", "CC2", "GND")
C(f3, "C9", "4.7uF", "VBUS", "GND", C8)
two(f3, "Device", "D_Schottky", "D5", "SS210 (buck OR)", "VIN_CHG", "BUCK_5V", "Diode_SMD:D_SMA", "C14996")
two(f3, "Device", "D_Schottky", "D6", "SS34 (USB OR, low Vf)", "VIN_CHG", "VBUS", "Diode_SMD:D_SMA", "C8678")
two(f3, "Device", "D_TVS", "D3", "P6SMB6.8CA", "VIN_CHG", "GND", "Diode_SMD:D_SMB", "C78395")
C(f3, "C10", "10uF", "VIN_CHG", "GND", C8)

# ------------------------------------------------------------------ CHARGER
title(260, 30, "4. LiPo CHARGER / POWER-PATH (BQ24072)", "ILIM mode (EN2=1,EN1=0): input limit 1610/3.6k = 0.45 A (USB-safe). ISET 890/1.8k = 0.49 A. TMR ~5.9 h. No NTC: TS to GND via 10k")
s.sym("Battery_Management", "BQ24072RGT", "U3", "BQ24072RGTR", 310, 75, "Package_DFN_QFN:VQFN-16-1EP_3x3mm_P0.5mm_EP1.6x1.6mm", "C140288",
      nets={"1": "BQ_TS", "2": "VBAT", "3": "VBAT", "4": "CHG_CE", "5": "SYS", "6": "GND", "7": "PGOOD_N", "8": "GND", "9": "CHG_N", "10": "SYS", "11": "SYS", "17": "GND",
            "12": "BQ_ILIM", "13": "VIN_CHG", "14": "BQ_TMR", "15": "GND", "16": "BQ_ISET"})
f4 = Flow(370, 45, cols=6)
R(f4, "R12", "10k (TS, no NTC)", "BQ_TS", "GND")
R(f4, "R13", "3.6k (ILIM)", "BQ_ILIM", "GND")
R(f4, "R14", "1.8k (ISET)", "BQ_ISET", "GND")
R(f4, "R15", "68k (TMR)", "BQ_TMR", "GND")
R(f4, "R16", "100k (CE pulldown)", "CHG_CE", "GND")
R(f4, "R17", "100k", "+3V3", "CHG_N")
R(f4, "R28", "1k (CHG LED)", "+3V3", "LED3_A")
two(f4, "Device", "LED", "LED3", "Yellow 0805 CHG", "CHG_N", "LED3_A", "LED_SMD:LED_0805_2012Metric", "C2296")
R(f4, "R18", "100k", "PGOOD_N", "+3V3")
C(f4, "C11", "10uF", "SYS", "GND", C8)
C(f4, "C12", "4.7uF", "VBAT", "GND", C8)
C(f4, "C13", "1uF", "VIN_CHG", "GND")

title(260, 125, "5. BATTERY (J4) + REVERSE PROTECTION + SENSE")
s.sym("Connector_Generic", "Conn_01x02", "J4", "PH2.0 LiPo (1=+, 2=-)", 270, 160, "Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal", "C173752", nets={"1": "BATT_RAW", "2": "GND"})
s.sym("Transistor_FET", "AO3401A", "Q2", "AO3401A", 320, 160, "Package_TO_SOT_SMD:SOT-23", "C15127", nets={"1": "GND", "3": "BATT_RAW", "2": "VBAT"})
f5 = Flow(360, 150, cols=6)
s.sym("Transistor_FET", "AO3401A", "Q4", "AO3401A (sense gate)", 320, 185, "Package_TO_SOT_SMD:SOT-23", "C15127", nets={"1": "SW_G", "2": "VBAT", "3": "VBAT_DIV"})
R(f5, "R19", "220k", "VBAT_DIV", "VBAT_SENSE")
R(f5, "R20", "220k", "VBAT_SENSE", "GND")
C(f5, "C14", "100nF", "VBAT_SENSE", "GND")

# ------------------------------------------------------------------ LDO
title(260, 195, "6. 3.3 V LDO (RT9080-33)", "Fed from SYS (charger output) so the board runs from USB / 12 V / battery")
s.sym("Regulator_Linear", "AP2112K-3.3", "U5", "RT9080-33GJ5", 310, 230, "Package_TO_SOT_SMD:SOT-23-5", "C20617299", nets={"1": "SYS_SW", "2": "GND", "3": "SYS_SW", "5": "+3V3"})
s.text(260, 205, "J5 = external ON switch (closed = ON). Q3 cuts SYS to the LDO; Q4 gates the VBAT divider; Q5 clamps +3V3 to GND when OFF so USB D+/D- cannot backfeed the ESP32. Charging stays active (charger is upstream of Q3).", 1.78)
s.sym("Connector_Generic", "Conn_01x02", "J5", "PH2.0 ON switch (closed = ON)", 270, 250, "Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal", "C173752", nets={"1": "SW_J", "2": "GND"})
s.sym("Transistor_FET", "AO3401A", "Q3", "AO3401A (load switch)", 320, 250, "Package_TO_SOT_SMD:SOT-23", "C15127", nets={"1": "SW_G", "2": "SYS", "3": "SYS_SW"})
s.sym("Transistor_FET", "2N7002", "Q5", "2N7002 (+3V3 clamp)", 345, 250, "Package_TO_SOT_SMD:SOT-23", "C8545", nets={"1": "SW_G", "2": "GND", "3": "PD_D"})
f6 = Flow(360, 215, cols=6)
C(f6, "C15", "1uF", "SYS_SW", "GND")
R(f6, "R25", "1M", "SYS", "SW_G")
R(f6, "R26", "100k", "SW_J", "SW_G")
C(f6, "C40", "100nF", "SW_G", "SYS")
R(f6, "R27", "1k", "+3V3", "PD_D")
C(f6, "C16", "4.7uF", "+3V3", "GND", C8)

# ------------------------------------------------------------------ ESP32
title(500, 30, "7. ESP32-S3-WROOM-1-N8 (BLE only, no PSRAM)", "Keep antenna keep-out clear of copper / ground at the board edge")
esp = {"1": "GND", "40": "GND", "41": "GND", "2": "+3V3", "3": "ESP_EN", "27": "ESP_BOOT",
       "18": "CC_CS", "19": "SPI_MOSI", "20": "SPI_SCK", "21": "SPI_MISO", "17": "LIS_CS",
       "4": "CC_GDO0", "6": "CC_GDO2", "5": "LIS_INT1", "39": "VBAT_SENSE",
       "7": "CHG_CE", "12": "CHG_N", "8": "PGOOD_N", "9": "LED1", "10": "LED2",
       "13": "USB_DN", "14": "USB_DP", "36": "UART_RX0", "37": "UART_TX0"}
for u in ["38", "11", "15", "16", "22", "23", "24", "25", "26", "28", "29", "30", "31", "32", "33", "34", "35"]:
    esp[u] = "NC"
s.sym("RF_Module", "ESP32-S3-WROOM-1", "U7", "ESP32-S3-WROOM-1-N8", 550, 100, "RF_Module:ESP32-S3-WROOM-1", "C2913198", nets=esp)
f7 = Flow(600, 50, cols=5)
C(f7, "C17", "10uF", "+3V3", "GND", C8)
C(f7, "C18", "100nF", "+3V3", "GND")
R(f7, "R21", "10k (EN pull-up)", "+3V3", "ESP_EN")
C(f7, "C19", "1uF (EN RC)", "ESP_EN", "GND")
x, y = f7.pos()
s.sym("Switch", "SW_Push", "SW1", "RESET", x, y, "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", "C318884", nets={"1": "ESP_EN", "2": "GND"})
x, y = f7.pos()
s.sym("Switch", "SW_Push", "SW2", "BOOT", x, y, "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", "C318884", nets={"1": "ESP_BOOT", "2": "GND"})
R(f7, "R22", "1k", "LED1", "LED1_A")
two(f7, "Device", "LED", "LED1", "Yellow 0805", "GND", "LED1_A", "LED_SMD:LED_0805_2012Metric", "C2296")
R(f7, "R23", "1k", "LED2", "LED2_A")
two(f7, "Device", "LED", "LED2", "Green 0805", "GND", "LED2_A", "LED_SMD:LED_0805_2012Metric", "C2297")
f7b = Flow(500, 193, cols=5)
for i, (n, net) in enumerate([("TX0", "UART_TX0"), ("RX0", "UART_RX0"), ("GND", "GND"), ("IO0", "ESP_BOOT"), ("EN", "ESP_EN")]):
    x, y = f7b.pos()
    s.sym("Connector", "TestPoint", "TP%d" % (i + 1), n, x, y, "TestPoint:TestPoint_Pad_D1.0mm", "", nets={"1": net})
s.text(500, 185, "UART0 test pads TX0/RX0/GND (+IO0, EN) for boot logs / external programmer. USB: GPIO19 (D-) / GPIO20 (D+) native USB for flashing + console. No UART header.", 1.78)

# ------------------------------------------------------------------ LIS3DH
title(500, 205, "8. LIS3DH ACCELEROMETER (SPI)", "Shares the SPI bus with the CC1101")
s.sym("Sensor_Motion", "LIS3DH", "U2", "LIS3DHTR", 550, 250, "Package_LGA:LGA-16_3x3mm_P0.5mm_LayoutBorder3x5y", "C15134",
      nets={"1": "+3V3", "14": "+3V3", "5": "GND", "10": "GND", "12": "GND", "4": "SPI_SCK", "6": "SPI_MOSI", "7": "SPI_MISO",
            "8": "LIS_CS", "11": "LIS_INT1", "9": "NC", "13": "NC", "15": "NC", "16": "NC"})
f8 = Flow(600, 235, cols=4)
C(f8, "C20", "100nF", "+3V3", "GND")
C(f8, "C21", "100nF", "+3V3", "GND")

# ------------------------------------------------------------------ CC1101
title(720, 30, "9. CC1101 433.92 MHz RECEIVER", "TI CC1101EM 434 MHz reference network (swrr046a). RX only - firmware must never transmit.")
s.sym("custom", "CC1101", "U1", "CC1101RGPR", 780, 100, "Package_DFN_QFN:QFN-20-1EP_4x4mm_P0.5mm_EP2.6x2.6mm", "C29953",
      nets={"1": "SPI_SCK", "20": "SPI_MOSI", "2": "SPI_MISO", "7": "CC_CS", "6": "CC_GDO0", "3": "CC_GDO2",
            "8": "XO1", "10": "XO2", "12": "RF_P", "13": "RF_N", "17": "CC_RBIAS",
            "4": "+3V3_CC", "18": "+3V3_CC", "9": "+3V3_CC", "11": "+3V3_CC", "14": "+3V3_CC", "15": "+3V3_CC",
            "5": "CC_DCOUPL", "16": "GND", "19": "GND", "21": "GND"})
f9 = Flow(720, 150, dx=22, cols=7)
R(f9, "R24", "56k 1%", "CC_RBIAS", "GND", R4)
C(f9, "C22", "100nF", "CC_DCOUPL", "GND")
C(f9, "C23", "100nF", "+3V3_CC", "GND")
C(f9, "C24", "10nF", "+3V3_CC", "GND", C4)
C(f9, "C25", "10nF", "+3V3_CC", "GND", C4)
C(f9, "C26", "220pF", "+3V3_CC", "GND", C4)
C(f9, "C27", "220pF", "+3V3_CC", "GND", C4)
C(f9, "C28", "220pF", "+3V3_CC", "GND", C4)
x, y = f9.pos()
s.sym("Device", "Crystal_GND24", "Y1", "26MHz", x + 5, y, "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", "C479205", nets={"1": "XO1", "3": "XO2", "2": "GND", "4": "GND"})
C(f9, "C29", "22pF C0G", "XO1", "GND", C4)
C(f9, "C30", "22pF C0G", "XO2", "GND", C4)

two(f9, "Device", "FerriteBead", "FB1", "600R@100MHz", "+3V3", "+3V3_CC", "Inductor_SMD:L_0603_1608Metric", "C1002")
C(f9, "C38", "1uF", "+3V3", "GND")

title(720, 225, "10. RF MATCHING + FILTER -> SMA (J2)")
f10 = Flow(720, 255, dx=24, cols=7)
two(f10, "Device", "L", "L2", "15nH", "RF_P", "RF_L2m", "Inductor_SMD:L_0402_1005Metric")
two(f10, "Device", "L", "L6", "10nH", "RF_L2m", "RF_L2", "Inductor_SMD:L_0402_1005Metric")
C(f10, "C31", "220pF", "RF_L2", "GND", C4)
C(f10, "C32", "3.3pF C0G", "RF_P", "RF_X", C4)
two(f10, "Device", "L", "L3", "15nH", "RF_N", "RF_L3m", "Inductor_SMD:L_0402_1005Metric")
two(f10, "Device", "L", "L7", "10nH", "RF_L3m", "RF_X", "Inductor_SMD:L_0402_1005Metric")
C(f10, "C33", "3.3pF C0G", "RF_N", "GND", C4)
two(f10, "Device", "L", "L4", "10nH", "RF_X", "RF_L4m", "Inductor_SMD:L_0402_1005Metric")
two(f10, "Device", "L", "L8", "10nH", "RF_L4m", "RF_Y", "Inductor_SMD:L_0402_1005Metric")
C(f10, "C34", "4.7pF C0G", "RF_Y", "GND", C4)
C(f10, "C39", "3.3pF C0G", "RF_Y", "GND", C4)
two(f10, "Device", "L", "L5", "15nH", "RF_Y", "RF_L5m", "Inductor_SMD:L_0402_1005Metric")
two(f10, "Device", "L", "L9", "10nH", "RF_L5m", "RF_Z", "Inductor_SMD:L_0402_1005Metric")
C(f10, "C35", "4.7pF C0G", "RF_Z", "GND", C4)
C(f10, "C36", "220pF", "RF_Z", "ANT", C4)
s.sym("Connector", "Conn_Coaxial", "J2", "SMA vertical BWSMA-KE-Z001", 790, 330, "TPMS_Board:SMA_BWSMA-KE-Z001_Vertical", "C496549", nets={"1": "ANT", "2": "GND"})
s.text(720, 350, "L2/C31 is the TI balun shunt to AC ground (C124/L121 in TI design); no DC feed - the CC1101 biases RF_P/RF_N internally. TI 433 MHz BOM values approximated with Basic/Preferred parts (series L pairs, parallel C pair); re-tune with a VNA after layout.", 1.78)

# ------------------------------------------------------------------ power flags
fl = Flow(30, 520, cols=10)
for i, n in enumerate(("GND", "VBUS", "VIN_RAW", "VIN_PROT", "BUCK_5V", "VIN_CHG", "BATT_RAW", "+3V3_CC", "SYS_SW")):
    x, y = fl.pos()
    s.sym("power", "PWR_FLAG", "#FLG%d" % i, "PWR_FLAG", x, y, nets={"1": n})
s.text(30, 510, "Power flags (ERC only)", 1.78)

os.makedirs(gen.OUT, exist_ok=True)
s.write(os.path.join(gen.OUT, "TPMS_Board.kicad_sch"), "TPMS CC1101 / LIS3DH / ESP32-S3 Receiver")
open(os.path.join(gen.OUT, "fp-lib-table"), "w").write(
    '(fp_lib_table\n  (version 7)\n  (lib (name "TPMS_Board")(type "KiCad")(uri "${KIPRJMOD}/../footprints/TPMS_Board.pretty")(options "")(descr "Project footprints"))\n)\n')
pro = os.path.join(gen.OUT, "TPMS_Board.kicad_pro")
if not os.path.exists(pro):
    json.dump({"meta": {"filename": "TPMS_Board.kicad_pro", "version": 3}}, open(pro, "w"))
print("parts:", len(s.bom))

# ------------------------------------------------------------------ JLC BOM
def natkey(r):
    return (r[0], int(re.sub(r"\D", "", r) or 0))

def group(refs_ok):
    # One line per LCSC number: JLC's BOM tool leaves duplicate part numbers on separate lines unmatched with qty 0.
    g = {}
    for ref, val, fp, lcsc in s.bom:
        if not refs_ok(ref):
            continue
        assert lcsc or ref.startswith("TP"), "missing LCSC: " + ref
        if not lcsc:
            continue
        g.setdefault(lcsc, []).append((ref, clean(val), fp.split(":")[-1].replace("_Metric", "")))
    rows = []
    for lcsc, items in sorted(g.items()):
        fps = {i[2] for i in items}
        assert len(fps) == 1, "%s has several footprints: %s" % (lcsc, sorted(fps))
        vals = [i[1] for i in items]
        comment = sorted(set(vals), key=lambda v: (-vals.count(v), len(v), v))[0]   # most used value text, then the shortest
        rows.append([comment, ", ".join(sorted((i[0] for i in items), key=natkey)), fps.pop(), lcsc])
    return rows

JLC = os.path.join(gen.OUT, "jlc")
os.makedirs(JLC, exist_ok=True)
head = ["Comment", "Designator", "Footprint", "JLCPCB Part #(optional)"]
for name, ok in (("BOM_JLC", lambda r: r not in HAND), ("BOM_HAND_ASSEMBLY", lambda r: r in HAND)):
    rows = group(ok)
    with open(os.path.join(JLC, name + ".csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(head); w.writerows(rows)
    if name == "BOM_JLC":
        import openpyxl
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "JLCPCB_BOM"
        ws.append(head)
        for r in rows: ws.append(r)
        wb.save(os.path.join(JLC, name + ".xlsx"))
    print(name, len(rows), "lines,", sum(len(r[1].split(", ")) for r in rows), "parts")
