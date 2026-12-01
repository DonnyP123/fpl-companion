"""Per-player match histories (element-summary), cached in the state file.

They only change when a gameweek finishes, so we refetch everything once per finished
gameweek (~550 calls, a couple of minutes) and reuse the cache on every other run.

Row format: [round, fixture, opponent, home(0/1), minutes, starts, xG, xA, xGC, bonus,
defensive_contribution, saves]
"""
from concurrent.futures import ThreadPoolExecutor

from model import f, last_finished_gw


def compact(h):
    return [
        h.get("round"), h.get("fixture"), h.get("opponent_team"), 1 if h.get("was_home") else 0,
        h.get("minutes", 0), h.get("starts", 1 if h.get("minutes", 0) >= 60 else 0),
        round(f(h.get("expected_goals")), 3), round(f(h.get("expected_assists")), 3),
        round(f(h.get("expected_goals_conceded")), 3), h.get("bonus", 0),
        h.get("defensive_contribution", 0) or 0, h.get("saves", 0),
    ]


def load(fpl, state, bootstrap, workers=4):
    last_gw = last_finished_gw(bootstrap)
    cache = state.get("hist") or {}
    if state.get("hist_gw") == last_gw and cache:
        return cache
    ids = [e["id"] for e in bootstrap["elements"] if (e.get("minutes") or 0) > 0]

    def one(pid):
        try:
            d = fpl.element_summary(pid)
            return pid, [compact(h) for h in d.get("history", []) if (h.get("round") or 0) <= last_gw]
        except Exception as e:  # keep whatever we had for this player
            print(f"history {pid} failed: {e}")
            return pid, cache.get(str(pid))

    out = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for pid, rows in ex.map(one, ids):
            if rows is not None:
                out[str(pid)] = rows
    if len(out) >= 0.8 * len(ids):  # only trust a mostly complete refresh
        state["hist"], state["hist_gw"] = out, last_gw
        return out
    print(f"history refresh incomplete ({len(out)}/{len(ids)}); keeping the previous cache")
    return cache or out
