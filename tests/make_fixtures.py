"""Generate a realistic fake copy of the FPL API (same shapes and field names) for offline tests.

    python tests/make_fixtures.py OUT_DIR [--live] [--price-shift N]
"""
import json
import os
import random
import sys

TEAMS = ["Arsenal", "Aston Villa", "Bournemouth", "Brentford", "Brighton", "Chelsea", "Coventry",
         "Crystal Palace", "Everton", "Fulham", "Hull", "Ipswich", "Leeds", "Liverpool", "Man City",
         "Man Utd", "Newcastle", "Nott'm Forest", "Spurs", "West Ham"]
SHORT = ["ARS", "AVL", "BOU", "BRE", "BHA", "CHE", "COV", "CRY", "EVE", "FUL", "HUL", "IPS", "LEE", "LIV",
         "MCI", "MUN", "NEW", "NFO", "TOT", "WHU"]
ME, RIVALS = 3906431, [4320379, 74148, 4445481, 4068505, 6954765, 2133056]
NAMES = {3906431: ("Southgate of Hormuz", "Max", "Ruggeri"), 4320379: ("birdman utd", "bader", "nooruddin"),
         74148: ("Isak at this game", "Dwayne", "Lee"), 4445481: ("Quantum of Tzolis", "Toto", "Chalvet"),
         4068505: ("Diouf Me a Favour", "David", "Kemp"), 6954765: ("Jacquet Potato", "Henry", "Darlington"),
         2133056: ("Palace in Wonderland", "Jack", "Barber")}
HIST = {  # real GW1-12 points from the FPL API on 1 Dec 2026
    3906431: [58, 112, 63, 70, 44, 63, 71, 55, 77, 83, 37, 43],
    4320379: [64, 116, 63, 77, 55, 56, 74, 60, 55, 82, 40, 61],
    74148: [73, 103, 54, 105, 43, 57, 64, 55, 73, 81, 29, 53],
    4445481: [81, 107, 55, 81, 56, 92, 68, 44, 75, 71, 36, 44],
    4068505: [58, 108, 73, 90, 49, 84, 68, 50, 48, 73, 37, 65],
    6954765: [45, 71, 53, 47, 60, 69, 56, 39, 54, 77, 63, 52],
    2133056: [55, 82, 90, 67, 63, 61, 62, 30, 46, 45, 33, 40]}
CHIPS = {3906431: [("freehit", 3), ("wildcard", 6), ("3xc", 7), ("bboost", 10)],
         4320379: [("3xc", 3), ("bboost", 10), ("wildcard", 12)],
         74148: [("3xc", 3), ("bboost", 4), ("wildcard", 12)],
         4445481: [("bboost", 1), ("3xc", 3), ("wildcard", 4)],
         4068505: [("bboost", 1), ("3xc", 3), ("wildcard", 12)], 6954765: [], 2133056: [("3xc", 3)]}


