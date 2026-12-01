"""Transfer, captain and chip advice for one squad."""
from collections import Counter

from squad import best_xi, squad_score

HIT = 4
ROLL_VALUE = 1.5      # xP a banked free transfer is worth, roughly
TOP_PER_POS = 45


def advise(squad, bank, sell, ft, proj, elements, gws, chips, fixtures_all, teams):
    pos_of = {pid: el["element_type"] for pid, el in elements.items()}
    pl = proj["players"]
    base = squad_score(squad, pos_of, pl, gws)
    club = Counter(elements[p]["team"] for p in squad)

    cands = {}
    for p in (1, 2, 3, 4):
        pool = [pid for pid, el in elements.items()
                if el["element_type"] == p and pid not in squad and el.get("status") != "u"
                and pid in pl]
        pool.sort(key=lambda i: -pl[i]["xp_h"])
        cands[p] = pool[:TOP_PER_POS]

    def legal(new_squad, spent_ok):
        if not spent_ok:
            return False
        c = Counter(elements[p]["team"] for p in new_squad)
        return max(c.values()) <= 3

    singles = []
    for out in squad:
        budget = bank + sell[out]
        for inn in cands[pos_of[out]]:
            if elements[inn]["now_cost"] > budget:
                continue
            if club[elements[inn]["team"]] - (elements[out]["team"] == elements[inn]["team"]) >= 3:
                continue
            new = [inn if x == out else x for x in squad]
            gain = squad_score(new, pos_of, pl, gws) - base
            singles.append({"out": out, "in": inn, "gain": round(gain, 2),
                            "cost": elements[inn]["now_cost"] - sell[out]})
    singles.sort(key=lambda s: -s["gain"])

    doubles = []
    top = singles[:70]
    for i, a in enumerate(top):
        for b in top[i + 1:]:
            if a["out"] == b["out"] or a["in"] == b["in"]:
                continue
            spend = a["cost"] + b["cost"]
            new = [a["in"] if x == a["out"] else b["in"] if x == b["out"] else x for x in squad]
            if not legal(new, spend <= bank):
                continue
            gain = squad_score(new, pos_of, pl, gws) - base
            doubles.append({"moves": [a, b], "gain": round(gain, 2), "cost": spend})
    doubles.sort(key=lambda d: -d["gain"])

    def plan(n, gain, moves):
        hits = max(0, n - ft)
        net = gain - HIT * hits + (ROLL_VALUE if n == 0 and ft < 5 else 0)
        return {"transfers": n, "hits": hits, "gain": round(gain, 2),
                "net": round(net, 2), "moves": moves}

    plans = [plan(0, 0.0, [])]
    if singles:
        plans.append(plan(1, singles[0]["gain"], [singles[0]]))
    if doubles:
        plans.append(plan(2, doubles[0]["gain"], doubles[0]["moves"]))
    best = max(plans, key=lambda p: p["net"])

    # captaincy for the next GW, using the squad after the recommended moves
    after = list(squad)
    for m in best["moves"]:
        after = [m["in"] if x == m["out"] else x for x in after]
    g0 = gws[0] if gws else None
    xp0 = lambda i: pl.get(i, {}).get("xp", {}).get(g0, 0.0)  # noqa: E731
    xi, bench = best_xi(after, pos_of, xp0)
    caps = sorted(xi, key=lambda i: -xp0(i))[:3]

    return {
        "base_score": round(base, 2), "free_transfers": ft, "bank": bank,
        "recommendation": best, "plans": plans,
        "singles": singles[:12], "doubles": doubles[:5],
        "captain": [{"id": c, "xp": round(xp0(c), 2)} for c in caps],
        "lineup": {"xi": xi, "bench": bench, "gw": g0},
        "chips": chip_plan(squad, chips, proj, fixtures_all, elements, teams, gws),
        "suggested_ins": list({m["in"] for m in best["moves"]} | {s["in"] for s in singles[:5]}),
    }


