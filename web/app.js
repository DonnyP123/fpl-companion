// FPL Companion - a single-file vanilla JS app. Data comes from data/*.json, rebuilt hourly.
const D = {};
const state = { tab: localStorage.getItem('tab') || 'home', statsView: 'attack', statsPos: 'ALL', statsSort: 'xgi90',
  statsDir: -1, statsQ: '', statsMaxPrice: '', statsMinMins: 270, pricesView: 'watched', rival: null, league: 0,
  statsMode: 'players' };

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = (c) => (c == null ? '–' : `£${(c / 10).toFixed(1)}m`);
const fmt = (n, d = 1) => (n == null || isNaN(n) ? '–' : Number(n).toFixed(d));
const sign = (n, d = 1) => (n > 0 ? '+' : '') + fmt(n, d);

async function load() {
  const files = ['meta', 'players', 'teams', 'my_team', 'prices', 'rivals', 'leagues', 'alerts', 'status'];
  const res = await Promise.all(files.map((f) => fetch(`data/${f}.json?t=${Date.now()}`).then((r) => (r.ok ? r.json() : null)).catch(() => null)));
  files.forEach((f, i) => (D[f] = res[i]));
  if (!D.meta) {
    $('#view').innerHTML = `<div class="card empty">No data yet. Tap ↻ to run the first update, or wait for the next scheduled one (08:30 and 20:30).<br><br><span class="small">If this persists, check the Actions tab on GitHub.</span></div>`;
    return;
  }
  const P = {};
  const fields = D.players.fields;
  for (const r of D.players.rows) {
    const o = {};
    fields.forEach((f, i) => (o[f] = r[i]));
    P[o.id] = o;
  }
  D.P = P;
  D.teamById = Object.fromEntries((D.teams || []).map((t) => [t.id, t]));
  D.rivalById = Object.fromEntries((D.rivals?.teams || []).map((t) => [t.id, t]));
  header();
  render();
}

const pname = (id) => D.P[id]?.name ?? `#${id}`;
const pteam = (id) => D.P[id]?.team ?? '';
const tname = (id) => D.rivalById[id]?.name ?? id;

