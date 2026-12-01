"""Squad helpers: line-ups, free transfers, chips, selling prices."""
from collections import Counter

from model import DECAY

FORMATION_MIN = {1: 1, 2: 3, 3: 2, 4: 1}
FORMATION_MAX = {1: 1, 2: 5, 3: 5, 4: 3}
CHIP_NAMES = {"wildcard": "Wildcard", "freehit": "Free Hit", "bboost": "Bench Boost", "3xc": "Triple Captain"}


def best_xi(ids, pos_of, xp_of):
    """Pick the highest-xP legal XI. Returns (xi, bench)."""
    ids = sorted(ids, key=lambda i: -xp_of(i))
    xi, count = [], Counter()
    for p, need in FORMATION_MIN.items():  # minimums first
        for i in ids:
            if len([x for x in xi if pos_of[x] == p]) >= need:
                break
            if pos_of[i] == p and i not in xi:
                xi.append(i)
                count[p] += 1
    for i in ids:
        if len(xi) == 11:
            break
        p = pos_of[i]
        if i not in xi and count[p] < FORMATION_MAX[p]:
            xi.append(i)
            count[p] += 1
    bench = [i for i in ids if i not in xi]
    gk_bench = [i for i in bench if pos_of[i] == 1]
    bench = gk_bench + [i for i in bench if pos_of[i] != 1]
    return xi, bench


def squad_score(ids, pos_of, proj, gws, bench_weight=0.1):
    total = 0.0
    for k, gw in enumerate(gws):
        xp = lambda i: proj[i]["xp"].get(gw, 0.0) if i in proj else 0.0  # noqa: E731
        xi, bench = best_xi(ids, pos_of, xp)
        gw_pts = sum(xp(i) for i in xi) + max((xp(i) for i in xi), default=0)
        gw_pts += bench_weight * sum(xp(i) for i in bench)
        total += gw_pts * DECAY[k]
    return total


def free_transfers(history):
    """Free transfers available for the next deadline (2024/25+ rules, max 5)."""
    chips = {c["event"]: c["name"] for c in history.get("chips", [])}
    ft = 1
    for row in sorted(history.get("current", []), key=lambda r: r["event"]):
        gw = row["event"]
        if gw == 1:
            ft = 1
            continue
        if chips.get(gw) in ("wildcard", "freehit"):
            ft = min(5, ft + 1)
        else:
            ft = min(5, max(0, ft - row.get("event_transfers", 0)) + 1)
    return ft


def chips_status(history, next_gw, first_half_last=19):
    used = [(c["name"], c["event"]) for c in history.get("chips", [])]
    half = 1 if next_gw <= first_half_last else 2
    out = {}
    for name in CHIP_NAMES:
        in_half = [e for n, e in used if n == name and ((e <= first_half_last) == (half == 1))]
        out[name] = {"label": CHIP_NAMES[name], "available": not in_half,
                     "used_gw": in_half[0] if in_half else None}
    return {"half": half, "chips": out,
            "used": [{"name": CHIP_NAMES.get(n, n), "gw": e} for n, e in sorted(used, key=lambda x: x[1])]}


def selling_prices(squad_ids, transfers, elements, fpl=None):
    """Selling price = purchase + half the rise (rounded down). Purchase prices come from
    the transfer history, or the player's value in GW1 for players held since the start."""
    bought = {}
    for t in sorted(transfers, key=lambda t: t.get("time", "")):
        bought[t["element_in"]] = t["element_in_cost"]
    out = {}
    for pid in squad_ids:
        now = elements[pid]["now_cost"]
        buy = bought.get(pid)
        if buy is None and fpl is not None:
            try:
                hist = fpl.element_summary(pid).get("history", [])
                buy = hist[0]["value"] if hist else None
            except Exception:  # keep going with the fallback below
                buy = None
        if buy is None:
            buy = now - elements[pid].get("cost_change_start", 0)
        out[pid] = now if now <= buy else buy + (now - buy) // 2
    return out


def squad_from_picks(fpl, tid, gw):
    """Return (picks_json, squad_ids). A Free Hit week shows a temporary squad, so the
    real squad is the week before."""
    p = fpl.picks(tid, gw)
    if p.get("active_chip") == "freehit" and gw > 1:
        prev = fpl.picks(tid, gw - 1)
        return p, [x["element"] for x in prev["picks"]]
    return p, [x["element"] for x in p["picks"]]