def main():
    out = sys.argv[1]
    live = "--live" in sys.argv
    shift = int(sys.argv[sys.argv.index("--price-shift") + 1]) if "--price-shift" in sys.argv else 0
    os.makedirs(out, exist_ok=True)
    rnd = random.Random(7)
    cur_gw = 13 if live else 12

    def save(path, data):
        with open(os.path.join(out, path.replace("/", "__") + ".json"), "w") as f:
            json.dump(data, f)

    # fixtures: a double round robin, with a double in GW25 and a blank in GW29
    teams = list(range(1, 21))
    rounds = []
    arr = teams[:]
    for r in range(19):
        pairs = [(arr[i], arr[19 - i]) for i in range(10)]
        rounds.append(pairs if r % 2 == 0 else [(b, a) for a, b in pairs])
        arr = [arr[0]] + [arr[-1]] + arr[1:-1]
    rounds += [[(b, a) for a, b in r] for r in rounds]
    fixtures, fid = [], 1
    strength = {t: rnd.uniform(0.75, 1.3) for t in teams}
    for gw, pairs in enumerate(rounds, start=1):
        for h, a in pairs:
            event = gw
            if gw == 29 and h in (14, 15, 1, 6):
                event = 25  # moved: blank in 29, double in 25
            fin = event < cur_gw or (live and event == cur_gw and h % 2 == 0)
            fixtures.append({"id": fid, "event": event, "team_h": h, "team_a": a, "finished": fin,
                             "started": fin, "kickoff_time": f"2026-{8 + event // 5:02d}-15T15:00:00Z",
                             "team_h_difficulty": max(2, min(5, round(strength[a] * 3.5))),
                             "team_a_difficulty": max(2, min(5, round(strength[h] * 3.5))),
                             "team_h_score": rnd.randint(0, 3) if fin else None,
                             "team_a_score": rnd.randint(0, 2) if fin else None})
            fid += 1
    save("fixtures", fixtures)

    # players: 25 per team (2 GK, 8 DEF, 9 MID, 6 FWD)
    elements, pid = [], 1
    played = 12 if not live else 12
    for t in teams:
        for pos, n in ((1, 2), (2, 8), (3, 9), (4, 6)):
            for k in range(n):
                star = k == 0
                base = {1: 45, 2: 45, 3: 55, 4: 60}[pos]
                price = base + (rnd.randint(15, 75) if star and pos > 1 else rnd.randint(0, 20))
                if pid == 411:
                    price = 156
                starts = played if star or k < {1: 1, 2: 4, 3: 4, 4: 2}[pos] else rnd.randint(0, 6)
                mins = starts * rnd.randint(78, 90) + rnd.randint(0, 120)
                att = strength[t] * ({1: 0, 2: 0.06, 3: 0.25, 4: 0.45}[pos]) * (1.8 if star else 1)
                xg = round(att * mins / 90 * rnd.uniform(0.6, 1.2), 2)
                xa = round(att * 0.6 * mins / 90 * rnd.uniform(0.5, 1.3), 2)
                xgc = round(mins / 90 * 1.35 / strength[t], 2)
                g = max(0, int(xg + rnd.uniform(-1.5, 2)))
                a = max(0, int(xa + rnd.uniform(-1, 1.5)))
                status = rnd.choices(["a", "d", "i", "s"], [90, 4, 4, 2])[0]
                own = round(min(70, (price - 40) ** 2 / 120 * rnd.uniform(0.3, 2)), 1)
                elements.append({
                    "id": pid, "web_name": f"{SHORT[t - 1].title()}{['Gk', 'Def', 'Mid', 'Fwd'][pos - 1]}{k + 1}",
                    "first_name": "Test", "second_name": f"Player {pid}", "team": t, "element_type": pos,
                    "now_cost": price + (shift if pid % 50 == 0 else 0), "cost_change_event": 0, "cost_change_start": rnd.choice([-2, -1, 0, 0, 1, 2, 3]),
                    "selected_by_percent": str(own), "transfers_in_event": rnd.randint(0, 40000),
                    "transfers_out_event": rnd.randint(0, 40000), "status": status,
                    "chance_of_playing_next_round": {"a": None, "d": 50, "i": 0, "s": 0}[status],
                    "news": {"a": "", "d": "Knock - 50% chance of playing", "i": "Hamstring injury", "s": "Suspended"}[status],
                    "minutes": mins, "starts": min(starts, played), "goals_scored": g, "assists": a,
                    "clean_sheets": rnd.randint(0, 5), "saves": rnd.randint(20, 45) if pos == 1 and starts else 0,
                    "bonus": rnd.randint(0, 12) if mins else 0, "total_points": int(mins / 45 + g * 5 + a * 3),
                    "form": "4.0", "expected_goals": str(xg), "expected_assists": str(xa),
                    "expected_goal_involvements": str(round(xg + xa, 2)), "expected_goals_conceded": str(xgc),
                    "expected_goals_per_90": round(xg / mins * 90, 2) if mins else 0,
                    "expected_assists_per_90": round(xa / mins * 90, 2) if mins else 0,
                    "expected_goal_involvements_per_90": round((xg + xa) / mins * 90, 2) if mins else 0,
                    "expected_goals_conceded_per_90": round(xgc / mins * 90, 2) if mins else 0,
                    "defensive_contribution": int(mins / 90 * {1: 1, 2: 9, 3: 8, 4: 3}[pos] * rnd.uniform(.6, 1.4)),
                    "defensive_contribution_per_90": round({1: 1, 2: 9, 3: 8, 4: 3}[pos] * rnd.uniform(.6, 1.4), 2),
                })
                pid += 1
    events = [{"id": g, "name": f"Gameweek {g}", "deadline_time": f"2026-{8 + (g - 1) // 4:02d}-{1 + ((g - 1) % 4) * 7:02d}T17:30:00Z" if g < 13 else ("2026-12-02T18:30:00Z" if g == 13 else f"2027-{1 + (g - 14) // 4:02d}-{1 + ((g - 14) % 4) * 7:02d}T18:30:00Z"),
               "finished": g < cur_gw, "data_checked": g < cur_gw, "is_current": g == cur_gw,
               "is_next": g == cur_gw + 1, "is_previous": g == cur_gw - 1} for g in range(1, 39)]
    save("bootstrap-static", {"events": events, "total_players": 11_800_000, "elements": elements,
                              "teams": [{"id": t, "name": TEAMS[t - 1], "short_name": SHORT[t - 1], "strength": 3}
                                        for t in teams],
                              "element_types": [{"id": i, "singular_name_short": s} for i, s in
                                                enumerate(["GK", "DEF", "MID", "FWD"], 1)]})

    by_pos = {p: [e for e in elements if e["element_type"] == p] for p in (1, 2, 3, 4)}

    def random_squad(r):
        sq = []
        while True:
            sq = r.sample(by_pos[1], 2) + r.sample(by_pos[2], 5) + r.sample(by_pos[3], 5) + r.sample(by_pos[4], 3)
            c = {}
            for e in sq:
                c[e["team"]] = c.get(e["team"], 0) + 1
            if max(c.values()) <= 3 and sum(e["now_cost"] for e in sq) <= 1000:
                return [e["id"] for e in sq]

    # live points per GW
    pts_by_gw = {}
    for gw in range(1, cur_gw + 1):
        r = random.Random(gw)
        pts = {e["id"]: (r.choice([0, 1, 2, 2, 2, 3, 6, 8, 12]) if e["minutes"] else 0) for e in elements}
        pts_by_gw[gw] = pts
        save(f"event/{gw}/live", {"elements": [{"id": i, "stats": {"total_points": p, "minutes": 90 if p else 0, "bonus": 0},
                                               "explain": []} for i, p in pts.items()]})

    for tid in [ME] + RIVALS:
        r = random.Random(tid)
        squad = random_squad(r)
        name, first, last = NAMES[tid]
        hist, total, transfers = [], 0, []
        for gw, p in enumerate(HIST[tid] + ([50] if live else []), start=1):
            total += p
            n = r.choice([0, 0, 1, 1, 2]) if gw > 1 else 0
            for _ in range(n):
                out_id = r.choice(squad)
                pos = next(e for e in elements if e["id"] == out_id)["element_type"]
                in_id = r.choice([e["id"] for e in by_pos[pos] if e["id"] not in squad])
                squad = [in_id if x == out_id else x for x in squad]
                transfers.append({"element_in": in_id, "element_in_cost": 60, "element_out": out_id,
                                  "element_out_cost": 58, "entry": tid, "event": gw,
                                  "time": f"2026-09-{gw:02d}T10:00:00Z"})
            hist.append({"event": gw, "points": p, "total_points": total, "rank": 1, "overall_rank": r.randint(30000, 3000000),
                         "bank": r.randint(0, 30), "value": 1000 + gw * 3, "event_transfers": n,
                         "event_transfers_cost": 4 if n == 2 and r.random() < .3 else 0,
                         "points_on_bench": r.randint(0, 20)})
            chip = next((c for c, g in CHIPS[tid] if g == gw), None)
            cap = squad[r.randint(5, 14)]
            save(f"entry/{tid}/event/{gw}/picks", {
                "active_chip": chip, "automatic_subs": [], "entry_history": hist[-1],
                "picks": [{"element": e, "position": i + 1,
                           "multiplier": (3 if chip == "3xc" else 2) if e == cap else (1 if i < 11 or chip == "bboost" else 0),
                           "is_captain": e == cap, "is_vice_captain": i == 0, "element_type": 1}
                          for i, e in enumerate(sorted(squad, key=lambda x: next(el["element_type"] for el in elements if el["id"] == x)))]})
        save(f"entry/{tid}/history", {"current": hist, "past": [], "chips": [{"name": c, "event": g, "time": ""} for c, g in CHIPS[tid]]})
        save(f"entry/{tid}/transfers", transfers)
        save(f"entry/{tid}", {"id": tid, "name": name, "player_first_name": first, "player_last_name": last,
                              "summary_overall_points": total, "summary_overall_rank": hist[-1]["overall_rank"],
                              "current_event": cur_gw})

    # match-by-match histories for every player who has played
    hr = random.Random(99)
    fin = [fx for fx in fixtures if fx["finished"] and fx["event"] < cur_gw]
    for e in elements:
        if not e["minutes"]:
            continue
        team_fx = sorted((fx for fx in fin if e["team"] in (fx["team_h"], fx["team_a"])), key=lambda x: x["event"])
        n = max(len(team_fx), 1)
        rate = min(1.0, e["starts"] / n)
        rows = []
        for fx in team_fx:
            home = fx["team_h"] == e["team"]
            if e["id"] == 154:   # "Palmer case": injured GW1-5, nailed on since
                started = fx["event"] >= 6
            else:
                started = hr.random() < rate
            mins = hr.randint(70, 90) if started else (hr.choice([0, 0, 15, 25]) if rate < 1 else 0)
            share = mins / 90
            rows.append({"element": e["id"], "fixture": fx["id"], "opponent_team": fx["team_a"] if home else fx["team_h"],
                         "was_home": home, "round": fx["event"], "minutes": mins, "starts": 1 if started else 0,
                         "expected_goals": str(round(float(e["expected_goals_per_90"]) * share * hr.uniform(0.3, 1.7), 2)),
                         "expected_assists": str(round(float(e["expected_assists_per_90"]) * share * hr.uniform(0.3, 1.7), 2)),
                         "expected_goals_conceded": str(round(1.3 * share, 2)), "bonus": hr.choice([0, 0, 0, 1, 2, 3]) if mins else 0,
                         "defensive_contribution": int(float(e["defensive_contribution_per_90"]) * share), "saves": hr.randint(0, 5) if e["element_type"] == 1 and mins else 0,
                         "value": e["now_cost"] - 2, "total_points": 2 if mins else 0})
        save(f"element-summary/{e['id']}", {"history": rows, "fixtures": []})

    tot = {t: sum(HIST[t]) + (50 if live else 0) for t in NAMES}
    save("leagues-classic/1209538/standings", {"league": {"id": 1209538, "name": "FPL analysts"}, "standings": {
        "has_next": False, "page": 1, "results": [
            {"entry": t, "entry_name": NAMES[t][0], "player_name": f"{NAMES[t][1]} {NAMES[t][2]}", "rank": i + 1,
             "last_rank": i + 1, "total": tot[t], "event_total": HIST[t][-1]}
            for i, t in enumerate(sorted([4320379, 74148, ME], key=lambda t: -tot[t]))]}})
    others = [(9000000 + i, f"Other team {i}", 700 - i * 9) for i in range(14)]
    rows = [(t, NAMES[t][0], tot[t]) for t in [ME, 4445481, 4068505, 6954765, 2133056]] + others
    rows.sort(key=lambda x: -x[2])
    save("leagues-classic/414715/standings", {"league": {"id": 414715, "name": "Emanuel League"}, "standings": {
        "has_next": False, "page": 1, "results": [
            {"entry": t, "entry_name": n, "player_name": "Manager", "rank": i + 1, "last_rank": i + 1,
             "total": tt, "event_total": 40 + i} for i, (t, n, tt) in enumerate(rows)]}})
    print(f"fixtures written to {out} (current GW {cur_gw}, live={live})")


if __name__ == "__main__":
    main()
