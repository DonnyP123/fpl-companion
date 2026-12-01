"""Projected points (xP) model, v2.

What changed from v1:
- Recent form matters most. Every past gameweek is weighted by how recent it is
  (half-life of HALF_LIFE gameweeks), so a player who has started the last five games
  counts as a starter even if he missed matches in August.
- Opponents matter both ways. Past output is judged against how good the defence was
  (2 xG against a top defence is worth more than 2 xG against the worst), and
  projections are scaled up or down for each upcoming opponent and home/away.
- Team strength is rebuilt from match-by-match xG for and against, adjusted for
  opposition and also weighted toward recent matches.

Inputs: bootstrap-static, fixtures and each player's element-summary history (fetched
once per finished gameweek and cached; see history.py). Without histories it falls
back to season totals from bootstrap-static.
"""
import math
from collections import defaultdict

POS = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
GOAL_PTS = {1: 10, 2: 6, 3: 5, 4: 4}
CS_PTS = {1: 4, 2: 4, 3: 1, 4: 0}
DEFCON_THRESHOLD = {2: 10, 3: 12, 4: 12}
HOME_ADV, AWAY_ADV = 1.12, 0.89
DECAY = [1.0, 0.92, 0.85, 0.78, 0.72, 0.66, 0.61, 0.56]
HALF_LIFE = 4.0        # gameweeks: a game 4 GWs ago counts half as much as the latest one
PRIOR_90S = 2.0        # per-90 rates are blended with the season rate as if 2 extra full games
TEAM_PRIOR = 1.5       # pseudo-matches at league average when rating teams


def f(x, default=0.0):
    try:
        return float(x) if x is not None and x != "" else default
    except (TypeError, ValueError):
        return default


def gameweeks(bootstrap):
    events = bootstrap["events"]
    cur = next((e for e in events if e.get("is_current")), None)
    nxt = next((e for e in events if e.get("is_next")), None)
    return cur, nxt


def last_finished_gw(bootstrap):
    done = [e["id"] for e in bootstrap["events"] if e.get("finished")]
    return max(done) if done else 0


def recency(age):
    return 0.5 ** (max(age, 0) / HALF_LIFE)


# ----------------------------------------------------------------------------- teams
def team_matches(hist, fixtures, last_gw):
    """Per team: list of finished matches with xG for/against, built from player rows."""
    fx_by_id = {fx["id"]: fx for fx in fixtures}
    xg = defaultdict(lambda: defaultdict(float))  # fixture -> team -> xG
    for rows in hist.values():
        for r in rows:
            rnd, fid, home, mins, pxg = r[0], r[1], r[3], r[4], r[6]
            fx = fx_by_id.get(fid)
            if not fx or rnd > last_gw or not mins:
                continue
            team = fx["team_h"] if home else fx["team_a"]
            xg[fid][team] += pxg
    out = defaultdict(list)
    for fid, d in xg.items():
        fx = fx_by_id[fid]
        h, a = fx["team_h"], fx["team_a"]
        rnd = fx.get("event") or 0
        out[h].append({"round": rnd, "for": d.get(h, 0.0), "against": d.get(a, 0.0), "opp": a, "home": True})
        out[a].append({"round": rnd, "for": d.get(a, 0.0), "against": d.get(h, 0.0), "opp": h, "home": False})
    return out


