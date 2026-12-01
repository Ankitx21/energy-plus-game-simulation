"""Draw the zoning of example buildings as SVG files (no plotting library needed) and print a summary table.

Run: python office/o2_geometry/draw.py   ->  office/o2_geometry/pictures/*.svg
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from geometry import building_zones  # noqa: E402

COLOURS = {"N": "#4e79a7", "E": "#f28e2b", "S": "#e15759", "W": "#b07aa1"}
EXAMPLES = [
    ("rectangle", 0, dict(L=40, W=20)),
    ("rectangle_narrow", 45, dict(L=60, W=10)),
    ("L", 30, dict(A1=60, A2=45, d=15)),
    ("U", 0, dict(L=60, arm=40, d=15)),
    ("courtyard", 15, dict(L=60, W=45, d=15)),
    ("octagon", 0, dict(D=40)),
]


def svg(name, b, size=520, pad=40):
    pts = [p for r in b["rings"] for p in r]
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    k = (size - 2 * pad) / max(x1 - x0, y1 - y0)
    tx = lambda p: f"{pad + (p[0] - x0) * k:.1f},{size - pad - (p[1] - y0) * k:.1f}"   # y up = north
    path = lambda ring: "M" + " L".join(tx(p) for p in ring) + " Z"
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size + 60}" font-family="sans-serif" font-size="11">',
           f'<rect width="100%" height="100%" fill="white"/>']
    for z in b["plan"]:
        if z["kind"] == "core":
            d = " ".join(path(r) for r in [z["polygon"], *z["holes"]])
            out.append(f'<path d="{d}" fill="#d9d9d9" fill-rule="evenodd" stroke="#555" stroke-width="0.8"/>')
        else:
            out.append(f'<path d="{path(z["polygon"])}" fill="{COLOURS[z["group"]]}" fill-opacity="0.75" stroke="#333" stroke-width="0.8"/>')
            cx = sum(p[0] for p in z["polygon"]) / 4; cy = sum(p[1] for p in z["polygon"]) / 4
            x, y = tx((cx, cy)).split(",")
            out.append(f'<text x="{x}" y="{y}" text-anchor="middle" fill="white">{z["group"]} {z["facing"]:.0f}°</text>')
    for r in b["rings"]:
        out.append(f'<path d="{path(r)}" fill="none" stroke="black" stroke-width="2"/>')
    # north arrow and caption
    out.append(f'<path d="M{size - 25},20 L{size - 31},38 L{size - 19},38 Z" fill="black"/><text x="{size - 25}" y="52" text-anchor="middle">N</text>')
    core = b["plan"][-1]["area"]
    out.append(f'<text x="{pad}" y="{size + 15}" font-size="13">{name}: footprint {b["footprint_area"]:.0f} m², '
               f'perimeter {b["footprint_area"] - core:.0f} m², core {core:.0f} m²</text>')
    out.append(f'<text x="{pad}" y="{size + 35}">5 m perimeter (ECSBC). N blue, E orange, S red, W purple, core grey; label = way the wall faces</text></svg>')
    return "\n".join(out)


if __name__ == "__main__":
    folder = Path(__file__).parent / "pictures"
    folder.mkdir(exist_ok=True)
    print("| Example | Orientation | Footprint m² | Perimeter zones | Core m² | Area by group (N/E/S/W) m² |")
    print("|---|---|---|---|---|---|")
    for name, orient, sizes in EXAMPLES:
        b = building_zones(name.split("_")[0], orient, 4, **sizes)
        (folder / f"{name}.svg").write_text(svg(name, b), encoding="utf-8")
        peri = [z for z in b["plan"] if z["kind"] == "perimeter"]
        by = {g: sum(z["area"] for z in peri if z["group"] == g) for g in "NESW"}
        print(f"| {name} {sizes} | {orient}° | {b['footprint_area']:.0f} | {len(peri)} | {b['plan'][-1]['area']:.0f} | "
              + " / ".join(f"{by[g]:.0f}" for g in "NESW") + " |")
