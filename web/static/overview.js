// Overview page: draws everything from GET /api/overview.
setupPage("OVERVIEW");

const W = 800, H = 560, CX = 400, CY = 280;
const RINGS = [34, 70, 108, 148, 190, 234], RMAX = 262;
const pt = (a, r) => [CX + r * Math.cos(a * Math.PI / 180), CY + r * Math.sin(a * Math.PI / 180)];
const f1 = (v) => v.toFixed(1);
const pos = (x, y) => `left:${(x / W * 100).toFixed(2)}%;top:${(y / H * 100).toFixed(2)}%`;

function sector(a, r0, r1, span = 33.75) {
  const p = (ang, r) => pt(ang, r).map(f1).join(" ");
  return `M${p(a - span, r0)} L${p(a - span, r1)} A${r1} ${r1} 0 0 1 ${p(a + span, r1)} L${p(a + span, r0)} A${r0} ${r0} 0 0 0 ${p(a - span, r0)} Z`;
}
function curve(a0, r0, a1, r1, bend) {
  const [x0, y0] = pt(a0, r0), [x1, y1] = pt(a1, r1), [cx, cy] = pt((a0 + a1) / 2, Math.max(r0, r1) * bend);
  return `M${f1(x0)} ${f1(y0)} Q${f1(cx)} ${f1(cy)} ${f1(x1)} ${f1(y1)}`;
}

// Put the two groups joined by the top bridge side by side on the left, the rest on the right.
function arrangeGroups(groups, bridges) {
  const slots = [225, 135, 315, 45];
  const ids = groups.map((g) => g.id);
  const pair = bridges.length ? bridges[0].groups.filter((g) => ids.includes(g)) : [];
  const order = [...pair, ...ids.filter((g) => !pair.includes(g))];
  const angle = {};
  order.forEach((g, i) => { angle[g] = i < 4 ? slots[i] : (i * 360 / order.length); });
  return angle;
}