def team_strengths(bootstrap, fixtures, hist=None, last_gw=0):
    teams = {t["id"]: {"id": t["id"], "name": t["name"], "short": t["short_name"]} for t in bootstrap["teams"]}
    played = defaultdict(int)
    for fx in fixtures:
        if fx.get("finished"):
            played[fx["team_h"]] += 1
            played[fx["team_a"]] += 1
    # season totals: used for the plain xG/xGA per match columns and as a fallback
    xg_for, xg_against = defaultdict(float), defaultdict(float)
    for el in bootstrap["elements"]:
        xg_for[el["team"]] += f(el.get("expected_goals"))
        if el["element_type"] == 1:
            xg_against[el["team"]] += f(el.get("expected_goals_conceded"))
    for tid, t in teams.items():
        mp = played[tid]
        t["played"] = mp
        t["xg_pm"] = xg_for[tid] / mp if mp else None
        t["xga_pm"] = xg_against[tid] / mp if mp else None

    matches = team_matches(hist, fixtures, last_gw) if hist else {}
    if matches:
        all_for = [m["for"] for ms in matches.values() for m in ms]
        avg = sum(all_for) / len(all_for) if all_for else 1.35
        att = {t: avg for t in teams}
        dfn = {t: avg for t in teams}
        for _ in range(4):  # opponent-adjusted ratings, refined a few times
            new_att, new_def = {}, {}
            for tid in teams:
                na = da = nd = dd = 0.0
                for m in matches.get(tid, []):
                    w = recency(last_gw - m["round"])
                    adv = HOME_ADV if m["home"] else AWAY_ADV
                    na += w * m["for"] / (dfn[m["opp"]] / avg * adv)
                    da += w
                    nd += w * m["against"] / (att[m["opp"]] / avg * (2 - adv))
                    dd += w
                new_att[tid] = (na + avg * TEAM_PRIOR) / (da + TEAM_PRIOR)
                new_def[tid] = (nd + avg * TEAM_PRIOR) / (dd + TEAM_PRIOR)
            att, dfn = new_att, new_def
        for tid, t in teams.items():
            t["att"], t["def"] = att[tid], dfn[tid]
        avg_a = avg_d = avg
        mode = "recent"
    else:
        vals_a = [v["xg_pm"] for v in teams.values() if v["xg_pm"] is not None]
        vals_d = [v["xga_pm"] for v in teams.values() if v["xga_pm"] is not None]
        avg_a = sum(vals_a) / len(vals_a) if vals_a else 1.35
        avg_d = sum(vals_d) / len(vals_d) if vals_d else 1.35
        for v in teams.values():
            mp = v["played"]
            v["att"] = ((v["xg_pm"] or avg_a) * mp + avg_a * 3) / (mp + 3)
            v["def"] = ((v["xga_pm"] or avg_d) * mp + avg_d * 3) / (mp + 3)
        mode = "season"
    for v in teams.values():  # 100 = league average; higher attack / lower defence is better
        v["att_idx"] = round(100 * v["att"] / avg_a)
        v["def_idx"] = round(100 * v["def"] / avg_d)
    return teams, avg_a, avg_d, mode


def fixtures_by_team(fixtures, gws):
    out = defaultdict(lambda: defaultdict(list))  # team -> gw -> [(opp, home, difficulty)]
    for fx in fixtures:
        gw = fx.get("event")
        if gw in gws and not fx.get("finished"):
            out[fx["team_h"]][gw].append((fx["team_a"], True, fx.get("team_h_difficulty")))
            out[fx["team_a"]][gw].append((fx["team_h"], False, fx.get("team_a_difficulty")))
    return out


def availability(el, k):
    """Chance the player is available k gameweeks ahead (k=0 is the next GW)."""
    status = el.get("status", "a")
    chance = el.get("chance_of_playing_next_round")
    if status == "u":
        return 0.0
    if status == "a" and chance is None:
        return 1.0
    c = (chance / 100.0) if chance is not None else (0.0 if status in ("i", "s", "n") else 0.75)
    if status == "s":
        return c if k == 0 else 1.0
    return min(1.0, c + (1 - c) * min(1.0, k * 0.3))


# ----------------------------------------------------------------------------- players
def season_form(el, team_mp):
    """v1 fallback: season totals from bootstrap-static."""
    mp = max(team_mp, 1)
    minutes = f(el.get("minutes"))
    starts = f(el.get("starts"))
    weight = min(1.0, minutes / 450.0)
    dc90 = f(el.get("defensive_contribution_per_90"))
    if not dc90 and minutes:
        dc90 = f(el.get("defensive_contribution")) / minutes * 90
    return {
        "start_rate": min(1.0, starts / mp), "mins_pm": min(90.0, minutes / mp),
        "xg90": f(el.get("expected_goals_per_90")) * weight, "xa90": f(el.get("expected_assists_per_90")) * weight,
        "bonus90": (f(el.get("bonus")) / minutes * 90) if minutes else 0,
        "saves90": (f(el.get("saves")) / minutes * 90) if minutes else 0, "dc90": dc90,
        "recent": [], "source": "season",
    }


