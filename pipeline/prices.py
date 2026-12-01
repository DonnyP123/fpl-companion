"""Price-change predictor.

FPL doesn't publish its algorithm. We track each player's net transfers since their last
price change (from hourly snapshots of transfers_in_event / transfers_out_event) and compare
them to a threshold that grows with ownership:

    threshold = BASE + RATIO * owners

RATIO self-calibrates: whenever we see a real price change, we record the net transfers that
triggered it and take the median of recent observations.
"""
import statistics

DEFAULT_BASE = 12000
DEFAULT_RATIO = {"rise": 0.045, "fall": 0.035}
MAX_OBS = 200


def _owners(el, total_players):
    return float(el.get("selected_by_percent") or 0) / 100.0 * total_players


def _ratio(state, kind):
    obs = state.get("calib", {}).get(kind, [])
    if len(obs) >= 8:
        return max(0.005, statistics.median(obs))
    return DEFAULT_RATIO[kind]


def update(state, bootstrap, now_iso):
    """Update the running net-transfer state in place; return confirmed changes since last run."""
    ps = state.setdefault("prices", {})
    state.setdefault("prices_started", now_iso)
    calib = state.setdefault("calib", {"rise": [], "fall": []})
    total = bootstrap.get("total_players") or 10_000_000
    changes = []
    for el in bootstrap["elements"]:
        pid = str(el["id"])
        tin, tout = el.get("transfers_in_event", 0), el.get("transfers_out_event", 0)
        cost = el["now_cost"]
        prev = ps.get(pid)
        if prev is None:
            ps[pid] = {"cost": cost, "tin": tin, "tout": tout, "net": tin - tout, "since": now_iso}
            continue
        if tin < prev["tin"] or tout < prev["tout"]:  # the gameweek counters reset
            delta = tin - tout
        else:
            delta = (tin - prev["tin"]) - (tout - prev["tout"])
        net = prev["net"] + delta
        if cost != prev["cost"]:
            kind = "rise" if cost > prev["cost"] else "fall"
            owners = max(_owners(el, total), 1.0)
            trigger = abs(prev["net"]) if (prev["net"] > 0) == (kind == "rise") else 0
            if trigger > DEFAULT_BASE:
                calib[kind].append(round((trigger - DEFAULT_BASE) / owners, 5))
                calib[kind] = calib[kind][-MAX_OBS:]
            changes.append({"id": el["id"], "old": prev["cost"], "new": cost, "kind": kind, "at": now_iso})
            net = delta if (delta > 0) == (kind == "rise") else 0  # transfers after the change carry on
            prev["since"] = now_iso
        prev.update({"cost": cost, "tin": tin, "tout": tout, "net": net})
    log = state.setdefault("price_changes", [])
    log.extend(changes)
    state["price_changes"] = log[-400:]
    return changes


def predictions(state, bootstrap):
    total = bootstrap.get("total_players") or 10_000_000
    ps = state.get("prices", {})
    out = []
    for el in bootstrap["elements"]:
        p = ps.get(str(el["id"]))
        if not p:
            continue
        net = p["net"]
        kind = "rise" if net >= 0 else "fall"
        owners = _owners(el, total)
        threshold = DEFAULT_BASE + _ratio(state, kind) * owners
        progress = net / threshold if threshold else 0
        out.append({"id": el["id"], "net": net, "progress": round(progress, 3),
                    "kind": kind, "owners": int(owners)})
    return out