function header() {
  $('#teamName').textContent = D.meta.my_team || 'FPL Companion';
  const upd = new Date(D.meta.generated_at);
  let s = `Updated ${upd.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
  if (D.meta.live) s = `GW${D.meta.current_gw} live · ` + s;
  if (D.meta.deadline) s = `GW${D.meta.next_gw} deadline ${countdown(D.meta.deadline)} · ` + s;
  $('#subline').textContent = s;
}

function countdown(iso) {
  const ms = new Date(iso) - Date.now();
  if (ms <= 0) return 'passed';
  const h = Math.floor(ms / 36e5), d = Math.floor(h / 24);
  return d >= 1 ? `in ${d}d ${h % 24}h` : `in ${h}h ${Math.floor((ms % 36e5) / 6e4)}m`;
}

function fixtures(cells) {
  return `<div class="fx">${(cells || []).map((c) => c.difficulty == null
    ? `<span class="blank">GW${c.gw} –</span>`
    : `<span class="d${c.difficulty}${c.double ? ' dbl' : ''}">${esc(c.label)}</span>`).join('')}</div>`;
}

function progressBar(p) {
  const v = Math.min(1, Math.abs(p || 0));
  return `<div class="bar ${p >= 0 ? 'rise' : 'fall'}"><i style="width:${(v * 100).toFixed(0)}%"></i></div>`;
}

function statusPill(p) {
  if (!p) return '';
  if (p.status === 'a') return '';
  const cls = p.status === 'd' ? 'warn' : 'bad';
  return `<span class="pill ${cls}" title="${esc(p.news)}">${esc(p.news?.split(' - ')[0] || p.status)}</span>`;
}

// ---------------------------------------------------------------- Home
function home() {
  const adv = D.my_team?.advice;
  const watched = (D.prices?.watched || []).filter((w) => Math.abs(w.progress) >= 0.6);
  const comb = D.leagues?.combined || [];
  const meIdx = comb.findIndex((c) => c.is_me);
  let h = '';

  if (watched.length) {
    h += `<div class="card flag"><h2>Price alerts for your players <small>flagged</small></h2>`;
    h += watched.map((w) => priceRow(w, true)).join('');
    h += `</div>`;
  }

  if (adv) {
    const rec = adv.recommendation;
    h += `<div class="card"><h2>This week <small>${adv.free_transfers} FT · ${money(adv.bank)} ITB</small></h2>`;
    if (rec.moves.length) {
      h += rec.moves.map(moveRow).join('');
      h += `<div class="small muted">+${fmt(rec.gain)} xP over ${D.my_team.gws.length} GWs${rec.hits ? ` · −${rec.hits * 4} hit` : ''}</div>`;
    } else {
      h += `<div>Roll your transfer <span class="muted small">(nothing beats banking it)</span></div>`;
    }
    const c = adv.captain || [];
    if (c.length) h += `<div style="margin-top:10px">Captain <b>${esc(pname(c[0].id))}</b> <span class="muted small">${fmt(c[0].xp)} xP · alt ${c.slice(1).map((x) => esc(pname(x.id))).join(', ')}</span></div>`;
    h += `</div>`;
  }

  if (comb.length) {
    h += `<div class="card"><h2>Rivals <small>${meIdx >= 0 ? `you're ${ordinal(meIdx + 1)} of ${comb.length}` : ''}</small></h2>`;
    h += comb.map((c, i) => `<div class="row"><div class="num muted" style="width:18px">${i + 1}</div>
      <div class="grow"><div class="name" style="${c.is_me ? 'color:var(--accent)' : ''}">${esc(c.team)}</div>
      <div class="meta">${c.live ? `live ${c.live.live_points}` : `GW ${c.gw}`} · ${c.ft} FT · ${c.chips_left.length ? esc(c.chips_left.join(', ')) : 'no chips'}</div></div>
      <div class="num"><div><b>${c.live_total}</b></div><div class="small ${c.live_gap > 0 ? 'down' : c.live_gap < 0 ? 'up' : 'muted'}">${c.is_me ? '' : sign(c.live_gap, 0)}</div></div></div>`).join('');
    h += `</div>`;
  }

  const al = D.alerts || [];
  h += `<div class="card"><h2>Recent alerts</h2>${al.length ? al.slice(0, 6).map((a) => `<div class="row"><div class="grow"><div class="name">${esc(a.title)}</div><div class="meta">${esc(a.body)}</div></div><div class="small muted">${ago(a.at)}</div></div>`).join('') : '<div class="muted small">Nothing yet.</div>'}</div>`;
  return h;
}

const ordinal = (n) => n + (['th', 'st', 'nd', 'rd'][(n % 100 - 20) % 10] || ['th', 'st', 'nd', 'rd'][n % 100] || 'th');
function ago(iso) {
  const m = Math.round((Date.now() - new Date(iso)) / 6e4);
  return m < 60 ? `${m}m` : m < 1440 ? `${Math.round(m / 60)}h` : `${Math.round(m / 1440)}d`;
}

function moveRow(m) {
  return `<div class="move"><span class="out">${esc(pname(m.out))}</span><span class="arrow">→</span>
    <span class="in">${esc(pname(m.in))}</span><span class="muted small">${esc(pteam(m.in))} ${money(D.P[m.in]?.price)}</span>
    <span class="grow"></span><span class="small up">+${fmt(m.gain)}</span></div>`;
}

function priceRow(w, showWhy) {
  const p = D.P[w.id];
  if (!p) return '';
  const pct = Math.round(Math.abs(w.progress) * 100);
  return `<div class="row"><div class="grow"><div class="name">${esc(p.name)} ${showWhy && w.why ? `<span class="pill ${w.why}">${w.why}</span>` : ''}</div>
    <div class="meta">${esc(p.team)} · ${p.pos} · ${money(p.price)} · ${p.own.toFixed(1)}% owned</div></div>
    ${progressBar(w.progress)}<div class="num small ${w.progress >= 0 ? 'up' : 'down'}" style="width:44px">${w.progress >= 0 ? '▲' : '▼'}${pct}%</div></div>`;
}

// ---------------------------------------------------------------- My team
function team() {
  const mt = D.my_team;
  if (!mt?.squad?.length) return `<div class="card empty">Squad not available yet.</div>`;
  const adv = mt.advice;
  const gws = mt.gws;
  const xi = new Set(adv?.lineup?.xi || []);
  const capId = adv?.captain?.[0]?.id;
  const order = { GK: 0, DEF: 1, MID: 2, FWD: 3 };
  const rows = [...mt.squad].sort((a, b) => (xi.has(b.id) - xi.has(a.id)) || order[a.pos] - order[b.pos]);
  const eo = Object.fromEntries((mt.eo || []).map((e) => [e.id, e]));
  let h = `<div class="card"><div class="kpis">
    <div class="kpi"><div class="v">${mt.free_transfers}</div><div class="k">free transfers</div></div>
    <div class="kpi"><div class="v">${money(mt.bank)}</div><div class="k">in the bank</div></div>
    <div class="kpi"><div class="v">${money(mt.value)}</div><div class="k">team value</div></div></div></div>`;

  h += `<div class="card"><h2>Squad <small>xP next · next ${gws.length} GWs</small></h2>`;
  let benchStarted = false;
  for (const s of rows) {
    const p = D.P[s.id] || {};
    if (!xi.has(s.id) && !benchStarted) { benchStarted = true; h += `<div class="small muted" style="padding-top:10px">Bench</div>`; }
    const e = eo[s.id];
    const rivalNote = e ? `${e.owned_by.length}/6 rivals own${e.captained_by.length ? `, ${e.captained_by.length} captained` : ''}` : '';
    h += `<div class="row"><div class="grow">
      <div class="name">${esc(p.name)}${s.id === capId ? ' <span class="pill suggested">C</span>' : ''} ${statusPill(p)}</div>
      <div class="meta">${s.pos} · ${esc(p.team)} · ${money(s.price)}${s.sell != null && s.sell !== s.price ? ` (sell ${money(s.sell)})` : ''} · ${rivalNote}</div>
      ${formLine(s)}${fixtures(s.fixtures)}</div>
      <div class="num"><div><b>${fmt(s.xp?.[gws[0]])}</b></div><div class="small muted">${fmt(s.xp_h)}</div>
      ${Math.abs(s.price_progress) >= 0.5 ? `<div class="small ${s.price_progress > 0 ? 'up' : 'down'}">${s.price_progress > 0 ? '▲' : '▼'}${Math.round(Math.abs(s.price_progress) * 100)}%</div>` : ''}</div></div>`;
  }
  h += `</div>`;

  if (adv) {
    h += `<div class="card"><h2>Transfer options <small>xP gain, ${gws.length} GWs</small></h2>`;
    h += adv.plans.map((pl) => `<div class="row"><div class="grow"><div class="name">${pl.transfers === 0 ? 'Roll' : `${pl.transfers} transfer${pl.transfers > 1 ? 's' : ''}`}${pl === adv.recommendation || JSON.stringify(pl) === JSON.stringify(adv.recommendation) ? ' <span class="pill suggested">best</span>' : ''}</div>
      <div class="meta">${pl.moves.map((m) => `${esc(pname(m.out))} → ${esc(pname(m.in))}`).join(', ') || 'bank the free transfer'}${pl.hits ? ` · −${pl.hits * 4}` : ''}</div></div>
      <div class="num">${sign(pl.net)}</div></div>`).join('');
    h += `<div class="small muted" style="margin:10px 0 4px">Best single moves</div>${adv.singles.slice(0, 8).map(moveRow).join('')}</div>`;

    const ch = adv.chips;
    h += `<div class="card"><h2>Chip planner <small>${ch.half === 1 ? '1st set ends GW19' : '2nd set'}</small></h2>`;
    h += `<div class="small muted" style="margin-bottom:6px">Available now: ${Object.entries(ch.available).filter(([, v]) => v).map(([k]) => ({ wildcard: 'Wildcard', freehit: 'Free Hit', bboost: 'Bench Boost', '3xc': 'Triple Captain' }[k])).join(', ') || 'none in this half'}</div>`;
    h += ch.recommendations.map((r) => `<div class="row"><div class="grow"><div class="name">${esc(r.chip)}</div><div class="meta">${esc(r.why)}</div></div><div class="num">${r.gw ? `GW${r.gw}` : '–'}</div></div>`).join('') || '<div class="muted small">No chips left in this half.</div>';
    const special = ch.gameweeks.filter((g) => g.doubles || g.blanks);
    if (special.length) {
      h += `<div class="small muted" style="margin:10px 0 4px">Doubles and blanks</div>`;
      h += special.map((g) => `<div class="row"><div class="grow">GW${g.gw}</div><div class="small">${g.doubles ? `<span class="pill warn">${g.doubles} teams double</span> ` : ''}${g.blanks ? `<span class="pill bad">${g.blanks} teams blank</span>` : ''}</div><div class="num small muted" style="width:90px">you: ${g.squad_doubles}D ${g.squad_blanks}B</div></div>`).join('');
    }
    h += `</div>`;
  }

  if (mt.threats?.length) {
    h += `<div class="card"><h2>Rivals' players you don't own <small>threats</small></h2>`;
    h += mt.threats.map((t) => `<div class="row"><div class="grow"><div class="name">${esc(pname(t.id))}</div><div class="meta">${esc(pteam(t.id))} · ${money(D.P[t.id]?.price)} · ${t.owned_by.map(tname).map(esc).join(', ')}</div></div><div class="num">${t.owned_by.length}/6</div></div>`).join('');
    h += `</div>`;
  }
  return h;
}

function formLine(s) {
  const f = s.form || {};
  const r = f.recent || [];
  if (!r.length) return '';
  const st = r.slice(-5).map((x) => (x.mins >= 60 ? '●' : x.mins > 0 ? '◐' : '○')).join('');
  const nx = (s.next || []).map((n) => `${esc(n.opp)}(${n.home ? 'H' : 'A'}) ${fmt(n.xp)}`).join(', ');
  return `<div class="meta">Last 5: <span title="● 60+ mins ◐ sub ○ didn't play">${st}</span> · ${f.mins_pm} min avg · start ${Math.round((f.start_rate || 0) * 100)}%${nx ? ` · next: ${nx}` : ''}</div>`;
}

// ---------------------------------------------------------------- Stats
const STAT_VIEWS = {
  attack: [['xg90_adj', 'xG/90 form', 2], ['xa90_adj', 'xA/90 form', 2], ['xgi90', 'xGI/90 season', 2], ['g', 'G', 0], ['g_minus_xg', 'G−xG', 1], ['a_minus_xa', 'A−xA', 1]],
  defence: [['xgc90', 'xGC/90', 2], ['xgc', 'xGC', 1], ['mins', 'Mins', 0], ['pts', 'Pts', 0]],
  projection: [['xp_next', 'xP next', 1], ['xp_h', 'xP 5GW', 1], ['start_rate', 'Start%', 0], ['mins_recent', 'Mins', 0], ['price', '£', 1], ['own', 'Own%', 1]],
};

function stats() {
  let h = `<div class="seg">${['players', 'teams'].map((m) => `<button data-statsmode="${m}" class="${state.statsMode === m ? 'on' : ''}">${m === 'players' ? 'Players' : 'Teams (xG / xGA)'}</button>`).join('')}</div>`;
  if (state.statsMode === 'teams') return h + teamsTable();
  h += `<div class="seg">${Object.keys(STAT_VIEWS).map((v) => `<button data-statsview="${v}" class="${state.statsView === v ? 'on' : ''}">${v[0].toUpperCase() + v.slice(1)}</button>`).join('')}</div>`;
  h += `<div class="controls">
    <select id="fPos">${['ALL', 'GK', 'DEF', 'MID', 'FWD'].map((p) => `<option ${state.statsPos === p ? 'selected' : ''}>${p}</option>`).join('')}</select>
    <input id="fMax" inputmode="decimal" placeholder="Max £m" value="${esc(state.statsMaxPrice)}">
    <input id="fQ" placeholder="Search" value="${esc(state.statsQ)}"></div>`;
  const cols = STAT_VIEWS[state.statsView];
  let rows = Object.values(D.P).filter((p) => p.mins >= state.statsMinMins || state.statsView === 'projection');
  if (state.statsPos !== 'ALL') rows = rows.filter((p) => p.pos === state.statsPos);
  if (state.statsView === 'defence' && state.statsPos === 'ALL') rows = rows.filter((p) => p.pos === 'GK' || p.pos === 'DEF');
  const mx = parseFloat(state.statsMaxPrice);
  if (!isNaN(mx)) rows = rows.filter((p) => p.price <= mx * 10);
  if (state.statsQ) rows = rows.filter((p) => (p.name + p.team).toLowerCase().includes(state.statsQ.toLowerCase()));
  const key = cols.some((c) => c[0] === state.statsSort) ? state.statsSort : cols[0][0];
  const dir = state.statsView === 'defence' && key.startsWith('xgc') && state.statsDir === -1 && !state._userSorted ? 1 : state.statsDir;
  rows.sort((a, b) => (a[key] - b[key]) * dir);
  const owned = new Set((D.my_team?.squad || []).map((s) => s.id));
  h += `<div class="card"><div class="small muted" style="margin-bottom:6px">${rows.length} players${state.statsView !== 'projection' ? ` · min ${state.statsMinMins} mins` : ''} · tap a column to sort</div><div class="tablewrap"><table><thead><tr><th>Player</th>${cols.map(([k, l]) => `<th data-sort="${k}" class="${k === key ? 'sorted' : ''}">${l}${k === key ? (dir < 0 ? '↓' : '↑') : ''}</th>`).join('')}</tr></thead><tbody>`;
  h += rows.slice(0, 150).map((p) => `<tr class="${owned.has(p.id) ? 'me' : ''}"><td>${esc(p.name)} <span class="muted small">${esc(p.team)} ${p.pos}</span></td>${cols.map(([k, , d]) => `<td class="${k.includes('minus') ? (p[k] > 0.5 ? 'up' : p[k] < -0.5 ? 'down' : '') : ''}">${k === 'price' ? (p.price / 10).toFixed(1) : k === 'start_rate' ? Math.round(p[k] * 100) : fmt(p[k], d)}</td>`).join('')}</tr>`).join('');
  h += `</tbody></table></div><div class="small muted" style="margin-top:8px">G−xG above 0 = scoring more than chances suggest (may cool off). Below 0 = due a goal.</div></div>`;
  return h;
}

function teamsTable() {
  const t = [...(D.teams || [])].sort((a, b) => (a.xga_pm ?? 9) - (b.xga_pm ?? 9));
  t.sort((a, b) => (a.def_idx ?? 100) - (b.def_idx ?? 100));
  let h = `<div class="card"><h2>Teams <small>sorted by best defence</small></h2><div class="tablewrap"><table><thead><tr><th>Team</th><th>Att</th><th>Def</th><th>xG</th><th>xGA</th><th class="l">Next fixtures</th></tr></thead><tbody>`;
  h += t.map((x) => `<tr><td>${esc(x.short)}</td><td class="${x.att_idx > 110 ? 'up' : x.att_idx < 90 ? 'down' : ''}">${x.att_idx ?? '–'}</td><td class="${x.def_idx < 90 ? 'up' : x.def_idx > 110 ? 'down' : ''}">${x.def_idx ?? '–'}</td><td>${fmt(x.xg_pm, 2)}</td><td>${fmt(x.xga_pm, 2)}</td><td class="l">${fixtures(x.fixtures)}</td></tr>`).join('');
  return h + `</tbody></table></div><div class="small muted" style="margin-top:8px">Att and Def are form ratings (100 = league average), weighted to recent matches and adjusted for opponents. High Att = dangerous; low Def = hard to score against. xG and xGA are plain season averages per match.</div></div>`;
}

// ---------------------------------------------------------------- Prices
function pricesTab() {
  const pr = D.prices;
  if (!pr) return `<div class="card empty">No price data yet.</div>`;
  const since = new Date(pr.tracking_since);
  const hours = (Date.now() - since) / 36e5;
  let h = '';
  if (hours < 24) h += `<div class="card small muted">Price tracking started ${ago(pr.tracking_since)} ago. Predictions get more reliable after a few days of snapshots and as real changes are observed. Updates run at 08:30 and 20:30, so the evening one is your warning before the overnight price changes.</div>`;
  h += `<div class="seg">${[['watched', 'Your players'], ['risers', 'Risers'], ['fallers', 'Fallers'], ['changes', 'Changes']].map(([k, l]) => `<button data-pricesview="${k}" class="${state.pricesView === k ? 'on' : ''}">${l}</button>`).join('')}</div>`;
  h += `<div class="card">`;
  if (state.pricesView === 'watched') {
    h += `<h2>Owned and suggested <small>sorted by how close</small></h2>` + pr.watched.map((w) => priceRow(w, true)).join('');
  } else if (state.pricesView === 'changes') {
    h += `<h2>Confirmed changes</h2>` + (pr.recent_changes.length ? pr.recent_changes.map((c) => `<div class="row"><div class="grow"><div class="name">${esc(pname(c.id))}</div><div class="meta">${esc(pteam(c.id))} · ${new Date(c.at).toLocaleDateString()}</div></div><div class="num ${c.kind === 'rise' ? 'up' : 'down'}">${money(c.old)} → ${money(c.new)}</div></div>`).join('') : '<div class="muted small">None seen yet.</div>');
  } else {
    const list = pr[state.pricesView];
    const watch = Object.fromEntries(pr.watched.map((w) => [w.id, w.why]));
    h += `<h2>${state.pricesView === 'risers' ? 'Most likely to rise' : 'Most likely to fall'}</h2>` + list.map((w) => priceRow({ ...w, why: watch[w.id] }, true)).join('');
  }
  h += `</div><div class="small muted" style="padding:0 4px">Estimates from net transfers since each player's last change, compared with an ownership-based threshold. Calibrated on ${pr.calibration.rise_obs} rises and ${pr.calibration.fall_obs} falls so far. FPL doesn't publish its formula.</div>`;
  return h;
}

// ---------------------------------------------------------------- Rivals
function rivalsTab() {
  const lg = D.leagues;
  const views = [['combined', 'My rivals'], ...(lg?.leagues || []).map((l, i) => [`lg${i}`, l.name])];
  const cur = state.rivalView || 'combined';
  let h = `<div class="seg">${views.map(([k, l]) => `<button data-rivalview="${k}" class="${cur === k ? 'on' : ''}">${esc(l)}</button>`).join('')}</div>`;
  if (cur !== 'combined') {
    const l = lg.leagues[Number(cur.slice(2))];
    h += `<div class="card"><h2>${esc(l.name)} <small>${l.standings.length} teams</small></h2><div class="tablewrap"><table><thead><tr><th>Team</th><th>GW</th><th>Total</th><th>±</th></tr></thead><tbody>`;
    h += l.standings.map((s) => `<tr class="${s.entry === lg.me ? 'me' : ''}"><td>${s.rank}. ${esc(s.team)}<div class="small muted">${esc(s.manager)}</div></td><td>${s.gw}</td><td><b>${s.total}</b></td><td class="${s.last_rank > s.rank ? 'up' : s.last_rank < s.rank ? 'down' : 'muted'}">${s.last_rank > s.rank ? '▲' : s.last_rank < s.rank ? '▼' : '·'}</td></tr>`).join('');
    return h + `</tbody></table></div></div>`;
  }
  const comb = lg?.combined || [];
  h += `<div class="card"><h2>Combined table ${D.meta.live ? '<small>live</small>' : ''}</h2><div class="tablewrap"><table><thead><tr><th>Team</th><th>${D.meta.live ? 'Live' : 'GW'}</th><th>Total</th><th>Gap</th><th>FT</th><th>Value</th></tr></thead><tbody>`;
  h += comb.map((c) => `<tr class="${c.is_me ? 'me' : ''}" data-rival="${c.id}"><td>${esc(c.team)}<div class="small muted">${c.chips_left.length ? esc(c.chips_left.join(', ')) : 'no chips left'}</div></td><td>${c.live ? c.live.live_points : c.gw}</td><td><b>${c.live_total}</b></td><td>${c.is_me ? '–' : sign(c.live_gap, 0)}</td><td>${c.ft}</td><td>${money(c.value)}</td></tr>`).join('');
  h += `</tbody></table></div><div class="small muted" style="margin-top:6px">Tap a team for its weekly log.</div></div>`;

  const rid = state.rival || D.rivals?.teams?.find((t) => t.id !== D.rivals.me)?.id;
  const r = D.rivalById[rid];
  if (!r) return h;
  h += `<div class="seg">${D.rivals.teams.map((t) => `<button data-rival="${t.id}" class="${t.id === rid ? 'on' : ''}">${esc(t.name)}</button>`).join('')}</div>`;
  const pred = D.rivals.predicted?.[rid];
  if (pred && rid !== D.rivals.me) {
    h += `<div class="card"><h2>Predicted moves <small>before GW${D.meta.next_gw} deadline</small></h2>`;
    h += pred.notes.map((n) => `<div class="pill warn" style="margin:0 6px 8px 0">${esc(n)}</div>`).join('');
    h += pred.sells.length ? pred.sells.map((s) => `<div class="row"><div class="grow"><div class="name"><span class="down">${esc(pname(s.out))}</span> ${s.you_own ? '<span class="pill owned">you own</span>' : ''}</div><div class="meta">${s.reasons.map(esc).join(' · ')}</div><div class="meta">likely in: ${s.likely_in.map((i) => `<b>${esc(pname(i))}</b>`).join(', ')}</div></div></div>`).join('') : '<div class="muted small">No obvious moves needed.</div>';
    h += `</div>`;
  }
  h += `<div class="card"><h2>${esc(r.name)} <small>${esc(r.manager)} · ${r.free_transfers} FT · ${money(r.bank)} ITB</small></h2>`;
  h += `<div class="small muted" style="margin-bottom:6px">Chips used: ${r.chips.used.map((c) => `${esc(c.name)} GW${c.gw}`).join(', ') || 'none'}</div>`;
  h += [...r.weeks].reverse().map((w) => `<div class="week"><div class="hd"><span>GW${w.gw} ${w.chip ? `<span class="pill warn">${esc(w.chip)}</span>` : ''}</span><span>${w.points} pts <span class="muted small">· ${w.total}</span></span></div>
    <div class="small">${w.transfers.length ? w.transfers.map((t) => `<span class="down">${esc(pname(t.out))}</span> → <span class="up">${esc(pname(t.in))}</span>`).join(' · ') : '<span class="muted">No transfers</span>'}${w.hits ? ` <span class="pill bad">−${w.hits}</span>` : ''}</div>
    <div class="small muted">C ${esc(pname(w.captain))}${w.captain_pts != null ? ` ${w.captain_pts} pts` : ''} · bench ${w.bench_pts ?? '–'} · ${w.overall_rank ? `OR ${Number(w.overall_rank).toLocaleString()}` : ''}</div></div>`).join('');
  return h + `</div>`;
}

// ---------------------------------------------------------------- Settings / notifications
async function settings() {
  const supported = 'serviceWorker' in navigator && 'PushManager' in window;
  const standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone;
  const key = D.meta?.vapid_public_key;
  let h = `<h2 style="margin-top:0">Notifications</h2>`;
  if (!standalone) h += `<p class="small">On iPhone, notifications only work once this app is on your Home Screen: tap <b>Share</b> → <b>Add to Home Screen</b>, then open it from there.</p>`;
  if (!supported) h += `<p class="small down">This browser doesn't support Web Push.</p>`;
  else if (!key) h += `<p class="small warn">Notifications aren't set up yet: add the VAPID keys on GitHub first (see the setup guide).</p>`;
  else {
    h += `<p class="small">Turn on notifications, then copy the code below into the <b>PUSH_SUBSCRIPTION</b> secret on GitHub.</p><button class="btn" id="enablePush">Enable notifications</button><div id="subOut"></div>`;
  }
  const tok = getToken();
  h += `<h2>Update now button</h2><p class="small">${tok ? '<span class="up">Key saved on this phone.</span> ' : ''}The ↻ button starts an update straight away. It needs a GitHub key that can only run this app's update:</p>
    <ol class="small" style="padding-left:18px;margin:0 0 8px"><li>In Safari, open <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener">github.com/settings/personal-access-tokens/new</a></li>
    <li>Name it <b>fpl-update</b>, set an expiry (up to a year)</li><li>Repository access: <b>Only select repositories → ${esc(repoInfo().repo)}</b></li>
    <li>Permissions → Repository → <b>Actions: Read and write</b></li><li><b>Generate token</b>, copy it and paste it here</li></ol>
    <input class="field" id="tokIn" type="password" autocomplete="off" placeholder="${tok ? 'Saved - paste a new key to replace it' : 'github_pat_…'}">
    <div class="sheet-row"><button class="btn" id="tokSave">Save key</button>${tok ? '<button class="btn secondary" id="tokClear">Remove key</button>' : ''}</div><div id="tokMsg" class="small"></div>`;
  h += `<h2>About</h2><p class="small muted">Data from the FPL API, refreshed at 08:30 and 20:30 (Bahrain time) by GitHub Actions, or whenever you tap ↻. Projections weight recent games most (a game 4 weeks ago counts half) and adjust for every opponent, past and upcoming. Price predictions are estimates.</p><button class="btn secondary" id="closeSheet">Close</button>`;
  $('#sheetBody').innerHTML = h;
  $('#sheet').showModal();
  $('#closeSheet').onclick = () => $('#sheet').close();
  $('#tokSave').onclick = () => {
    const v = $('#tokIn').value.trim();
    if (!v) { $('#tokMsg').textContent = 'Paste the key first.'; return; }
    try { localStorage.setItem('gh_token', v); $('#tokMsg').innerHTML = '<span class="up">Saved. Tap ↻ to update.</span>'; } catch { $('#tokMsg').textContent = 'Could not save on this phone.'; }
  };
  if ($('#tokClear')) $('#tokClear').onclick = () => { try { localStorage.removeItem('gh_token'); } catch {} $('#sheet').close(); };
  const btn = $('#enablePush');
  if (btn) btn.onclick = async () => {
    try {
      const perm = await Notification.requestPermission();
      if (perm !== 'granted') throw new Error('Permission was not granted');
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(key) });
      const json = JSON.stringify(sub);
      $('#subOut').innerHTML = `<p class="small up">Subscribed. Copy this into the PUSH_SUBSCRIPTION secret:</p><textarea readonly>${esc(json)}</textarea><button class="btn secondary" id="copySub">Copy</button>`;
      $('#copySub').onclick = () => navigator.clipboard.writeText(json).then(() => ($('#copySub').textContent = 'Copied ✓'));
    } catch (e) {
      $('#subOut').innerHTML = `<p class="small down">${esc(e.message)}</p>`;
    }
  };
}