def gw_shape(fixtures, team_ids):
    """For every GW: which teams play twice (double) or not at all (blank)."""
    per = {}
    for fx in fixtures:
        gw = fx.get("event")
        if gw is None:
            continue
        d = per.setdefault(gw, Counter())
        d[fx["team_h"]] += 1
        d[fx["team_a"]] += 1
    out = {}
    for gw, c in per.items():
        out[gw] = {"double": sorted(t for t in team_ids if c[t] >= 2),
                   "blank": sorted(t for t in team_ids if c[t] == 0)}
    return out


def chip_plan(squad, chips, proj, fixtures, elements, teams, gws):
    team_ids = list(teams.keys())
    shape = gw_shape(fixtures, team_ids)
    pos_of = {pid: el["element_type"] for pid, el in elements.items()}
    pl = proj["players"]
    upcoming = [g for g in sorted(shape) if g >= (gws[0] if gws else 1)]
    squad_teams = [elements[p]["team"] for p in squad]
    rows = []
    for gw in upcoming:
        dbl = sum(1 for t in squad_teams if t in shape[gw]["double"])
        blk = sum(1 for t in squad_teams if t in shape[gw]["blank"])
        row = {"gw": gw, "doubles": len(shape[gw]["double"]), "blanks": len(shape[gw]["blank"]),
               "squad_doubles": dbl, "squad_blanks": blk}
        if gw in gws:
            xp = lambda i: pl.get(i, {}).get("xp", {}).get(gw, 0.0)  # noqa: E731
            xi, bench = best_xi(squad, pos_of, xp)
            row["bench_xp"] = round(sum(xp(i) for i in bench), 2)
            row["top_xp"] = round(max((xp(i) for i in xi), default=0), 2)
        rows.append(row)

    avail = {k: v["available"] for k, v in chips["chips"].items()}
    recs = []

    def pick(window, key, label, why):
        if not window:
            return
        r = max(window, key=key)
        recs.append({"chip": label, "gw": r["gw"], "why": why(r)})

    halves = [(chips["half"], avail)]
    if chips["half"] == 1:  # the second set is always fully available in the first half
        halves.append((2, {k: True for k in avail}))
    for half, av in halves:
        lo, hi = (1, 19) if half == 1 else (20, 38)
        window = [r for r in rows if lo <= r["gw"] <= hi]
        tag = "" if half == chips["half"] else " (2nd set)"
        if av.get("bboost"):
            pick(window, lambda r: (r["squad_doubles"], r.get("bench_xp", 0), -r["gw"]), "Bench Boost" + tag,
                 lambda r: f"{r['squad_doubles']} of your players have a double" if r["squad_doubles"]
                 else (f"bench projected {r['bench_xp']} pts" if "bench_xp" in r else "no doubles announced yet"))
        if av.get("3xc"):
            pick(window, lambda r: (r["squad_doubles"], r.get("top_xp", 0), -r["gw"]), "Triple Captain" + tag,
                 lambda r: "your captain could play twice" if r["squad_doubles"]
                 else (f"best single xP {r['top_xp']}" if "top_xp" in r else "no doubles announced yet"))
        if av.get("freehit"):
            pick(window, lambda r: (r["squad_blanks"], -r["gw"]), "Free Hit" + tag,
                 lambda r: f"{r['squad_blanks']} of your players blank" if r["squad_blanks"]
                 else "no blanks announced yet, hold it")
        if av.get("wildcard") and half == chips["half"]:
            weak = [p for p in squad if pl.get(p, {}).get("xp_h", 0) < 8]
            recs.append({"chip": "Wildcard" + tag, "gw": gws[0] if len(weak) >= 5 and gws else None,
                         "why": f"{len(weak)} squad players project under 8 pts over the next {len(gws)} GWs"
                         + (", worth using now" if len(weak) >= 5 else ", hold it")})
        elif av.get("wildcard"):
            recs.append({"chip": "Wildcard" + tag, "gw": None,
                         "why": "usually best just before the biggest double gameweek"})
    return {"half": chips["half"], "available": avail,
            "used": chips["used"], "gameweeks": rows, "recommendations": recs}
