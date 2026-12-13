"""Unit definitions. Linear units: factor = how many base units in 1 unit."""
from __future__ import annotations

# Each category: (icon_name, base unit label, {unit: factor_to_base}) ; special ones handled below
CATEGORIES = {
    "Length": ("STRAIGHTEN", {
        "Millimetre (mm)": 0.001,
        "Centimetre (cm)": 0.01,
        "Metre (m)": 1.0,
        "Kilometre (km)": 1000.0,
        "Inch (in)": 0.0254,
        "Foot (ft)": 0.3048,
        "Yard (yd)": 0.9144,
        "Mile (mi)": 1609.344,
        "Nautical mile (nmi)": 1852.0,
        "Micrometre (µm)": 1e-6,
    }),
    "Area": ("SQUARE_FOOT", {
        "Square metre (m²)": 1.0,
        "Square foot (ft²)": 0.09290304,
        "Square yard / Gaj (yd²)": 0.83612736,
        "Square inch (in²)": 0.00064516,
        "Square centimetre (cm²)": 1e-4,
        "Square kilometre (km²)": 1e6,
        "Square mile (mi²)": 2589988.110336,
        "Acre": 4046.8564224,
        "Hectare (ha)": 10000.0,
        "Are": 100.0,
        "Cent (435.6 ft²)": 40.468564224,
        "Guntha (1089 ft²)": 101.17141056,
    }),
    "Volume": ("WATER_DROP", {
        "Millilitre (ml)": 0.001,
        "Litre (L)": 1.0,
        "Cubic metre (m³)": 1000.0,
        "Cubic centimetre (cc)": 0.001,
        "Teaspoon (US tsp)": 0.00492892159375,
        "Tablespoon (US tbsp)": 0.01478676478125,
        "Cup (US)": 0.2365882365,
        "Fluid ounce (US fl oz)": 0.0295735295625,
        "Pint (US)": 0.473176473,
        "Quart (US)": 0.946352946,
        "Gallon (US)": 3.785411784,
        "Gallon (UK)": 4.54609,
        "Cubic foot (ft³)": 28.316846592,
        "Cubic inch (in³)": 0.016387064,
        "Barrel (oil)": 158.987294928,
    }),
    "Weight": ("SCALE", {
        "Milligram (mg)": 1e-6,
        "Gram (g)": 0.001,
        "Kilogram (kg)": 1.0,
        "Quintal (100 kg)": 100.0,
        "Tonne (t)": 1000.0,
        "Ounce (oz)": 0.028349523125,
        "Pound (lb)": 0.45359237,
        "Stone (st)": 6.35029318,
        "Carat (ct)": 0.0002,
        "Tola (11.66 g)": 0.0116638038,
        "US ton (short)": 907.18474,
        "UK ton (long)": 1016.0469088,
    }),
    "Temperature": ("THERMOSTAT", {
        "Celsius (°C)": None,
        "Fahrenheit (°F)": None,
        "Kelvin (K)": None,
    }),
    "Speed": ("SPEED", {
        "Kilometre/hour (km/h)": 1 / 3.6,
        "Metre/second (m/s)": 1.0,
        "Mile/hour (mph)": 0.44704,
        "Knot (kn)": 1852 / 3600,
        "Foot/second (ft/s)": 0.3048,
    }),
    "Time": ("SCHEDULE", {
        "Second (s)": 1.0,
        "Minute (min)": 60.0,
        "Hour (h)": 3600.0,
        "Day": 86400.0,
        "Week": 604800.0,
        "Month (avg)": 2629800.0,
        "Year (365.25 d)": 31557600.0,
        "Millisecond (ms)": 0.001,
    }),
    "Data": ("SD_STORAGE", {
        "Bit (b)": 0.125,
        "Byte (B)": 1.0,
        "Kilobyte (KB)": 1024.0,
        "Megabyte (MB)": 1024.0 ** 2,
        "Gigabyte (GB)": 1024.0 ** 3,
        "Terabyte (TB)": 1024.0 ** 4,
        "Petabyte (PB)": 1024.0 ** 5,
        "Megabit (Mb)": 1e6 / 8,
        "Gigabit (Gb)": 1e9 / 8,
    }),
    "Fuel economy": ("LOCAL_GAS_STATION", {
        "Kilometre/litre (km/L)": None,
        "Litre/100 km (L/100km)": None,
        "Miles/gallon US (mpg)": None,
        "Miles/gallon UK (mpg)": None,
    }),
    "Pressure": ("COMPRESS", {
        "Pascal (Pa)": 1.0,
        "Kilopascal (kPa)": 1000.0,
        "Bar": 100000.0,
        "PSI (lb/in²)": 6894.757293168,
        "Atmosphere (atm)": 101325.0,
        "mmHg (torr)": 133.322387415,
        "kgf/cm²": 98066.5,
    }),
    "Energy": ("BOLT", {
        "Joule (J)": 1.0,
        "Kilojoule (kJ)": 1000.0,
        "Calorie (cal)": 4.184,
        "Kilocalorie (kcal)": 4184.0,
        "Watt-hour (Wh)": 3600.0,
        "Kilowatt-hour (kWh / unit)": 3.6e6,
        "BTU": 1055.05585262,
    }),
    "Power": ("POWER", {
        "Watt (W)": 1.0,
        "Kilowatt (kW)": 1000.0,
        "Horsepower (hp)": 745.69987158,
        "Metric HP (PS)": 735.49875,
        "Ton of refrigeration (AC ton)": 3516.8528420667,
        "BTU/hour": 0.29307107,
    }),
    "Angle": ("ARCHITECTURE", {
        "Degree (°)": 1.0,
        "Radian (rad)": 57.29577951308232,
        "Gradian (gon)": 0.9,
        "Arcminute (′)": 1 / 60,
        "Arcsecond (″)": 1 / 3600,
    }),
}