function b64ToBytes(b64) {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

// ---------------------------------------------------------------- update now
function repoInfo() {
  const owner = location.hostname.endsWith('github.io') ? location.hostname.split('.')[0] : '';
  const repo = location.pathname.split('/').filter(Boolean)[0] || 'fpl-companion';
  return { owner, repo };
}
function getToken() { try { return localStorage.getItem('gh_token') || ''; } catch { return ''; } }
let updating = false;
async function updateNow() {
  if (updating) return;
  const token = getToken();
  if (!token) { settings(); return; }
  const { owner, repo } = repoInfo();
  const btn = $('#refreshBtn');
  const say = (t) => ($('#subline').textContent = t);
  updating = true; btn.classList.add('spin'); say('Starting update…');
  try {
    const r = await fetch(`https://api.github.com/repos/${owner}/${repo}/actions/workflows/update.yml/dispatches`, {
      method: 'POST', body: JSON.stringify({ ref: 'main' }),
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' } });
    if (r.status !== 204) {
      throw new Error(r.status === 401 ? 'GitHub key is invalid or expired - add a new one in ⚙'
        : r.status === 403 || r.status === 404 ? 'GitHub key can\'t run the update - check it has Actions: Read and write for this repo'
        : `GitHub said ${r.status}`);
    }
    const before = D.meta?.generated_at;
    const t0 = Date.now();
    while (Date.now() - t0 < 8 * 60e3) {
      say(`Updating… ${Math.round((Date.now() - t0) / 1000)}s (usually about 2 min)`);
      await new Promise((res) => setTimeout(res, 15000));
      const m = await fetch(`data/meta.json?t=${Date.now()}`).then((x) => x.json()).catch(() => null);
      if (m && m.generated_at !== before) { await load(); say('Updated just now ✓'); setTimeout(() => D.meta && header(), 4000); return; }
      const stt = await fetch(`data/status.json?t=${Date.now()}`).then((x) => x.json()).catch(() => null);
      if (stt && !stt.ok && new Date(stt.checked_at) > new Date(t0)) { await load(); say("Update failed - see the message below"); return; }
    }
    say('Still running - check the Actions tab on GitHub');
  } catch (e) {
    say(e.message);
  } finally {
    updating = false; btn.classList.remove('spin');
  }
}

// ---------------------------------------------------------------- router
function staleBanner() {
  const st = D.status;
  if (!st || st.ok) return '';
  return `<div class="card flag small"><b>Couldn't refresh</b> (last tried ${ago(st.checked_at)} ago). Showing data from ${ago(D.meta.generated_at)} ago.<div class="muted" style="margin-top:4px">${esc(st.error || '')}</div></div>`;
}

function render() {
  if (!D.P) return;
  const v = { home, team, stats, prices: pricesTab, rivals: rivalsTab }[state.tab] || home;
  $('#view').innerHTML = staleBanner() + v();
  document.querySelectorAll('#tabs button').forEach((b) => b.classList.toggle('active', b.dataset.tab === state.tab));
}

document.addEventListener('click', (e) => {
  const t = e.target.closest('button, th[data-sort], tr[data-rival]');
  if (!t) return;
  const d = t.dataset;
  if (d.tab) { state.tab = d.tab; localStorage.setItem('tab', d.tab); window.scrollTo(0, 0); }
  else if (d.statsview) { state.statsView = d.statsview; state.statsSort = STAT_VIEWS[d.statsview][0][0]; state.statsDir = -1; state._userSorted = false; }
  else if (d.statsmode) state.statsMode = d.statsmode;
  else if (d.sort) { if (state.statsSort === d.sort) state.statsDir *= -1; else { state.statsSort = d.sort; state.statsDir = -1; } state._userSorted = true; }
  else if (d.pricesview) state.pricesView = d.pricesview;
  else if (d.rivalview) state.rivalView = d.rivalview;
  else if (d.rival) { state.rival = Number(d.rival); state.rivalView = 'combined'; }
  else return;
  render();
});
document.addEventListener('input', (e) => {
  if (e.target.id === 'fQ') state.statsQ = e.target.value;
  else if (e.target.id === 'fMax') state.statsMaxPrice = e.target.value;
  else return;
  const pos = e.target.selectionStart;
  render();
  const el = document.getElementById(e.target.id);
  el.focus(); el.setSelectionRange(pos, pos);
});
document.addEventListener('change', (e) => { if (e.target.id === 'fPos') { state.statsPos = e.target.value; render(); } });
$('#settingsBtn').onclick = settings;
$('#refreshBtn').onclick = updateNow;
document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });

if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js');
load();
setInterval(() => D.meta && !updating && header(), 30000);
