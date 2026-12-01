"""Weekly logs, predicted moves and live scores for you and your rivals."""
from collections import defaultdict

from squad import chips_status, free_transfers, squad_from_picks

CHIP_LABEL = {"wildcard": "Wildcard", "freehit": "Free Hit", "bboost": "Bench Boost", "3xc": "Triple Captain"}


def gw_points(fpl, state, gw, final):
    cache = state.setdefault("gw_points", {})
    key = str(gw)
    if key in cache:
        return {int(k): v for k, v in cache[key].items()}
    live = fpl.live(gw)
    pts = {e["id"]: e["stats"]["total_points"] for e in live.get("elements", [])}
    mins = {e["id"]: e["stats"].get("minutes", 0) for e in live.get("elements", [])}
    if final:
        cache[key] = {str(k): v for k, v in pts.items()}
    state.setdefault("_mins", {})[key] = mins
    return pts


def compact_picks(p):
    return {
        "chip": p.get("active_chip"),
        "picks": [[x["element"], x["position"], x["multiplier"], int(x["is_captain"]), int(x["is_vice_captain"])]
                  for x in p["picks"]],
        "auto_subs": [[a["element_in"], a["element_out"]] for a in p.get("automatic_subs", [])],
    }


def picks_cached(fpl, state, tid, gw, final):
    cache = state.setdefault("picks", {}).setdefault(str(tid), {})
    if str(gw) in cache:
        return cache[str(gw)]
    try:
        c = compact_picks(fpl.picks(tid, gw))
    except FileNotFoundError:
        return None
    if final:
        cache[str(gw)] = c
    return c


def team_report(fpl, state, team, ctx):
    tid = team["id"]
    entry = fpl.entry(tid)
    hist = fpl.history(tid)
    transfers = fpl.transfers(tid)
    events = ctx["events"]
    last_gw = ctx["last_started_gw"]
    rows = {r["event"]: r for r in hist.get("current", [])}
    chips_by_gw = {c["event"]: c["name"] for c in hist.get("chips", [])}
    tr_by_gw = defaultdict(list)
    for t in transfers:
        tr_by_gw[t["event"]].append({"in": t["element_in"], "out": t["element_out"],
                                     "in_cost": t["element_in_cost"], "out_cost": t["element_out_cost"]})
    weeks = []
    for gw in sorted(rows):
        if gw > last_gw:
            continue
        final = events[gw].get("data_checked", False) or events[gw].get("finished", False)
        pk = picks_cached(fpl, state, tid, gw, final)
        pts = gw_points(fpl, state, gw, final)
        cap = vice = None
        bench_ids = []
        if pk:
            for el, pos, mult, is_c, is_v in pk["picks"]:
                if is_c:
                    cap = el
                if is_v:
                    vice = el
                if pos > 11:
                    bench_ids.append(el)
        r = rows[gw]
        weeks.append({
            "gw": gw, "points": r["points"], "total": r["total_points"], "overall_rank": r.get("overall_rank"),
            "transfers": tr_by_gw.get(gw, []), "hits": r.get("event_transfers_cost", 0),
            "chip": CHIP_LABEL.get(chips_by_gw.get(gw)), "captain": cap,
            "captain_pts": pts.get(cap) if cap else None, "vice": vice,
            "bench_pts": r.get("points_on_bench"), "value": r.get("value"), "bank": r.get("bank"),
        })
    latest = rows.get(last_gw) or (rows[max(rows)] if rows else {})
    squad = []
    if last_gw >= 1 and rows:
        try:
            _, squad = squad_from_picks(fpl, tid, max(g for g in rows if g <= last_gw))
        except FileNotFoundError:
            squad = []
    next_gw = ctx["next_gw"] or last_gw
    return {
        "id": tid, "name": entry.get("name", team.get("name")),
        "manager": f"{entry.get('player_first_name', '')} {entry.get('player_last_name', '')}".strip(),
        "total": latest.get("total_points", 0), "gw_points": latest.get("points", 0),
        "overall_rank": entry.get("summary_overall_rank") or latest.get("overall_rank"),
        "value": latest.get("value"), "bank": latest.get("bank"),
        "free_transfers": free_transfers(hist),
        "chips": chips_status(hist, next_gw, ctx["first_half_last"]),
        "weeks": weeks, "squad": squad, "transfers_raw": transfers, "history_raw": hist,
    }


def predict_moves(report, ctx, my_squad):
    els, pl, pred, gws = ctx["elements"], ctx["proj"]["players"], ctx["price_pred"], ctx["proj"]["gws"]
    nxt = gws[0] if gws else None
    blanks = ctx["blank_teams_next"]
    squad = report["squad"]
    if not squad:
        return {"sells": [], "notes": ["Squad not visible yet"]}
    sq_xp = sorted(squad, key=lambda i: pl.get(i, {}).get("xp_h", 0))
    low3 = set(sq_xp[:3])
    flagged = []
    for pid in squad:
        el = els[pid]
        reasons, score = [], 0.0
        if el.get("status") in ("i", "s", "u", "n") or (el.get("chance_of_playing_next_round") or 100) < 75:
            reasons.append(el.get("news") or "doubtful")
            score += 3
        pp = pred.get(pid)
        if pp and pp["progress"] <= -0.6:
            reasons.append("price falling")
            score += 1.5
        if el["team"] in blanks:
            reasons.append(f"blank in GW{nxt}")
            score += 1.5
        if pid in low3 and el["element_type"] != 1:
            reasons.append("weak upcoming xP")
            score += 1
        if score > 0:
            flagged.append((score, pid, reasons))
    flagged.sort(key=lambda x: -x[0])
    n = min(3, max(1, report["free_transfers"]) + (1 if flagged and flagged[0][0] >= 3 else 0))
    bank = report.get("bank") or 0
    owned = set(squad)
    sells = []
    for score, pid, reasons in flagged[:n]:
        el = els[pid]
        budget = el["now_cost"] + bank
        pool = [i for i, e in els.items()
                if e["element_type"] == el["element_type"] and i not in owned and e["now_cost"] <= budget
                and e.get("status") == "a" and i in pl]
        pool.sort(key=lambda i: -(pl[i]["xp_h"] + min(els[i].get("transfers_in_event", 0) / 50000, 3)))
        sells.append({"out": pid, "reasons": reasons, "score": round(score, 1),
                      "likely_in": pool[:3], "you_own": pid in my_squad})
    notes = []
    av = report["chips"]["chips"]
    if av["wildcard"]["available"] and len(flagged) >= 4:
        notes.append("Wildcard likely: 4+ players need fixing")
    if av["freehit"]["available"] and sum(1 for p in squad if els[p]["team"] in blanks) >= 4:
        notes.append(f"Free Hit possible: many players blank in GW{nxt}")
    if report["free_transfers"] >= 4:
        notes.append(f"{report['free_transfers']} free transfers banked - big move coming")
    return {"sells": sells, "notes": notes}


def live_scores(fpl, state, teams, gw):
    pts = gw_points(fpl, state, gw, final=False)
    mins = state.get("_mins", {}).get(str(gw), {})
    out = {}
    for tid in teams:
        pk = picks_cached(fpl, state, tid, gw, final=False)
        if not pk:
            continue
        total, played_xi = 0, []
        for el, pos, mult, _c, _v in pk["picks"]:
            total += pts.get(el, 0) * mult  # bench multiplier is 0 unless Bench Boost
            if mult:
                played_xi.append(el)
        out[tid] = {"live_points": total, "chip": pk["chip"],
                    "players_to_play": sum(1 for e in played_xi if mins.get(e, 0) == 0)}
    return out
