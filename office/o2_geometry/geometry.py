"""O2 geometry engine: shape template -> footprint -> ECSBC perimeter/core zones -> floors.

Coordinates in metres, x = east, y = north. Rings: outer counter-clockwise, courtyard holes clockwise,
so the solid building is always on the LEFT of every edge (that makes one offset rule work for both).
Zoning rule (ECSBC 2024 Table 12-1 item 6): perimeter = within 5 m of an outside wall, one zone per
facade; core = the rest; ground and top floors are separate zones.
"""
import math

PERIMETER_DEPTH = 5.0                      # ECSBC: perimeter spaces lie within 5 m of an exterior wall
GROUPS = ("N", "E", "S", "W")


# ---------- templates (unrotated; at orientation 0 the "length" runs west -> east) ----------

def _check(cond, msg):
    if not cond:
        raise ValueError(msg)


def rectangle(L, W):
    _check(15 <= L <= 120 and 10 <= W <= 60, "rectangle: L 15-120 m, W 10-60 m")
    return [[(0, 0), (L, 0), (L, W), (0, W)]]


def l_shape(A1, A2, d):
    _check(20 <= A1 <= 120 and 20 <= A2 <= 120 and 10 <= d <= 30, "L: arms 20-120 m, depth 10-30 m")
    _check(A1 >= d + 10 and A2 >= d + 10, "L: each arm must stick out at least 10 m beyond the other wing")
    return [[(0, 0), (A1, 0), (A1, d), (d, d), (d, A2), (0, A2)]]


def u_shape(L, arm, d):
    _check(30 <= L <= 120 and 15 <= arm <= 80 and 10 <= d <= 30, "U: base 30-120 m, arm 15-80 m, depth 10-30 m")
    _check(L - 2 * d >= 6, "U: opening between the arms must be at least 6 m")
    _check(arm >= d + 10, "U: arms must stick out at least 10 m beyond the base")
    return [[(0, 0), (L, 0), (L, arm), (L - d, arm), (L - d, d), (d, d), (d, arm), (0, arm)]]


def courtyard(L, W, d):
    _check(25 <= L <= 120 and 25 <= W <= 120 and 10 <= d <= 30, "courtyard: L, W 25-120 m, ring depth 10-30 m")
    _check(L - 2 * d >= 6 and W - 2 * d >= 6, "courtyard: open court must be at least 6 x 6 m")
    outer = [(0, 0), (L, 0), (L, W), (0, W)]
    hole = [(d, d), (d, W - d), (L - d, W - d), (L - d, d)]          # clockwise
    return [outer, hole]


def octagon(D):
    _check(20 <= D <= 80, "octagon: width across flats 20-80 m")
    R = D / 2 / math.cos(math.radians(22.5))                         # corner radius
    # corners at 22.5 + 45k degrees (maths angle) so the eight walls face N, NE, E, ... exactly
    return [[(R * math.cos(math.radians(22.5 + 45 * k)), R * math.sin(math.radians(22.5 + 45 * k)))
             for k in range(8)]]


TEMPLATES = {"rectangle": rectangle, "L": l_shape, "U": u_shape, "courtyard": courtyard, "octagon": octagon}


def footprint(template, orientation=0.0, **sizes):
    """Rings of the footprint, rotated clockwise by `orientation` degrees (compass convention)."""
    rings = TEMPLATES[template](**sizes)
    t = math.radians(orientation)
    c, s = math.cos(t), math.sin(t)
    return [[(x * c + y * s, -x * s + y * c) for x, y in ring] for ring in rings]


# ---------- polygon helpers ----------

def area(ring):
    """Signed area (shoelace): positive for counter-clockwise."""
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1])) / 2


