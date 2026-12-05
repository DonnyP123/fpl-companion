"""Entry point: pull FPL data, run every analysis, write JSON for the app, send alerts.

    python pipeline/run.py --out site/data --state state/state.json
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))

import advisor  # noqa: E402
import history  # noqa: E402
import model  # noqa: E402
import notify  # noqa: E402
import prices  # noqa: E402
import rivals  # noqa: E402
from fpl import FPL  # noqa: E402
from squad import chips_status, free_transfers, selling_prices  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write(out, name, data):
    with open(os.path.join(out, name), "w") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)


def r1(x):
    return round(float(x or 0), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "site", "data"))
    ap.add_argument("--state", default=os.path.join(ROOT, "state", "state.json"))
    ap.add_argument("--config", default=os.path.join(ROOT, "config.json"))
    ap.add_argument("--now", help="override the clock (ISO time), for tests")
    ap.add_argument("--dry-run", action="store_true", help="don't send push notifications")
    args = ap.parse_args()

    t0 = time.time()
    cfg = load_json(args.config, {})
    state = load_json(args.state, {})
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
    now_iso = now.isoformat(timespec="seconds")
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(os.path.dirname(args.state), exist_ok=True)

    fpl = FPL()
    boot = fpl.bootstrap()
    fixtures = fpl.fixtures()
    els = {e["id"]: e for e in boot["elements"]}
    events = {e["id"]: e for e in boot["events"]}
    cur, nxt = model.gameweeks(boot)
    started = [e["id"] for e in boot["events"] if e.get("is_current") or e.get("finished")]
    last_started = max(started) if started else 0
    next_gw = nxt["id"] if nxt else None

    # --- prices --------------------------------------------------------------
    changes = prices.update(state, boot, now_iso)
    pred_list = prices.predictions(state, boot)
    pred = {p["id"]: p for p in pred_list}

    # --- projections ---------------------------------------------------------
    horizon = cfg.get("horizon_gws", 5)
    hist = history.load(fpl, state, boot)
    proj = model.project(boot, fixtures, horizon, hist)
    gws = proj["gws"]
    teams = proj["teams"]
    blank_next = {t for t in teams if gws and not any(
        fx.get("event") == gws[0] and t in (fx["team_h"], fx["team_a"]) for fx in fixtures)}

    ctx = {"config": cfg, "elements": els, "events": events, "proj": proj, "price_pred": pred,
           "price_changes": changes, "last_started_gw": last_started, "next_gw": next_gw,
           "next_event": nxt, "blank_teams_next": blank_next,
           "first_half_last": cfg.get("first_chip_set_last_gw", 19)}

    # --- you and your rivals -------------------------------------------------
    me = {"id": cfg["my_team_id"], "name": cfg.get("my_team_name")}
    all_teams = [me] + cfg.get("rivals", [])
    reports = {}
    for t in all_teams:
        try:
            reports[t["id"]] = rivals.team_report(fpl, state, t, ctx)
        except Exception as e:  # one broken team shouldn't stop the rest
            print(f"team {t['id']} failed: {e}")
    mine = reports[me["id"]]
    my_squad = mine["squad"]

    # --- advice --------------------------------------------------------------
    advice = None
    if my_squad and gws:
        last_row = mine["history_raw"]["current"][-1] if mine["history_raw"]["current"] else {}
        bank = last_row.get("bank", 0)
        sell = selling_prices(my_squad, mine["transfers_raw"], els, fpl)
        chips = chips_status(mine["history_raw"], next_gw or last_started, ctx["first_half_last"])
        advice = advisor.advise(my_squad, bank, sell, free_transfers(mine["history_raw"]), proj, els, gws,
                                chips, fixtures, teams)
        advice["sell_prices"] = sell
        rec = advice["recommendation"]
        if rec["moves"]:
            mv = ", ".join(f"{els[m['out']]['web_name']} → {els[m['in']]['web_name']}" for m in rec["moves"])
            summary = f"Suggested: {mv} (+{rec['gain']} xP{', -' + str(4 * rec['hits']) + ' hit' if rec['hits'] else ''})."
        else:
            summary = "Suggested: roll your transfer."
        if advice["captain"]:
            summary += f" Captain {els[advice['captain'][0]['id']]['web_name']}."
        ctx["advice_summary"] = summary

    watch = {pid: "owned" for pid in my_squad}
    if advice:
        for m in advice["recommendation"]["moves"]:
            watch.setdefault(m["in"], "suggested")
        for s in advice["singles"][:3]:
            watch.setdefault(s["in"], "suggested")
    ctx["watch"] = watch

    # --- predicted moves + EO among rivals -----------------------------------
    rival_ids = [r["id"] for r in cfg.get("rivals", []) if r["id"] in reports]
    predicted = {rid: rivals.predict_moves(reports[rid], ctx, set(my_squad)) for rid in rival_ids}
    eo = []
    latest_caps = {}
    for rid in rival_ids:
        w = reports[rid]["weeks"]
        latest_caps[rid] = w[-1]["captain"] if w else None
    for pid in my_squad:
        owners = [rid for rid in rival_ids if pid in reports[rid]["squad"]]
        caps = [rid for rid in rival_ids if latest_caps.get(rid) == pid]
        eo.append({"id": pid, "owned_by": owners, "captained_by": caps})
    threats = {}
    for rid in rival_ids:
        for pid in reports[rid]["squad"]:
            if pid not in my_squad:
                threats.setdefault(pid, []).append(rid)
    threat_list = sorted(({"id": p, "owned_by": o} for p, o in threats.items()),
                         key=lambda x: (-len(x["owned_by"]), -proj["players"].get(x["id"], {}).get("xp_h", 0)))[:10]

    # summary for the post-deadline alert
    parts = []
    for rid in rival_ids:
        w = reports[rid]["weeks"]
        if not w or w[-1]["gw"] != last_started:
            continue
        wk = w[-1]
        bits = []
        if wk["chip"]:
            bits.append(wk["chip"])
        if wk["transfers"]:
            bits.append(", ".join(f"{els[t['out']]['web_name']}→{els[t['in']]['web_name']}"
                                  for t in wk["transfers"][:3]) + ("…" if len(wk["transfers"]) > 3 else ""))
        if wk["captain"]:
            bits.append(f"C {els[wk['captain']]['web_name']}")
        parts.append(f"{reports[rid]['name']}: {'; '.join(bits) or 'no moves'}")
    ctx["rival_moves_summary"] = " | ".join(parts)[:600] if parts else ""

    # --- live ----------------------------------------------------------------
    live = None
    if cur and not cur.get("finished"):
        try:
            ls = rivals.live_scores(fpl, state, [t["id"] for t in all_teams if t["id"] in reports], cur["id"])
            for tid, v in ls.items():
                hist_row = next((r for r in reports[tid]["history_raw"]["current"] if r["event"] == cur["id"]), {})
                v["hits"] = hist_row.get("event_transfers_cost", 0)
                v["live_points"] -= v["hits"]
            live = {"gw": cur["id"], "teams": ls}
        except Exception as e:
            print("live failed:", e)

    # --- leagues -------------------------------------------------------------
    leagues = []
    for lg in cfg.get("leagues", []):
        try:
            d = fpl.league(lg["id"])
            leagues.append({"id": lg["id"], "name": d["name"] or lg["name"], "standings": [
                {"entry": r["entry"], "team": r["entry_name"], "manager": r["player_name"], "rank": r["rank"],
                 "last_rank": r.get("last_rank"), "total": r["total"], "gw": r["event_total"]}
                for r in d["results"]]})
        except Exception as e:
            print(f"league {lg['id']} failed: {e}")
    my_total = mine["total"]
    combined = []
    for t in all_teams:
        r = reports.get(t["id"])
        if not r:
            continue
        combined.append({
            "id": r["id"], "team": r["name"], "manager": r["manager"], "total": r["total"],
            "gw": r["gw_points"], "gap": r["total"] - my_total, "value": r["value"], "bank": r["bank"],
            "ft": r["free_transfers"], "overall_rank": r["overall_rank"], "is_me": r["id"] == me["id"],
            "chips_left": [c["label"] for c in r["chips"]["chips"].values() if c["available"]],
            "live": (live or {}).get("teams", {}).get(r["id"]),
        })
    for c in combined:  # history totals may lag during a live GW, so rebuild from live points
        c["live_total"] = c["total"] - c["gw"] + c["live"]["live_points"] if c["live"] else c["total"]
    combined.sort(key=lambda x: -x["live_total"])
    my_live_total = next(c["live_total"] for c in combined if c["is_me"])
    for c in combined:
        c["live_gap"] = c["live_total"] - my_live_total

    # --- notifications -------------------------------------------------------
    alerts = notify.build_alerts(ctx, state, now)
    delivered = notify.deliver(alerts, state, now, cfg.get("notifications", {}), dry_run=args.dry_run)

    # --- write outputs -------------------------------------------------------
    team_short = {t["id"]: t["short_name"] for t in boot["teams"]}
    players = []
    for e in boot["elements"]:
        if e["element_type"] not in model.POS:
            continue
        pj = proj["players"].get(e["id"], {})
        g, a = e.get("goals_scored", 0), e.get("assists", 0)
        xg, xa = r1(e.get("expected_goals")), r1(e.get("expected_assists"))
        pp = pred.get(e["id"], {})
        players.append([
            e["id"], e["web_name"], team_short.get(e["team"]), model.POS[e["element_type"]], e["now_cost"],
            e.get("minutes", 0), g, a, xg, xa, r1(e.get("expected_goal_involvements")),
            r1(e.get("expected_goals_conceded")), r1(e.get("expected_goals_per_90")),
            r1(e.get("expected_assists_per_90")), r1(e.get("expected_goal_involvements_per_90")),
            r1(e.get("expected_goals_conceded_per_90")), round(g - xg, 2), round(a - xa, 2),
            pj.get("xp_next", 0), pj.get("xp_h", 0), float(e.get("selected_by_percent") or 0),
            e.get("status"), e.get("news", ""), pp.get("progress", 0), e.get("total_points", 0), e["team"],
            e.get("cost_change_event", 0), pj.get("form", {}).get("start_rate", 0),
            pj.get("form", {}).get("mins_pm", 0), pj.get("form", {}).get("xg90", 0),
            pj.get("form", {}).get("xa90", 0),
        ])
    write(args.out, "players.json", {
        "fields": ["id", "name", "team", "pos", "price", "mins", "g", "a", "xg", "xa", "xgi", "xgc", "xg90",
                   "xa90", "xgi90", "xgc90", "g_minus_xg", "a_minus_xa", "xp_next", "xp_h", "own", "status",
                   "news", "price_progress", "pts", "team_id", "cost_change_event", "start_rate",
                   "mins_recent", "xg90_adj", "xa90_adj"],
        "rows": players})

    write(args.out, "teams.json", [{
        "id": t["id"], "name": t["name"], "short": t["short"], "played": t["played"],
        "xg_pm": round(t["xg_pm"], 2) if t["xg_pm"] is not None else None,
        "xga_pm": round(t["xga_pm"], 2) if t["xga_pm"] is not None else None,
        "att_idx": t.get("att_idx"), "def_idx": t.get("def_idx"),
        "fixtures": model.fixture_strip(fixtures, t["id"], gws, teams),
    } for t in teams.values()])

    squad_rows = []
    for pid in my_squad:
        e = els[pid]
        pj = proj["players"].get(pid, {})
        squad_rows.append({
            "id": pid, "pos": model.POS[e["element_type"]], "price": e["now_cost"],
            "sell": (advice or {}).get("sell_prices", {}).get(pid), "xp": pj.get("xp", {}),
            "xp_h": pj.get("xp_h", 0), "status": e.get("status"), "news": e.get("news", ""),
            "fixtures": model.fixture_strip(fixtures, e["team"], gws, teams),
            "price_progress": pred.get(pid, {}).get("progress", 0),
            "form": pj.get("form", {}), "next": pj.get("detail", {}).get(gws[0], []) if gws else [],
        })
    if advice:
        advice.pop("sell_prices", None)
    write(args.out, "my_team.json", {"squad": squad_rows, "advice": advice, "gws": gws,
                                     "eo": eo, "threats": threat_list,
                                     "chips": mine["chips"], "free_transfers": mine["free_transfers"],
                                     "bank": mine["bank"], "value": mine["value"]})

    watched = sorted(({"id": pid, "why": why, **pred.get(pid, {"progress": 0, "net": 0})}
                      for pid, why in watch.items()), key=lambda x: -abs(x.get("progress", 0)))
    risers = sorted((p for p in pred_list if p["progress"] > 0), key=lambda p: -p["progress"])[:40]
    fallers = sorted((p for p in pred_list if p["progress"] < 0), key=lambda p: p["progress"])[:40]
    calib = state.get("calib", {})
    write(args.out, "prices.json", {
        "watched": watched, "risers": risers, "fallers": fallers,
        "recent_changes": list(reversed(state.get("price_changes", [])))[:60],
        "calibration": {"rise_obs": len(calib.get("rise", [])), "fall_obs": len(calib.get("fall", []))},
        "tracking_since": min((p.get("since", now_iso) for p in state.get("prices", {}).values()), default=now_iso),
    })

    write(args.out, "rivals.json", {"teams": [
        {k: v for k, v in reports[t["id"]].items() if k not in ("transfers_raw", "history_raw")}
        for t in all_teams if t["id"] in reports],
        "predicted": predicted, "me": me["id"], "live": live})
    write(args.out, "leagues.json", {"combined": combined, "leagues": leagues, "me": me["id"]})
    write(args.out, "alerts.json", state.get("feed", []))
    write(args.out, "meta.json", {
        "generated_at": now_iso, "current_gw": cur["id"] if cur else None,
        "current_finished": bool(cur and cur.get("finished")), "next_gw": next_gw,
        "deadline": nxt["deadline_time"] if nxt else None, "my_team": mine["name"],
        "horizon": gws, "live": bool(live), "api_calls": fpl.calls,
        "vapid_public_key": os.environ.get("VAPID_PUBLIC_KEY", ""),
        "first_half_deadline_gw": ctx["first_half_last"], "model": proj.get("mode"),
        "history_gw": state.get("hist_gw"),
    })

    state.pop("_mins", None)
    with open(args.state, "w") as f:
        json.dump(state, f, separators=(",", ":"))
    print(f"done in {time.time() - t0:.1f}s, {fpl.calls} API calls, {len(changes)} price changes, "
          f"{len(delivered)} alerts sent")


def write_status(out, ok, error=None):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "status.json")
    prev = load_json(path, {})
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    data = {"ok": ok, "checked_at": now, "last_success": now if ok else prev.get("last_success"),
            "error": None if ok else str(error)[:400]}
    with open(path, "w") as f:
        json.dump(data, f)


if __name__ == "__main__":
    out = next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--out" and i + 1 < len(sys.argv)),
               os.path.join(ROOT, "site", "data"))
    try:
        main()
        write_status(out, True)
    except Exception as e:
        import traceback
        traceback.print_exc()
        write_status(out, False, f"{type(e).__name__}: {e}")
        sys.exit(1)