def recent_form(el, rows, team_fx, teams, avg_a, avg_d, last_gw):
    """Recency-weighted, opponent-adjusted rates from one player's match rows.

    team_fx: the player's team's finished matches [(round, fixture_id, opp, home)].
    A team match the player has no row for (not in the squad, injured) counts as 0 minutes.
    """
    by_fix = {r[1]: r for r in rows if r[0] <= last_gw}
    w_sum = st = mins = 0.0
    xg_n = xa_n = n90 = b_n = s_n = dc_n = 0.0
    recent = []
    for rnd, fid, opp, home in team_fx:
        w = recency(last_gw - rnd)
        r = by_fix.get(fid)
        m = r[4] if r else 0
        started = r[5] if r else 0
        w_sum += w
        st += w * min(1, started)
        mins += w * m
        if rnd > last_gw - 6:
            recent.append({"gw": rnd, "mins": m, "opp": teams[opp]["short"] if opp in teams else "?", "home": home})
        if not m:
            continue
        adv = HOME_ADV if home else AWAY_ADV
        opp_def = teams[opp]["def"] / avg_d if opp in teams else 1.0
        opp_att = teams[opp]["att"] / avg_a if opp in teams else 1.0
        g90 = m / 90.0
        xg_n += w * r[6] / (opp_def * adv)            # 1 xG against a strong defence counts for more
        xa_n += w * r[7] / (opp_def * adv)
        b_n += w * r[9]
        s_n += w * r[11] / max(opp_att * (2 - adv), 0.3)  # saves depend on how good the attack was
        dc_n += w * r[10]
        n90 += w * g90
    prior = season_form(el, len(team_fx))
    k = PRIOR_90S
    start_rate = st / w_sum if w_sum else 0.0
    last5 = [by_fix.get(fid) for _r, fid, _o, _h in team_fx[-5:]]
    started5 = [1 if (r and r[5]) else 0 for r in last5]
    if len(started5) >= 3 and all(started5[-3:]):
        # started the last three in a row: treat as nailed, whatever happened earlier
        start_rate = max(start_rate, 0.95 * sum(started5) / len(started5))
    return {
        "start_rate": start_rate,
        "mins_pm": mins / w_sum if w_sum else 0.0,
        "xg90": (xg_n + prior["xg90"] * k) / (n90 + k),
        "xa90": (xa_n + prior["xa90"] * k) / (n90 + k),
        "bonus90": (b_n + prior["bonus90"] * k) / (n90 + k),
        "saves90": (s_n + prior["saves90"] * k) / (n90 + k),
        "dc90": (dc_n + prior["dc90"] * k) / (n90 + k),
        "recent": recent[-6:], "source": "recent",
    }