function drawWeb(d) {
  const angle = arrangeGroups(d.groups, d.bridges);
  const svg = [], labels = [];
  for (let k = 0; k < 16; k++) {
    const [x, y] = pt(k * 22.5, RMAX + 40);
    svg.push(`<line class="thread" pathLength="1" x1="${CX}" y1="${CY}" x2="${f1(x)}" y2="${f1(y)}" stroke="#D3CEC3" stroke-width="1" style="animation-delay:${(0.1 + k * 0.03).toFixed(2)}s"/>`);
  }
  RINGS.forEach((r, i) => {
    let d2 = "";
    for (let k = 0; k < 16; k++) {
      const a0 = k * 22.5, [x0, y0] = pt(a0, r), [x1, y1] = pt(a0 + 22.5, r), [qx, qy] = pt(a0 + 11.25, r * 0.88);
      d2 += (k === 0 ? `M${f1(x0)} ${f1(y0)} ` : "") + `Q${f1(qx)} ${f1(qy)} ${f1(x1)} ${f1(y1)} `;
    }
    svg.push(`<path class="thread" pathLength="1" d="${d2}" fill="none" stroke="#C9C3B7" stroke-width="${i < 5 ? 1.2 : 1.6}" style="animation-delay:${(0.5 + i * 0.12).toFixed(2)}s"/>`);
  });
  const bridged = new Set(d.bridges.flatMap((b) => b.groups));
  d.groups.forEach((g) => {
    const a = angle[g.id];
    const tone = g.incident ? "inc" : bridged.has(g.id) ? "dark" : "mute";
    const fill = { inc: "rgba(255,176,0,.16)", dark: "rgba(20,22,26,.04)", mute: "rgba(94,102,114,.06)" }[tone];
    const stroke = { inc: "rgba(255,176,0,.8)", dark: "rgba(20,22,26,.35)", mute: "rgba(94,102,114,.5)" }[tone];
    const dot = { inc: "#FFB000", dark: "#14161A", mute: "#9AA0AA" }[tone];
    svg.push(`<path class="fadein" d="${sector(a, 128, 250)}" fill="${fill}" stroke="${stroke}" stroke-dasharray="3 4" style="animation-delay:1.3s"/>`);
    const spots = [];
    [148, 190, 234].forEach((r) => [-22.5, 0, 22.5].forEach((da) => spots.push([a + da, r])));
    spots.push([a, 108]);
    g.members.slice(0, spots.length).forEach((m, j) => {
      const [x, y] = pt(...spots[j]);
      svg.push(`<circle class="pop" cx="${f1(x)}" cy="${f1(y)}" r="4.2" fill="${dot}" style="animation-delay:${(1.4 + j * 0.05).toFixed(2)}s"><title>${esc(m.name)} · ${m.person_id}</title></circle>`);
    });
    const [lx, ly] = pt(a, 270), left = a > 90 && a < 270, top = a > 180;
    const col = tone === "inc" ? "var(--amb-t)" : tone === "dark" ? "var(--txt)" : "#6F7580";
    const extra = g.incident ? `<a href="${g.case_id ? `/cases.html?id=${g.case_id}` : "#"}" style="display:block;font-size:10px;color:var(--amb-t);margin-top:2px">▲ BURST · ${esc(g.incident)}${g.case_id ? " · CASE →" : ""}</a>` : g.burst ? `<div style="font-size:10px;color:var(--mut);margin-top:2px">BURST · NO INCIDENT</div>` : "";
    labels.push(`<div class="abs fadein" style="${pos(lx, ly)};transform:translate(${left ? "-100%" : "0"},${top ? "-100%" : "0"});text-align:${left ? "right" : "left"};animation-delay:1.5s"><div class="cp" style="font-size:22px;line-height:1;color:${col}">${g.id}</div><div style="font-size:10px;letter-spacing:.1em;color:var(--mut);margin-top:3px">${g.size} PEOPLE</div>${extra}</div>`);
  });
  // bridges between their two groups, on the left spoke; hubs at the centre
  const bridgeSpots = [[172, 215], [188, 215], [180, 120]];
  d.bridges.slice(0, 3).forEach((b, i) => {
    const [ba, br] = bridgeSpots[i];
    b.groups.forEach((gid) => {
      if (angle[gid] === undefined) return;
      svg.push(`<path class="thread${b.flagged ? " glow" : ""}" pathLength="1" d="${curve(ba, br, angle[gid], 200, i === 0 ? 1.0 : 0.7)}" fill="none" stroke="${b.flagged ? "#FF3B2F" : "#6F7580"}" stroke-width="${i === 0 ? 2.4 : 1.8}" style="animation-delay:${1.6 + i * 0.2}s"/>`);
    });
    const [x, y] = pt(ba, br);
    labels.push(`<a class="abs fadein" href="/person.html?id=${b.person_id}" style="${pos(x, y)};transform:translate(-50%,-50%);background:${b.flagged ? "var(--red)" : "#fff"};color:var(--txt);border:1px solid ${b.flagged ? "var(--red)" : "var(--mid)"};padding:4px 9px;white-space:nowrap;text-decoration:none;${b.flagged ? "box-shadow:0 0 18px rgba(255,59,47,.45);" : ""}animation-delay:${1.9 + i * 0.1}s"><div class="cp" style="font-size:12px;letter-spacing:.04em">${esc(initialName(b.name))}</div><div style="font-size:10px">${b.person_id} · BRIDGE</div></a>`);
  });
  d.hubs.slice(0, 1).forEach((h) => {
    d.groups.forEach((g) => {
      const [x, y] = pt(angle[g.id], 180);
      svg.push(`<line class="thread" pathLength="1" x1="${CX}" y1="${CY}" x2="${f1(x)}" y2="${f1(y)}" stroke="#FFB000" stroke-opacity=".7" stroke-width="1" stroke-dasharray="2 5" style="animation-delay:2s"/>`);
    });
    labels.push(`<a class="abs fadein" href="/person.html?id=${h.person_id}" style="${pos(CX, CY)};transform:translate(-50%,-50%);background:#fff;color:var(--amb-t);border:1px dashed var(--amb);padding:4px 9px;white-space:nowrap;text-decoration:none;animation-delay:2.1s"><div class="cp" style="font-size:12px">${esc(initialName(h.name))}</div><div style="font-size:10px">${h.person_id} · HUB</div></a>`);
  });
  const web = document.getElementById("web");
  web.innerHTML = `<div class="radar abs" aria-hidden="true" style="left:17.25%;top:3.21%;width:65.5%;height:93.57%;border-radius:50%;background:conic-gradient(from 0deg,rgba(255,176,0,.10),rgba(255,176,0,0) 50deg,rgba(255,176,0,0) 360deg)"></div>
<svg viewBox="0 0 800 560" role="img" aria-label="Spider web of ${d.groups.length} dense call groups with ${d.bridges.length} flagged bridges">${svg.join("")}</svg>${labels.join("")}
<div class="abs mut" style="left:10px;bottom:8px;font-size:10px;letter-spacing:.14em">SCAN · 16 SPOKES · 6 RINGS</div>
<div class="abs mut" style="right:10px;bottom:8px;font-size:10px;letter-spacing:.14em">N=${fmt(d.totals.people)} · E=${fmt(d.totals.links)}</div>`;
  const top = d.bridges[0];
  const link = document.getElementById("web-link");
  if (top) { link.href = `/person.html?id=${top.person_id}`; link.textContent = `OPEN ${initialName(top.name)} →`; }
  settleDelays(web);
}

