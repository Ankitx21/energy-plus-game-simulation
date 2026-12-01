"""Run one office design through EnergyPlus and read the summary tables. Also the ECSBC compliance calculation.

    python office/o3_full_model/run.py            # quick demo: default design, proposed + 4 baselines
"""
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from model import WEATHER, baseline_designs, build_idf, default_design  # noqa: E402

ENERGYPLUS = Path(r"C:\EnergyPlusV24-2-0\energyplus.exe")
GJ_TO_KWH = 277.778
END_USES = ["Cooling", "Heating", "Interior Lighting", "Interior Equipment", "Fans", "Pumps", "Heat Rejection"]


class SimulationError(RuntimeError):
    pass


def run(design, outdir, keep=True, **build):
    """build: extra options for build_idf (only=, layout=). keep="none" deletes the run folder after reading it."""
    outdir = Path(outdir)
    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True)
    idf, meta = build_idf(design, **build)
    (outdir / "in.idf").write_text(idf, encoding="utf-8")
    (outdir / "design.json").write_text(json.dumps(design, indent=1), encoding="utf-8")
    t = time.time()
    # cwd=outdir: ExpandObjects writes temporary files in the working folder, so parallel runs must not share one
    p = subprocess.run([str(ENERGYPLUS), "-x", "-w", str(WEATHER), "-d", ".", "in.idf"],
                       capture_output=True, text=True, cwd=outdir)
    err = (outdir / "eplusout.err").read_text(errors="replace") if (outdir / "eplusout.err").exists() else p.stdout[-2000:]
    severe = len(re.findall(r"\*\* Severe  \*\*", err))
    fatal = len(re.findall(r"\*\*  Fatal  \*\*", err))
    if p.returncode != 0 or severe or fatal:
        raise SimulationError(f"{outdir}: exit {p.returncode}, {severe} severe, {fatal} fatal\n" +
                              "\n".join(l for l in err.splitlines() if "Severe" in l or "Fatal" in l or "~~~" in l)[:3000])
    res = parse(outdir / "eplusout.sql")
    if design["system"] == "ideal":
        res["hourly_cooling_kwh"] = hourly_ideal_cooling(outdir / "eplusout.sql")
    res.update(meta=meta, seconds=round(time.time() - t, 1), warnings=len(re.findall(r"\*\* Warning \*\*", err)))
    if keep == "none":
        shutil.rmtree(outdir, ignore_errors=True)
        return res
    if not keep:
        for f in outdir.iterdir():
            if f.name not in ("eplusout.sql", "eplusout.err", "in.idf", "design.json"):
                f.unlink()
    (outdir / "results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def hourly_ideal_cooling(sql):
    """Zone name -> 8760 hourly cooling loads (kWh) of the ideal AC, including cooling the outdoor air."""
    con = sqlite3.connect(sql)
    try:
        rows = con.execute("""SELECT d.KeyValue, r.Value FROM ReportData r
            JOIN ReportDataDictionary d ON r.ReportDataDictionaryIndex = d.ReportDataDictionaryIndex
            JOIN Time t ON r.TimeIndex = t.TimeIndex
            WHERE d.Name = 'Zone Ideal Loads Supply Air Total Cooling Energy' AND d.ReportingFrequency = 'Hourly'
            AND (t.WarmupFlag IS NULL OR t.WarmupFlag = 0) ORDER BY r.TimeIndex""").fetchall()
    finally:
        con.close()
    out = {}
    for k, v in rows:
        out.setdefault(k.replace(" IDEAL LOADS AIR SYSTEM", "").upper(), []).append(v / 3.6e6)
    return out


def _table(con, report, table):
    rows = con.execute("SELECT RowName, ColumnName, Units, Value FROM TabularDataWithStrings "
                       "WHERE ReportName=? AND TableName=? AND ReportForString='Entire Facility'", (report, table)).fetchall()
    out = {}
    for r, c, u, v in rows:
        try:
            out[(r.strip(), c.strip())] = float(v)
        except ValueError:
            out[(r.strip(), c.strip())] = v.strip()
    return out


def parse(sql):
    con = sqlite3.connect(sql)
    try:
        eu = _table(con, "AnnualBuildingUtilityPerformanceSummary", "End Uses")
        area = _table(con, "AnnualBuildingUtilityPerformanceSummary", "Building Area")
        unmet = _table(con, "AnnualBuildingUtilityPerformanceSummary", "Comfort and Setpoint Not Met Summary")
        wwr = _table(con, "InputVerificationandResultsSummary", "Window-Wall Ratio")
        heat = _table(con, "SensibleHeatGainSummary", "Annual Building Sensible Heat Gain Components")
        clg = _table(con, "HVACSizingSummary", "Zone Sensible Cooling")
    finally:
        con.close()
    end_uses = {k: eu.get((k, "Electricity"), 0.0) * GJ_TO_KWH for k in END_USES}
    total = eu[("Total End Uses", "Electricity")] * GJ_TO_KWH
    A = area[("Total Building Area", "Area")]
    hb = {c: v for (r, c), v in heat.items() if r == "Total Facility" and isinstance(v, float)}
    gains = sum(v for v in hb.values() if v > 0)
    losses = -sum(v for v in hb.values() if v < 0)
    return dict(
        floor_area=A, electricity_kwh=total, mepi=total / A, end_uses_kwh=end_uses,
        unmet_cooling_hours=unmet.get(("Time Setpoint Not Met During Occupied Cooling", "Facility"), float("nan")),
        wwr={k[0]: wwr.get(("Gross Window-Wall Ratio", k)) / 100 for k in ("Total", "North (315 to 45 deg)", "East (45 to 135 deg)",
                                                                          "South (135 to 225 deg)", "West (225 to 315 deg)")},
        gross_wall_m2=wwr.get(("Gross Wall Area", "Total")), window_m2=wwr.get(("Window Opening Area", "Total")),
        heat_balance=dict(gains_gj=gains, losses_gj=losses, imbalance_pct=100 * (gains - losses) / gains if gains else None,
                          components=hb),
        zone_peak_cooling_w={r: v for (r, c), v in clg.items() if c == "User Design Load" and isinstance(v, float)},
    )


def compliance(design, outroot, workers=5):
    """ECSBC 2024 whole building performance: proposed vs mean of 4 baseline rotations -> MEPI, PES, level."""
    outroot = Path(outroot)
    jobs = [design] + baseline_designs(design)
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(lambda d: run(d, outroot / d["label"], keep=False), jobs))
    prop, bases = res[0], res[1:]
    base_mepi = sum(b["mepi"] for b in bases) / 4
    pes = 100 * (base_mepi - prop["mepi"]) / base_mepi
    level = ("Super ECSBC" if pes >= 25 else "ECSBC+" if pes >= 15 else          # Table 12-9, office regular use, Temperate
             "ECSBC" if prop["mepi"] <= base_mepi else "does not comply")
    unmet_ok = max(r["unmet_cooling_hours"] for r in res) <= 300 and \
        abs(prop["unmet_cooling_hours"] - sum(b["unmet_cooling_hours"] for b in bases) / 4) <= 50   # §12.5.2(7)
    return dict(proposed=prop, baselines=bases, baseline_mepi=base_mepi, pes=pes, level=level, unmet_ok=unmet_ok)


if __name__ == "__main__":
    d = default_design()
    r = run(d, HERE / "runs" / "smoke")
    print(json.dumps({k: v for k, v in r.items() if k != "heat_balance"}, indent=1, default=str)[:3000])
    print("heat balance:", {k: round(v, 2) if isinstance(v, float) else v for k, v in r["heat_balance"].items() if k != "components"})
