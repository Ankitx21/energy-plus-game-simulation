"""O2 gate: run `python office/o2_geometry/test_geometry.py`. Random buildings across every template's range.

Checks per building:
  1. zone areas add up to the footprint area
  2. one perimeter zone per outside wall, each with a valid facing direction and N/E/S/W group
  3. random points inside the footprint fall in exactly one zone (no gaps, no overlaps)
  4. a perimeter point is within 5 m of its own wall line; a core point is at least 5 m from every wall
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from geometry import PERIMETER_DEPTH, area, building_zones, floors, group  # noqa: E402


def inside(pt, ring):
    x, y, hit = pt[0], pt[1], False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def in_rings(pt, rings):              # outer ring minus holes
    return inside(pt, rings[0]) and not any(inside(pt, h) for h in rings[1:])


def seg_dist(p, a, b):
    ax, ay, bx, by = *a, *b
    t = max(0, min(1, ((p[0] - ax) * (bx - ax) + (p[1] - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)))
    return math.dist(p, (ax + t * (bx - ax), ay + t * (by - ay)))


def line_dist(p, a, b):
    return abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / math.dist(a, b)


def random_case(rng):
    t = rng.choice(["rectangle", "L", "U", "courtyard", "octagon"])
    u = rng.uniform
    if t == "rectangle":
        s = dict(L=u(15, 120), W=u(10, 60))
    elif t == "L":
        d = u(10, 30); s = dict(A1=u(max(20, d + 10), 120), A2=u(max(20, d + 10), 120), d=d)
    elif t == "U":
        d = u(10, 30); s = dict(L=u(max(30, 2 * d + 6), 120), arm=u(max(15, d + 10), 80), d=d)
    elif t == "courtyard":
        d = u(10, 30); s = dict(L=u(max(25, 2 * d + 6), 120), W=u(max(25, 2 * d + 6), 120), d=d)
    else:
        s = dict(D=u(20, 80))
    return t, u(0, 360), s


def check(t, orient, sizes, rng, n_points=300):
    b = building_zones(t, orient, 4, **sizes)
    rings, plan = b["rings"], b["plan"]
    peri = [z for z in plan if z["kind"] == "perimeter"]
    core = plan[-1]
    walls = [(r[i], r[(i + 1) % len(r)]) for r in rings for i in range(len(r))]

    assert math.isclose(sum(z["area"] for z in plan), b["footprint_area"], rel_tol=1e-9), "areas do not add up"
    assert len(peri) == len(walls), "not one zone per wall"
    assert all(0 <= z["facing"] < 360 and z["group"] == group(z["facing"]) for z in peri)
    assert core["area"] >= -1e-6

    xs = [p[0] for p in rings[0]]; ys = [p[1] for p in rings[0]]
    done = 0
    while done < n_points:
        pt = (rng.uniform(min(xs), max(xs)), rng.uniform(min(ys), max(ys)))
        if not in_rings(pt, rings):
            continue
        done += 1
        owners = [z for z in peri if inside(pt, z["polygon"])]
        in_core = in_rings(pt, [core["polygon"], *core["holes"]])
        assert len(owners) + in_core == 1, f"point {pt} lies in {len(owners) + in_core} zones"
        if owners:
            z = owners[0]; a, bb = z["polygon"][0], z["polygon"][1]
            assert line_dist(pt, a, bb) <= PERIMETER_DEPTH + 1e-6, "perimeter point too far from its wall"
        else:
            assert min(seg_dist(pt, a, bb) for a, bb in walls) >= PERIMETER_DEPTH - 1e-6, "core point within 5 m of a wall"


def test_fixed():
    # facing directions of an unrotated rectangle: south wall first (counter-clockwise from the origin)
    b = building_zones("rectangle", 0, 1, L=40, W=20)
    assert [z["group"] for z in b["plan"][:4]] == ["S", "E", "N", "W"]
    assert math.isclose(b["plan"][-1]["area"], 30 * 10)                      # core 30 x 10 m
    # rotating 90 deg clockwise turns the south wall to face west
    assert building_zones("rectangle", 90, 1, L=40, W=20)["plan"][0]["group"] == "W"
    # octagon walls face the 8 compass points
    assert sorted(round(z["facing"]) % 360 for z in building_zones("octagon", 0, 1, D=40)["plan"][:8]) == list(range(0, 360, 45))
    # a 10 m deep rectangle is all perimeter
    assert abs(building_zones("rectangle", 0, 1, L=50, W=10)["plan"][-1]["area"]) < 1e-6
    # courtyard: 4 outer + 4 inner perimeter zones; core = (L-10)(W-10) - (L-2d+10)(W-2d+10)
    c = building_zones("courtyard", 0, 1, L=60, W=40, d=15)
    assert len(c["plan"]) == 9 and math.isclose(c["plan"][-1]["area"], 50 * 30 - 40 * 20)
    assert floors(1) == [("single", 1)] and floors(2) == [("ground", 1), ("top", 1)]
    assert floors(6) == [("ground", 1), ("middle", 4), ("top", 1)]
    for bad in (dict(L=10, W=20), dict(L=40, W=8)):
        try:
            building_zones("rectangle", 0, 1, **bad); raise AssertionError("out-of-range size accepted")
        except ValueError:
            pass


if __name__ == "__main__":
    test_fixed()
    rng = random.Random(1)
    counts = {}
    for _ in range(2000):
        t, o, s = random_case(rng)
        check(t, o, s, rng)
        counts[t] = counts.get(t, 0) + 1
    print("fixed checks ok; random buildings ok:", counts)
