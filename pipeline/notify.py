"""Work out which alerts to send, de-duplicate them, and deliver them by Web Push."""
import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def price(cost):
    return f"£{cost / 10:.1f}m"


def build_alerts(ctx, state, now):
    cfg = ctx["config"]["notifications"]
    els = ctx["elements"]
    watch = ctx["watch"]  # pid -> "owned" / "suggested"
    alerts = []

    # 1. price changes that look likely tonight, for players you own or are told to buy
    threshold = cfg.get("price_progress_alert", 0.9)
    day = now.astimezone(ZoneInfo("Europe/London")).date().isoformat()
    started = state.get("prices_started")
    warmed_up = started and (now - datetime.fromisoformat(started)) >= timedelta(hours=20)
    close = sorted((pid for pid in watch if abs(ctx["price_pred"].get(pid, {}).get("progress", 0)) >= threshold),
                   key=lambda pid: -abs(ctx["price_pred"][pid]["progress"]))[:3]
    for pid, why in ((p, watch[p]) for p in close) if warmed_up else []:
        p = ctx["price_pred"].get(pid)
        if not p or abs(p["progress"]) < threshold:
            continue
        rising = p["progress"] > 0
        verb = "rise" if rising else "fall"
        tip = ""
        if why == "suggested" and rising:
            tip = " Buy before tonight's change if you're making the move."
        elif why == "owned" and not rising:
            tip = " Sell before tonight's change if you were planning to."
        alerts.append({
            "key": f"price:{pid}:{verb}:{day}", "kind": "price", "urgent": True,
            "title": f"{els[pid]['web_name']} likely to {verb} tonight",
            "body": f"{why.capitalize()} · {price(els[pid]['now_cost'])} · {int(abs(p['progress']) * 100)}% of the way.{tip}",
        })

    # 2. confirmed changes since the last run - one notification, however many changed
    changed = [c for c in ctx["price_changes"] if c["id"] in watch]
    if len(changed) == 1:
        c = changed[0]
        alerts.append({
            "key": f"change:{c['id']}:{c['at']}", "kind": "price", "urgent": False,
            "title": f"{els[c['id']]['web_name']} {'rose' if c['kind'] == 'rise' else 'fell'} to {price(c['new'])}",
            "body": f"{watch[c['id']].capitalize()} player, was {price(c['old'])}.",
        })
    elif changed:
        ups = [c for c in changed if c["kind"] == "rise"]
        downs = [c for c in changed if c["kind"] == "fall"]
        fmt_ = lambda cs: ", ".join(f"{els[c['id']]['web_name']} {price(c['new'])}" for c in cs)  # noqa: E731
        body = " ".join(x for x in (f"Up: {fmt_(ups)}." if ups else "", f"Down: {fmt_(downs)}." if downs else "") if x)
        alerts.append({"key": f"changes:{changed[0]['at']}", "kind": "price", "urgent": False,
                       "title": f"{len(changed)} of your players changed price", "body": body})

    # 3. deadline reminders
    nxt = ctx["next_event"]
    if nxt:
        dl = datetime.fromisoformat(nxt["deadline_time"].replace("Z", "+00:00"))
        rec = ctx.get("advice_summary", "")
        left = dl - now
        # runs are only every few hours, so remind in the tightest window we've reached
        windows = sorted(cfg.get("deadline_reminders_hours", [24, 12]))
        due = next((h for h in windows if timedelta(0) < left <= timedelta(hours=h)), None)
        if due is not None:
            hrs = max(1, int(left.total_seconds() // 3600))
            alerts.append({
                "key": f"deadline:{nxt['id']}:{due}", "kind": "deadline", "urgent": True,
                "title": f"GW{nxt['id']} deadline in {hrs}h",
                "body": rec or "Check your team before the deadline.",
            })

    # 4. rivals' moves once a deadline has passed
    gw = ctx["last_started_gw"]
    moves = ctx.get("rival_moves_summary")
    if gw and moves:
        alerts.append({"key": f"rivals:{gw}", "kind": "rivals", "urgent": False,
                       "title": f"GW{gw}: what your rivals did", "body": moves})
    return alerts


def in_quiet_hours(now, cfg):
    q = cfg.get("quiet_hours_local")
    if not q:
        return False
    local = now.astimezone(ZoneInfo(cfg.get("timezone", "UTC")))
    start, end = q
    h = local.hour
    return (start <= h < end) if start < end else (h >= start or h < end)


def deliver(alerts, state, now, cfg, dry_run=False):
    sent = state.setdefault("sent", {})
    feed = state.setdefault("feed", [])
    quiet = in_quiet_hours(now, cfg)
    subs = load_subscriptions()
    delivered = []
    for a in alerts:
        if a["key"] in sent:
            continue
        if quiet and not a["urgent"]:
            continue  # try again after quiet hours
        ok = True
        if subs and not dry_run:
            ok = any(push(s, a) for s in subs)
        if ok:
            sent[a["key"]] = now.isoformat()
            feed.insert(0, {"title": a["title"], "body": a["body"], "kind": a["kind"], "at": now.isoformat()})
            delivered.append(a)
    cutoff = (now - timedelta(days=30)).isoformat()
    state["sent"] = {k: v for k, v in sent.items() if v >= cutoff}
    state["feed"] = feed[:60]
    return delivered


def load_subscriptions():
    raw = os.environ.get("PUSH_SUBSCRIPTION", "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        print("PUSH_SUBSCRIPTION is not valid JSON - skipping push")
        return []
    return data if isinstance(data, list) else [data]


def push(sub, alert):
    key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    if not key:
        print("VAPID_PRIVATE_KEY missing - skipping push")
        return False
    from py_vapid import Vapid
    from pywebpush import webpush
    subject = (os.environ.get("VAPID_SUBJECT") or "").strip()
    if not subject.startswith(("mailto:", "https://")):
        subject = "mailto:fpl-companion@users.noreply.github.com"
    try:
        vapid = Vapid.from_raw(key.encode())
        webpush(
            subscription_info=sub,
            data=json.dumps({"title": alert["title"], "body": alert["body"], "kind": alert["kind"]}),
            vapid_private_key=vapid,
            vapid_claims={"sub": subject},
            ttl=6 * 3600,
        )
        return True
    except Exception as e:  # a notification problem must never stop the data update
        print("push failed:", type(e).__name__, e)
        return False
