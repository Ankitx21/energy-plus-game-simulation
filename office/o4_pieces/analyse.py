"""Summarise O4 results (cache/*.json) into the go/no-go numbers. Prints markdown tables for REPORT.md."""
import json
import statistics as st
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).parent
R = [json.loads(f.read_text()) for f in sorted((HERE / "cache").glob("*.json"))]


def pct(a, b):
    return 100 * (a - b) / b


def pctl(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


print(f"{len(R)} buildings\n")
print("| Building | Floors | Zones | Annual cooling: exact pieces | standard pieces | Peak: exact | standard | Proposed MEPI full → pieces | PES full → pieces (pp) | Level full / pieces |")
print("|---|---|---|---|---|---|---|---|---|---|")
rows = []
for r in R:
    d, A, B = r["design"], r["A"], r["B"]
    ea, sa = pct(A["annual"]["exact"], A["annual"]["full"]), pct(A["annual"]["standard"], A["annual"]["full"])
    ep, sp = pct(A["peak"]["exact"], A["peak"]["full"]), pct(A["peak"]["standard"], A["peak"]["full"])
    fm, pm = B["full"]["mepi"], B["pieces"]["mepi"]
    dp = B["pieces"]["pes"] - B["full"]["pes"]
    same = B["full"]["level"] == B["pieces"]["level"]
    rows.append(dict(t=d["template"], ea=ea, sa=sa, ep=ep, sp=sp, me=pct(pm, fm), dp=dp, same=same, fm=fm, pm=pm,
                     fp=B["full"]["pes"], pp=B["pieces"]["pes"], zones=A["zones"], lab=d["label"]))
    print(f"| {d['label']} | {d['floors']} | {len(A['zones'])} | {ea:+.1f}% | {sa:+.1f}% | {ep:+.1f}% | {sp:+.1f}% | "
          f"{fm:.1f} → {pm:.1f} ({pct(pm, fm):+.1f}%) | {B['full']['pes']:.1f} → {B['pieces']['pes']:.1f} ({dp:+.1f}) | "
          f"{B['full']['level']} / {B['pieces']['level']}{'' if same else ' ✗'} |")


def summary(key, label, unit="%"):
    xs = [abs(r[key]) for r in rows]
    print(f"| {label} | {st.median(xs):.1f}{unit} | {max(xs):.1f}{unit} | {sum(x <= 10 for x in xs)}/{len(xs)} | {sum(x <= 5 for x in xs)}/{len(xs)} |")


print("\n| Pieces vs full | Median error | Worst | Within 10 | Within 5 |")
print("|---|---|---|---|---|")
summary("ea", "Annual cooling load, EXACT pieces")
summary("sa", "Annual cooling load, STANDARD pieces")
summary("ep", "Peak cooling load, EXACT pieces")
summary("sp", "Peak cooling load, STANDARD pieces")
summary("me", "Proposed MEPI (real AC), EXACT pieces")
summary("dp", "PES difference (percentage points)", " pp")
print(f"\nCompliance level identical: {sum(r['same'] for r in rows)}/{len(rows)}")

# ranking: is building A better than B (proposed MEPI and PES), for pairs with a clear gap
for key_f, key_p, gap, name in (("fm", "pm", 0.05, "MEPI"), ("fp", "pp", 2.0, "PES")):
    pairs = right = 0
    for a, b in combinations(rows, 2):
        g = abs(a[key_f] - b[key_f]) / (abs(b[key_f]) if name == "MEPI" else 1)
        if g < gap:
            continue
        pairs += 1
        right += (a[key_f] > b[key_f]) == (a[key_p] > b[key_p])
    print(f"Ranking by {name}: {right}/{pairs} pairs right")

print("\n| Template | Annual, exact (mean) | Annual, standard (mean) | PES diff (mean pp) |")
print("|---|---|---|---|")
for t in ("rectangle", "L", "U", "courtyard", "octagon"):
    rs = [r for r in rows if r["t"] == t]
    if not rs:
        continue
    print(f"| {t} | {st.mean(r['ea'] for r in rs):+.1f}% | {st.mean(r['sa'] for r in rs):+.1f}% | {st.mean(r['dp'] for r in rs):+.2f} |")

# per-zone errors: which kinds of zone does the pieces method get wrong?
z_exact, z_std, worst = [], [], []
for r in rows:
    for zn, z in r["zones"].items():
        if z["full"] < 1:
            continue
        e, s = pct(z["exact"], z["full"]), pct(z["standard"], z["full"])
        z_exact.append(abs(e)); z_std.append(abs(s))
        worst.append((abs(e), r["lab"], zn, e, s))
print(f"\nPer zone ({len(z_exact)} zones): EXACT median {st.median(z_exact):.1f}%, p90 {pctl(z_exact, .9):.1f}%; "
      f"STANDARD median {st.median(z_std):.1f}%, p90 {pctl(z_std, .9):.1f}%")
print("Worst zones (exact):", [(b, z, round(e, 1), round(s, 1)) for _, b, z, e, s in sorted(worst, reverse=True)[:8]])