def facing(p, q):
    """Compass azimuth (deg, clockwise from north) of the outward normal of edge p->q (solid on the left)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    return math.degrees(math.atan2(dy, -dx)) % 360          # outward normal = (dy, -dx); azimuth = atan2(nx, ny)


def group(az):
    """ECSBC 5.3.3: a facade belongs to the cardinal direction within +-45 deg (boundary goes clockwise)."""
    return GROUPS[int(((az + 45) % 360) // 90)]


def _offset_ring(ring, d):
    """Move every edge d metres into the solid (left side) and return the new corners (mitred)."""
    n, out = len(ring), []
    for i in range(n):
        lines = []
        for a, b in ((ring[i - 1], ring[i]), (ring[i], ring[(i + 1) % n])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            k = d / math.hypot(dx, dy)
            lines.append(((a[0] - dy * k, a[1] + dx * k), (dx, dy)))          # point on the shifted line, direction
        (p, r), (q, s) = lines
        den = r[0] * s[1] - r[1] * s[0]
        _check(abs(den) > 1e-9, "two consecutive walls are parallel")
        t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / den
        out.append((p[0] + t * r[0], p[1] + t * r[1]))
    return out


def _crosses(a, b, c, d, eps=1e-7):
    """True if segments ab and cd properly cross (touching at a point or along a line does not count)."""
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return o1 * o2 < -eps and o3 * o4 < -eps


def _simple(ring):
    n = len(ring)
    edges = [(ring[i], ring[(i + 1) % n]) for i in range(n)]
    return not any(_crosses(*edges[i], *edges[j]) for i in range(n) for j in range(i + 2, n) if not (i == 0 and j == n - 1))


# ---------- zoning ----------

def zone_plan(rings, depth=PERIMETER_DEPTH):
    """Split one floor plate into perimeter zones (one per outside wall) and one core zone.

    Each wall's zone is the strip between the wall and the same wall moved `depth` inwards; neighbouring
    strips meet on the corner's bisector (the usual core-and-perimeter split, as in OpenStudio/Dragonfly).
    """
    zones, core_rings = [], []
    for ri, ring in enumerate(rings):
        inner = _offset_ring(ring, depth)
        core_rings.append(inner)
        n = len(ring)
        for i in range(n):
            j = (i + 1) % n
            poly = [ring[i], ring[j], inner[j], inner[i]]
            _check(area(poly) > 0 and _simple(poly), f"wall {i} of ring {ri}: perimeter zone folds over; a wing is too narrow")
            az = facing(ring[i], ring[j])
            zones.append({"kind": "perimeter", "ring": ri, "wall": i, "facing": round(az, 3), "group": group(az),
                          "wall_length": math.dist(ring[i], ring[j]), "area": area(poly), "polygon": poly})
    # the core keeps the same orientation as the footprint; a collapsed (inside-out) core means no room for one
    for ring, inner in zip(rings, core_rings):
        _check(_simple(inner) and area(inner) * area(ring) >= -1e-6, "the 5 m perimeter strips overlap: a wing is narrower than 10 m")
    core_area = sum(area(r) for r in core_rings)
    zones.append({"kind": "core", "area": core_area, "polygon": core_rings[0], "holes": core_rings[1:]})
    return zones


def floors(n_floors):
    """ECSBC: separate zones for the floor on the ground and the floor under the roof. Returns (type, count)."""
    _check(1 <= n_floors <= 15, "floors 1-15")
    if n_floors == 1:
        return [("single", 1)]                      # touches ground AND has the roof
    out = [("ground", 1)]
    if n_floors > 2:
        out.append(("middle", n_floors - 2))        # identical middle floors: one zone set with a multiplier
    return out + [("top", 1)]


def building_zones(template, orientation, n_floors, **sizes):
    """Everything later tasks need: footprint, the zones of one floor plate, and the floor types."""
    rings = footprint(template, orientation, **sizes)
    plan = zone_plan(rings)
    return {"rings": rings, "footprint_area": sum(area(r) for r in rings), "plan": plan, "floors": floors(n_floors)}