function drawTotals(t) {
  document.getElementById("totals").innerHTML =
    `<span><b style="color:var(--txt)">${fmt(t.people)}</b> people</span><span><b style="color:var(--txt)">${fmt(t.calls)}</b> calls</span><span><b style="color:var(--txt)">${fmt(t.transfers)}</b> transfers</span><span><b style="color:var(--txt)">${t.groups}</b> groups</span><span style="color:var(--amb-t)"><b>${fmt(t.to_review)}</b> to review</span><span style="color:var(--red-t)"><b>${t.alerts}</b> alerts</span>`;
}

function drawTower(persons, method) {
  const fmtScore = (p, i) => method === "connector"
    ? (i === 0 ? p.score.toFixed(3) : `+${p.gap.toFixed(3)}`)
    : (Number.isInteger(p.score) ? fmt(p.score) : p.score.toPrecision(4));
  document.getElementById("tower").innerHTML = persons.map((p, i) => {
    const color = p.flagged ? "var(--red)" : p.role === "hub" ? "var(--amb)" : p.role === "bridge" ? "var(--mid)" : "#B9B3A7";
    const status = p.flagged ? `<small style="color:var(--red-t);font-weight:700">FLAGGED</small>` : p.role === "hub" ? `<small style="color:var(--amb-t);font-weight:700">HUB</small>` : p.role === "bridge" ? `<small>BRIDGE</small>` : `<small>—</small>`;
    const groups = Object.keys(p.groups_touched || {});
    const where = groups.length === 2 ? groups.join("↔") : groups.length > 2 ? `${groups.length} GROUPS` : (p.group || p.city.toUpperCase());
    return `<li><a href="/person.html?id=${p.person_id}"><span class="pos${i > 2 ? " low" : ""}">${i + 1}</span><span class="bar4" style="background:${color}"></span><span class="who"><b>${esc(initialName(p.name))}</b><small>${p.person_id} · ${esc(where)}</small></span><span class="val">${fmtScore(p, i)}${status}</span></a></li>`;
  }).join("");
}

function bars(hist, maxH, burstColor, baseColor) {
  const peak = Math.max(...hist, 1);
  return hist.map((v, i) => {
    const big = v === peak && v > 20;
    const h = Math.max(2, Math.round(v / peak * maxH));
    return `<div class="bar" title="${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"} · ${v} calls" style="flex:1 1 0;height:${h}px;background:${big ? burstColor : baseColor};${big && burstColor === "var(--red)" ? "box-shadow:0 0 12px var(--red);" : ""}animation-delay:${(2.6 + i * 0.018).toFixed(3)}s"></div>`;
  }).join("");
}

function drawBursts(list) {
  const el = document.getElementById("bursts");
  if (!list.length) { el.innerHTML = `<div class="empty">No bursts found.</div>`; return; }
  el.innerHTML = list.map((b, i) => {
    const inc = b.incident;
    const tall = i === 0 ? 96 : 44;
    let marker = "";
    if (inc) {
      const t = inc.timestamp; const left = ((Number(t.slice(11, 13)) * 60 + Number(t.slice(14, 16))) / 1440 * 100).toFixed(2);
      marker = `<div class="fadein abs" style="left:${left}%;top:0;bottom:0;border-left:1px dashed var(--txt);animation-delay:3.4s"></div><div class="fadein abs" style="left:${left}%;top:0;transform:translateX(5px);font-size:9px;letter-spacing:.06em;background:#fff;padding:0 3px;animation-delay:3.4s">INCIDENT · ${esc(inc.location.toUpperCase())} ${hhmm(t)}</div>`;
    }
    return `<div style="${i ? "margin-top:12px" : ""}">
<div style="display:flex;justify-content:space-between;gap:8px;align-items:baseline"><span class="cp" style="white-space:nowrap;letter-spacing:.08em;color:${inc ? "var(--amb-t)" : "var(--mid)"}">${b.group} · ${dayLabel(b.start)}</span><span style="font-size:10px;font-weight:700;color:${inc ? "var(--red-t)" : "var(--mut)"}">${b.call_count} CALLS · ${hhmm(b.start)}–${hhmm(b.end)}${inc ? "" : " · NO INCIDENT"}</span></div>
<div style="position:relative;margin-top:6px;border-bottom:1px solid #B9B3A7;padding-top:${inc ? 14 : 0}px"><div style="display:flex;align-items:flex-end;gap:2px;height:${tall}px">${bars(b.histogram, tall, inc ? "var(--red)" : "#5B616C", inc ? "rgba(255,176,0,.55)" : "#B9B3A7")}</div>${marker}</div>
${i === 0 ? `<div class="mut" style="display:flex;justify-content:space-between;font-size:9px;margin-top:3px"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div>` : ""}
</div>`;
  }).join("");
  settleDelays(el);
}

