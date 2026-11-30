"""English text for the SYN480R datasheet translation (used by pdftr.py).

SINGLES: one Chinese text line (whitespace ignored) -> English. A trailing ^[n] is drawn as a small superscript note marker.
REGIONS: (page, (x0, y0, x1, y1), paragraphs, first-line indent). Every text line centred inside the rectangle is replaced.
PAGE6:   page 6 is a plain bullet list that gets longer in English, so it is laid out again from the top.
"""

SINGLES = {
    # headers and footers (every page)
    "433/315无线接收芯片": "433/315 Wireless Receiver Chip",
    "第1/6页": "Page 1/6", "第2/6页": "Page 2/6", "第3/6页": "Page 3/6",
    "第4/6页": "Page 4/6", "第5/6页": "Page 5/6", "第6/6页": "Page 6/6",
    # headings
    "主要特性": "Main Features",
    "主要应用": "Main Applications",
    "芯片简介": "Chip Overview",
    "1、典型应用": "1. Typical Application",
    "2、管脚定义": "2. Pin Definitions",
    "3、电气特性": "3. Electrical Characteristics",
    "3.1工作条件": "3.1 Operating Conditions",
    "3.2极限参数": "3.2 Absolute Maximum Ratings",
    "3.3接收器规格": "3.3 Receiver Specifications",
    "3.4晶体振荡器规格": "3.4 Crystal Oscillator Specifications",
    "4、封装信息": "4. Package Information",
    # page 1 features and applications
    "频率范围：300MHz-440MHz": "Frequency range: 300MHz - 440MHz",
    "高接收灵敏度（2kbps,BER10E-2）": "High receive sensitivity (2kbps, BER 10E-2)",
    "低功耗": "Low power consumption",
    "超低启动时间：3ms，适用于低功耗要求产品": "Ultra-low start-up time: 3ms, suited to low-power products",
    "数据速率：≤10kbps": "Data rate: up to 10kbps",
    "宽工作电压：DC2.0V~5.0V": "Wide operating voltage: DC 2.0V~5.0V",
    "内建镜像抑制，抗干扰性能好": "Built-in image rejection, good interference immunity",
    "433接收带宽：±300KHz": "433 receive bandwidth: ±300KHz",
    "315接收带宽：±250KHz": "315 receive bandwidth: ±250KHz",
    "高ESD防护标准：±8KVHBM": "High ESD protection: ±8KV HBM",
    "可独立运行，无需外部MCU控制": "Runs standalone, no external MCU control needed",
    "无需寄存器配置": "No register configuration needed",
    "符合RoHS标准": "RoHS compliant",
    "SOP8封装": "SOP8 package",
    "低成本消费电子应用，如遥控风扇、遥控灯、遥控门、遥控玩具等": "Low-cost consumer electronics, such as remote-controlled fans, lights, doors and toys",
    "远距离钥匙进入系统（RKE）": "Long-range remote keyless entry (RKE) systems",
    "智慧家庭、楼宇监控自动化": "Smart home, building monitoring and automation",
    "工业检测及控制系统": "Industrial detection and control systems",
    "远距离RFID": "Long-range RFID",
    # page 2 component table and notes
    "标号": "Ref.",
    "说明": "Description",
    "数值": "Value",
    "单位": "Unit",
    "精度20ppm，负载电容20pF": "Accuracy 20ppm, load capacitance 20pF",
    "高频电感": "RF inductor",
    "注意：R1贴0R为关闭静噪功能。": "Note: fitting R1 as 0R turns the squelch function off.",
    "R1悬空为打开静噪功能。": "Leaving R1 open turns the squelch function on.",
    "静噪打开后，灵敏度衰减3db。": "With squelch on, sensitivity drops by 3dB.",
    # page 3 pin table
    "序号": "No.",
    "名称": "Name",
    "类型": "Type",
    "描述": "Description",
    "接地管脚": "Ground pin",
    "RF信号输入脚": "RF signal input pin",
    "电源管脚，DC2.0~5.5V": "Power supply pin, DC 2.0~5.5V",
    "悬空,省电容": "Not connected (leave floating), saves a capacitor",
    "解调数据信号输出": "Demodulated data signal output",
    "工作模式选择脚。关断模式：接电源；工作模式：接地": "Mode select. Shutdown: tie to VDD; operating: tie to GND",
    "静噪选择脚。使用静噪：使用电源或悬空；关闭静噪：接地": "Squelch select. Squelch on: VDD or open; off: GND",
    "外接晶振管脚": "External crystal pin",
    # tables 3.1 to 3.4 (shared column headings)
    "符号": "Symbol",
    "参数": "Parameter",
    "条件": "Condition",
    "最小": "Min",
    "典型": "Typ",
    "最大": "Max",
    "公称": "Nom",
    "尺寸": "Dim.",
    "电源电压": "Supply voltage",
    "工作温度": "Operating temp.",
    "电源电压[1]": "Supply voltage^[1]",
    "接口电压": "Interface voltage",
    "储藏温度": "Storage temp.",
    "焊接温度": "Soldering temp.",
    "持续最多30秒": "For up to 30 seconds",
    "ESD等级": "ESD rating^[2]",
    "人体模型（HBM）": "Human body model (HBM)",
    "工作频率范围": "Operating frequency range",
    "数据率": "Data rate",
    "工作电流": "Operating current",
    "休眠电流": "Standby current",
    "接收灵敏度": "Receiver sensitivity",
    "接收器带宽": "Receiver bandwidth",
    "中频频率": "IF frequency",
    "中频带宽": "IF bandwidth",
    "饱和输入电平": "Saturation input level",
    "晶体振荡器频率": "Crystal oscillator frequency",
    "接收器启动时间": "Receiver start-up time",
    "从VDD上电到接收": "From VDD power-up to receive",
    "SHUT启动时间": "SHUT start-up time",
    "从SHUT引脚拉低到接收": "From SHUT pin low to receive",
    "晶体频率": "Crystal frequency^[1]",
    "晶体频率精度": "Crystal freq. accuracy^[2]",
    "负载电容": "Load capacitance",
    "晶体等效电阻": "Crystal equiv. resistance",
    "晶体启动时间": "Crystal start-up time^[3]",
    # page 5 package drawing
    "注:1)为引出端识别标志区。": "Note: 1) marks the pin identification area.",
    "单位为：毫米": "Unit: millimetres",
}

