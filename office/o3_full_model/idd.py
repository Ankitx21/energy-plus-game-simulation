"""Write IDF objects by field NAME, using EnergyPlus's own dictionary (Energy+.idd) for the field order.

    idf_obj("HVACTemplate:Zone:VRF", zone_name="P1", template_vrf_system_name="VRF1")

Field names are the IDD names in lower case with non-letters as underscores. Unknown names raise an error,
so a typo can't silently land in the wrong field. Fields not given are left blank (EnergyPlus default).
"""
import re
from functools import lru_cache
from pathlib import Path

IDD = Path(r"C:\EnergyPlusV24-2-0\Energy+.idd")


def key(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


@lru_cache(maxsize=None)
def fields(obj_type):
    text = IDD.read_text(encoding="latin-1")
    m = re.search(rf"^{re.escape(obj_type)},\s*$", text, re.M)
    if not m:
        raise KeyError(obj_type)
    nxt = re.compile(r"^\S", re.M).search(text, m.end())          # next object starts at column 0
    body = text[m.end(): nxt.start() if nxt else len(text)]
    return [key(f) for f in re.findall(r"\\field\s+([^\n]+)", body)]


def options(obj_type, field):
    """Allowed keys, default, min and max of one field (for looking things up while writing the model)."""
    text = IDD.read_text(encoding="latin-1")
    m = re.search(rf"^{re.escape(obj_type)},\s*$", text, re.M)
    nxt = re.compile(r"^\S", re.M).search(text, m.end())
    out, cur = {}, None
    for line in text[m.end(): nxt.start()].splitlines():
        f = re.search(r"\\field\s+(.+)", line)
        if f:
            cur = key(f.group(1)) == field
        elif cur:
            t = re.match(r"\s*\\(key|default|minimum|maximum)\S*\s+(.+)", line)
            if t:
                out.setdefault(t.group(1), []).append(t.group(2).strip())
    return out


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)


def idf_obj(obj_type, **values):
    names = fields(obj_type)
    unknown = set(values) - set(names)
    if unknown:
        raise KeyError(f"{obj_type}: unknown fields {sorted(unknown)}")
    vals = [fmt(values.get(n)) for n in names]
    while vals and vals[-1] == "":
        vals.pop()
    return f"{obj_type},\n" + "".join(f"  {v},\n" for v in vals[:-1]) + f"  {vals[-1]};\n"


def plain(obj_type, *vals):
    """Positional writer for simple objects (vertices lists, schedules)."""
    vals = [fmt(v) for v in vals]
    return f"{obj_type},\n" + "".join(f"  {v},\n" for v in vals[:-1]) + f"  {vals[-1]};\n"


if __name__ == "__main__":
    for o in ["HVACTemplate:Thermostat", "HVACTemplate:Zone:VRF", "HVACTemplate:System:VRF", "HVACTemplate:Zone:PTAC",
              "HVACTemplate:Zone:FanCoil", "HVACTemplate:Zone:VAV", "HVACTemplate:System:VAV",
              "HVACTemplate:Plant:ChilledWaterLoop", "HVACTemplate:Plant:Chiller", "HVACTemplate:Plant:Tower",
              "Zone", "BuildingSurface:Detailed", "FenestrationSurface:Detailed", "Shading:Overhang", "People", "Lights",
              "ElectricEquipment", "ZoneInfiltration:DesignFlowRate", "Sizing:Parameters", "Building"]:
        print(o, len(fields(o)), "|", " ".join(fields(o))[:1500], "\n")