function drawLoop(cycles) {
  const el = document.getElementById("loop");
  const c = cycles.find((x) => x.kept);
  if (!c) { el.innerHTML = `<div class="empty">No money loops above the threshold.</div>`; return; }
  const span = c.span_seconds;
  document.getElementById("lap").innerHTML = `lap <b style="color:var(--red-t)">${String(Math.floor(span / 60)).padStart(2, "0")}:${String(span % 60).padStart(2, "0")}</b>`;
  const [a, b, d] = c.people;
  const node = (p, x, y, start) => p ? `<a class="abs" href="/person.html?id=${p.person_id}" style="left:${x}%;top:${y}%;transform:translate(-50%,-50%);text-align:center;background:${start ? "var(--red)" : "#fff"};border:1px solid ${start ? "var(--red)" : "var(--txt)"};color:var(--txt);padding:3px 7px;white-space:nowrap;text-decoration:none"><div class="cp" style="font-size:11px">${esc(p.name.toUpperCase())}</div><div style="font-size:9px">${p.person_id}${start ? " · START" : ""}</div></a>` : "";
  const filtered = cycles.filter((x) => !x.kept).map((x) => `${inr(x.amounts_inr[0])} loop filtered`).join(" · ");
  el.innerHTML = `<div class="webwrap" style="margin-top:0"><div class="loopbox">
<svg viewBox="0 0 360 220" aria-hidden="true"><defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#FF3B2F"/></marker></defs>
<path class="flow" d="M78 166 Q 110 70 160 52" fill="none" stroke="#FF3B2F" stroke-width="2" marker-end="url(#ah)"/>
<path class="flow" d="M200 52 Q 250 70 282 166" fill="none" stroke="#FF3B2F" stroke-width="2" marker-end="url(#ah)"/>
<path class="flow" d="M262 186 Q 180 210 98 186" fill="none" stroke="#FF3B2F" stroke-width="2" marker-end="url(#ah)"/></svg>
${node(b, 50, 18)}${node(a, 19, 82, true)}${node(d, 81, 82)}
<div class="abs" style="left:5%;top:36%;font-size:10px;font-weight:700;color:var(--red-t)">${inr(c.amounts_inr[0])}</div>
<div class="abs" style="right:5%;top:36%;font-size:10px;font-weight:700;color:var(--red-t)">${inr(c.amounts_inr[1])}</div>
<div class="abs" style="left:50%;bottom:2%;transform:translateX(-50%);font-size:10px;font-weight:700;color:var(--red-t);background:var(--bg);padding:0 4px">${inr(c.amounts_inr[2])}</div>
</div></div>
<div class="mut" style="font-size:10px;margin-top:6px">${c.transaction_ids.join(" · ")}${filtered ? ` · ${filtered} (below ₹40k)` : ""}</div>`;
}

function drawScore(card) {
  const el = document.getElementById("score");
  if (!card) { el.innerHTML = `<div class="empty">Run <code>analyze_graph.py</code> with the answer key to see the scorecard.</div>`; return; }
  const bg = { clean: "var(--pur)", found: "var(--grn)", missed: "var(--yel)" };
  el.innerHTML = card.map((t, i) => `<div class="cp mut" style="letter-spacing:.12em;font-size:11px;padding:${i ? "8px" : "2px"} 0 2px">S${i + 1} · ${esc(t.task.toUpperCase())}</div>
<div style="display:grid;grid-template-columns:repeat(${t.methods.length},minmax(0,1fr));gap:3px">${t.methods.map((m) => `<div style="background:${bg[m.grade]};padding:4px 6px;font-size:10px;font-weight:700">${esc(m.label.toUpperCase())}<br>FA ${m.false_alarms}</div>`).join("")}</div>`).join("") +
    `<div class="mid" style="display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:10px;font-size:10px"><span><span style="display:inline-block;width:10px;height:10px;background:var(--pur)"></span> Found, 0 FA</span><span><span style="display:inline-block;width:10px;height:10px;background:var(--grn)"></span> Found</span><span><span style="display:inline-block;width:10px;height:10px;background:var(--yel)"></span> Missed</span><span>FA = false alarms</span></div>`;
}

(async () => {
  try {
    const d = await api("/api/overview");
    drawTotals(d.totals);
    api("/api/watchlist").then((w) => {
      if (!w.items.length) return;
      document.getElementById("totals").insertAdjacentHTML("beforeend", `<a href="/watchlist.html" style="color:var(--red-t)"><b>${w.high_alerts}</b>/${w.total_alerts} watch alerts</a>`);
    }).catch(() => {});
    drawWeb(d);
    drawTower(d.rankings.connector, "connector");
    document.getElementById("rank").addEventListener("change", (e) => drawTower(d.rankings[e.target.value], e.target.value));
    drawBursts(d.bursts);
    drawLoop(d.cycles);
    drawScore(d.scorecard);
  } catch (err) {
    showError(document.getElementById("web"), err);
  }
})();