INDENT = 21.0

# (page, round(y of the Chinese line)) -> maximum text width, for narrow cells without detectable borders
CAPS = {(5, 640): 31.0}

REGIONS = [
    (2, (56.6, 87.0, 540.0, 133.0), [
        "SYN480R is a highly integrated, low-power, single-chip ASK/OOK RF receiver. All high-frequency receive functions are "
        "integrated on the chip, so the most reliable reception is achieved with the fewest external components and the lowest cost. "
        "It is therefore a true single-chip receiver in the sense of \"wireless high-frequency modulated signal in, digital "
        "demodulated signal out\"."], INDENT),
    (2, (56.6, 133.5, 540.0, 192.0), [
        "SYN480R comes in an SOP8 package. The normal operating voltage range is 2.0~5.0V, the normal operating current is "
        "2.8-3.5mA and the start-up time is 3ms. The receive sensitivity can reach -110dBm, which makes it very suitable for "
        "devices with low-power requirements. All RF and IF tuning is done automatically on the chip, which removes manual "
        "tuning from development and production, lowers cost and speeds up time to market."], INDENT),
    (3, (116.0, 514.0, 183.0, 540.0), ["Supply voltage slew rate"], 0),
    (3, (78.0, 724.0, 528.0, 775.0), [
        "Notes:",
        "[1] Exceeding the maximum values of the absolute maximum ratings may permanently damage the device. "
        "Operate within these ratings to keep the equipment safe.",
        "[2] This chip has a very high ESD protection level, but still handle it at a properly ESD-protected workstation."], 0),
    (5, (69.0, 249.5, 536.0, 302.0), [
        "Notes:",
        "[1] An external reference clock can drive the REFOSC pin through a coupling capacitor; "
        "its peak-to-peak amplitude must be 0.3V to 0.7V.",
        "[2] For reference only; the acceptable crystal frequency error is limited by the receiver bandwidth "
        "and the transmitter's RF frequency deviation.",
        "[3] This parameter depends largely on the crystal chosen."], 0),
]

# (text, bullet, indent): heading entries have bullet None
PAGE6 = [
    ("5. Precautions", None, 0),
    ("Grounding: connect the metal bottom plate to ground with as many vias as possible to reduce parasitic inductance.", True, 0),
    ("Power bypass: for the device to work well, filter the supply lead with a 0.1\u00b5F capacitor placed close to the device.", True, 0),
    ("Power protection: in 5V applications the supply can easily reach the critical operating voltage of the chip. "
     "In that case, put a 47 ohm resistor in series with the RF supply pin to protect the chip.", True, 0),
    ("ESD damage: the device is electrostatic sensitive; take adequate anti-static measures during transport, assembly and testing.", True, 0),
    ("Before use, inspect the appearance. Solder only if the bottom, sides and surroundings of the circuit are bright. "
     "If oxidation appears, de-oxidise the circuit; soldering must be completed within 4 hours after the treatment.", True, 0),
    ("Once the packaging bag is opened, components that go through reflow or other high-temperature processes must meet the following:", True, 0),
    ("a) Complete within 12 hours, in a factory environment with temperature below 30\u00b0C and humidity below 60% RH.", False, 12),
    ("b) Dehumidify before use (recommended: bake at 125\u00b0C for 4 hours).", False, 12),
    ("The maximum soldering temperature of the product is 245\u00b0C; make sure the SMT process temperature does not exceed 245\u00b0C.", True, 0),
    ("The datasheet is subject to its release date and may be revised without further notice.", True, 0),
    ("6. Protection Precautions", None, 0),
    ("Products must be sealed in vacuum packaging and stored in a dry cabinet; at a temperature below 30\u00b0C and humidity below 60%, "
     "they keep for up to 12 months.", True, 0),
    ("After the package is opened, any unused product must be vacuum-sealed again and kept in a dry cabinet.", True, 0),
    ("Products past their shelf life must be dehumidified and de-oxidised before use.", True, 0),
]