def project(bootstrap, fixtures, horizon=5, hist=None):
    cur, nxt = gameweeks(bootstrap)
    start = nxt["id"] if nxt else (cur["id"] if cur else 1)
    last = max(e["id"] for e in bootstrap["events"])
    gws = list(range(start, min(last, start + horizon - 1) + 1))
    last_gw = last_finished_gw(bootstrap)
    teams, avg_a, avg_d, mode = team_strengths(bootstrap, fixtures, hist, last_gw)
    tfx = fixtures_by_team(fixtures, set(gws))

    finished_by_team = defaultdict(list)
    for fx in fixtures:
        if fx.get("finished") and (fx.get("event") or 0) <= last_gw:
            finished_by_team[fx["team_h"]].append((fx["event"], fx["id"], fx["team_a"], True))
            finished_by_team[fx["team_a"]].append((fx["event"], fx["id"], fx["team_h"], False))
    for v in finished_by_team.values():
        v.sort()

    players = {}
    for el in bootstrap["elements"]:
        pos = el["element_type"]
        if pos not in POS:
            continue
        t = el["team"]
        rows = (hist or {}).get(str(el["id"]))
        if rows is not None and finished_by_team.get(t):
            fm = recent_form(el, rows, finished_by_team[t], teams, avg_a, avg_d, last_gw)
        else:
            fm = season_form(el, teams[t]["played"])
        p60 = min(1.0, fm["start_rate"] * 0.92)
        p_any = min(1.0, fm["start_rate"] + (0.35 * (1 - fm["start_rate"]) if fm["mins_pm"] > 0 else 0))
        m = min(fm["mins_pm"], 90.0) / 90
        per_gw, detail = {}, {}
        for k, gw in enumerate(gws):
            total, parts = 0.0, []
            for opp, home, _diff in tfx[t].get(gw, []):
                own, other = teams[t], teams[opp]
                adv = HOME_ADV if home else AWAY_ADV
                opp_mult = (other["def"] / avg_d) * adv                       # how leaky is this opponent?
                lam_against = avg_a * (other["att"] / avg_a) * (own["def"] / avg_d) * (2 - adv)
                pts = p60 * 2 + (p_any - p60) * 1
                pts += fm["xg90"] * m * opp_mult * GOAL_PTS[pos]
                pts += fm["xa90"] * m * opp_mult * 3
                cs = math.exp(-lam_against)
                pts += cs * p60 * CS_PTS[pos]
                if pos in (1, 2):
                    pts -= (lam_against / 2) * p60
                if pos == 1:
                    pts += fm["saves90"] / 3 * m * (other["att"] / avg_a) * (2 - adv)
                if pos in DEFCON_THRESHOLD and fm["dc90"]:
                    p_dc = max(0.0, min(0.85, 0.5 * (fm["dc90"] / DEFCON_THRESHOLD[pos]) ** 3))
                    pts += 2 * p_dc * p60
                pts += fm["bonus90"] * m
                total += pts
                parts.append({"opp": other["short"], "home": home, "xp": round(pts, 2), "cs": round(cs, 2),
                              "opp_mult": round(opp_mult, 2)})
            avail = availability(el, k)
            per_gw[gw] = round(total * avail, 2)
            detail[gw] = parts
        weighted = sum(per_gw[g] * DECAY[i] for i, g in enumerate(gws))
        players[el["id"]] = {
            "xp": per_gw, "xp_next": per_gw.get(gws[0], 0.0) if gws else 0.0, "xp_h": round(weighted, 2),
            "form": {"start_rate": round(fm["start_rate"], 2), "mins_pm": round(fm["mins_pm"]),
                     "xg90": round(fm["xg90"], 2), "xa90": round(fm["xa90"], 2), "recent": fm["recent"],
                     "source": fm["source"]},
            "detail": detail,
        }
    return {"gws": gws, "players": players, "teams": teams, "mode": mode, "last_gw": last_gw}


def opponent_difficulty(teams, opp, home):
    """1 (easiest) to 5 (hardest), from the model's own form ratings rather than FPL's FDR."""
    order = sorted(teams, key=lambda t: teams[t].get("att_idx", 100) - teams[t].get("def_idx", 100))
    rank = order.index(opp) / max(len(order) - 1, 1)  # 0 = weakest, 1 = strongest
    score = 1 + rank * 4 + (0 if home else 0.6) - (0.3 if home else 0)
    return int(min(5, max(1, round(score))))


def fixture_strip(fixtures, team_id, gws, teams):
    """Short text like 'ARS(H) | CHE(A),liv(H) | -' for the next few GWs."""
    tfx = fixtures_by_team(fixtures, set(gws))
    cells = []
    for gw in gws:
        fx = tfx[team_id].get(gw, [])
        if not fx:
            cells.append({"gw": gw, "label": "-", "difficulty": None})
        else:
            cells.append({
                "gw": gw,
                "label": ", ".join(f"{teams[o]['short']}({'H' if h else 'A'})" for o, h, _ in fx),
                "difficulty": max(opponent_difficulty(teams, o, h) for o, h, _ in fx),
                "double": len(fx) > 1,
            })
    return cells