DEFAULT_PAIRS = {
    "Length": ("Kilometre (km)", "Mile (mi)"),
    "Area": ("Square foot (ft²)", "Square metre (m²)"),
    "Volume": ("Litre (L)", "Gallon (US)"),
    "Weight": ("Pound (lb)", "Kilogram (kg)"),
    "Temperature": ("Celsius (°C)", "Fahrenheit (°F)"),
    "Speed": ("Kilometre/hour (km/h)", "Mile/hour (mph)"),
    "Time": ("Hour (h)", "Minute (min)"),
    "Data": ("Gigabyte (GB)", "Megabyte (MB)"),
    "Fuel economy": ("Kilometre/litre (km/L)", "Litre/100 km (L/100km)"),
    "Pressure": ("PSI (lb/in²)", "Bar"),
    "Energy": ("Kilowatt-hour (kWh / unit)", "Kilocalorie (kcal)"),
    "Power": ("Horsepower (hp)", "Kilowatt (kW)"),
    "Angle": ("Degree (°)", "Radian (rad)"),
}


def _temp_to_c(v, u):
    if u.startswith("Celsius"):
        return v
    if u.startswith("Fahrenheit"):
        return (v - 32) * 5 / 9
    return v - 273.15


def _c_to_temp(c, u):
    if u.startswith("Celsius"):
        return c
    if u.startswith("Fahrenheit"):
        return c * 9 / 5 + 32
    return c + 273.15


_KMPL = {  # value in unit -> km/L
    "Kilometre/litre (km/L)": lambda v: v,
    "Litre/100 km (L/100km)": lambda v: 100 / v,
    "Miles/gallon US (mpg)": lambda v: v * 1.609344 / 3.785411784,
    "Miles/gallon UK (mpg)": lambda v: v * 1.609344 / 4.54609,
}
_FROM_KMPL = {
    "Kilometre/litre (km/L)": lambda k: k,
    "Litre/100 km (L/100km)": lambda k: 100 / k,
    "Miles/gallon US (mpg)": lambda k: k * 3.785411784 / 1.609344,
    "Miles/gallon UK (mpg)": lambda k: k * 4.54609 / 1.609344,
}


def convert(category: str, value: float, src: str, dst: str) -> float:
    if category == "Temperature":
        return _c_to_temp(_temp_to_c(value, src), dst)
    if category == "Fuel economy":
        if value == 0:
            raise ZeroDivisionError
        return _FROM_KMPL[dst](_KMPL[src](value))
    units = CATEGORIES[category][1]
    return value * units[src] / units[dst]
