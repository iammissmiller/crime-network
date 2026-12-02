// Person file: GET /api/person/<id>
setupPage("PERSON");

const $ = (id) => document.getElementById(id);
const pid = (new URLSearchParams(location.search).get("id") || "").toUpperCase();
const W = 800, H = 520, CX = 400, CY = 260;
const pt = (a, r) => [CX + r * Math.cos(a * Math.PI / 180), CY + r * Math.sin(a * Math.PI / 180)];
const f1 = (v) => v.toFixed(1);
const at = (x, y) => `left:${(x / W * 100).toFixed(2)}%;top:${(y / H * 100).toFixed(2)}%`;
const linkTo = (other) => `/link.html?from=${pid}&to=${other}`;
const dt = (iso) => iso ? `${dayLabel(iso)}${iso.length > 10 ? " · " + hhmm(iso) : ""}` : "UNDATED";

function identity(p) {
  const tags = [];
  if (p.flagged) tags.push(`<span class="tag red">FLAGGED</span>`);
  if (p.role === "bridge") tags.push(`<span class="tag redo">BRIDGE ${Object.keys(p.groups_touched).join("↔")}</span>`);
  if (p.role === "hub") tags.push(`<span class="tag ambo">HUB · ${Object.keys(p.groups_touched).length} GROUPS</span>`);
  if (p.group) tags.push(`<span class="tag dark">MEMBER ${p.group}</span>`);
  if (p.connector.rank && p.connector.rank <= 10) tags.push(`<span class="tag">CONNECTOR #${p.connector.rank}</span>`);
  if (!tags.length) tags.push(`<span class="tag">NO ALERTS</span>`);
  const tile = (k, v, sub) => `<div style="background:var(--bg);padding:12px 14px;border-top:2px solid var(--txt)"><div class="label">${k}</div><div class="cp" style="font-size:18px;letter-spacing:.04em;margin-top:2px">${esc(v)}</div><div class="mut" style="font-size:11px">${esc(sub)}</div></div>`;
  const past = p.past_cases.length ? `${p.past_cases.length} ON RECORD` : "NONE";
  const sightings = p.timeline.filter((t) => t.source === "surveillance").length;
  $("ident").style.borderLeftColor = p.flagged ? "var(--red)" : p.role === "hub" ? "var(--amb)" : p.group ? "var(--txt)" : "var(--line2)";
  $("ident").innerHTML = `<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:16px;align-items:flex-start">
<div style="display:flex;gap:18px;align-items:center">
<div aria-hidden="true" style="width:72px;height:72px;background:repeating-linear-gradient(135deg,var(--sub) 0 6px,var(--bg) 6px 12px);border:1px solid var(--line2);display:flex;align-items:center;justify-content:center;font-size:9px;letter-spacing:.1em" class="mut">NO PHOTO</div>
<div><div style="display:flex;flex-wrap:wrap;gap:6px">${tags.join("")}</div>
<h1 id="pname" class="cp" style="margin:6px 0 0;font-size:38px;line-height:1.05;letter-spacing:.04em">${esc(p.name.toUpperCase())}</h1>
<div class="mut">${p.person_id} · ${esc(p.city)}</div></div></div>
<div style="display:flex;flex-wrap:wrap;gap:8px"><a class="btn" href="/search.html?q=${encodeURIComponent(p.name)}">SAME NAME?</a><button class="btn" type="button" id="watch-btn">${p.watch ? "✓ WATCHING" : "WATCH +"}</button><a class="btn" href="/evidence.html?person=${p.person_id}" target="_blank">EVIDENCE PACK</a><a class="btn" href="#fl-q" onclick="document.getElementById('fl-q').focus();return false" style="background:var(--txt);color:var(--bg)">FIND LINK TO… →</a></div></div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-top:18px">
${tile("PHONE", p.phone, `${fmt(p.call_total)} calls`)}${tile("ACCOUNT", p.account, `${p.money.sent.count + p.money.received.count} transfers`)}${tile("VEHICLE", p.vehicle, `${sightings} sighting${sightings === 1 ? "" : "s"}`)}
${tile("CONNECTOR SCORE", p.connector.score === null ? "—" : p.connector.score.toFixed(3), p.connector.rank ? `rank ${p.connector.rank} of ${p.connector.of}` : "not ranked")}${tile("PAST CASES", past, p.past_cases.length ? p.past_cases.map((c) => c.record_id).join(", ") : "no criminal history match")}</div>`;
  document.title = `${p.name} — Person file`;
  $("watch-btn").addEventListener("click", async () => {
    const btn = $("watch-btn");
    if (p.watch) {
      const r = await send("DELETE", `/api/watchlist/${p.person_id}`);
      if (r.ok) { p.watch = null; btn.textContent = "WATCH +"; }
    } else {
      const reason = p.flagged ? "flagged bridge" : p.role === "hub" ? "hub" : p.group ? `member of ${p.group}` : "";
      const r = await send("POST", "/api/watchlist", { q: p.person_id, reason });
      if (r.ok) { p.watch = { since: "2026-01-01" }; btn.textContent = "✓ WATCHING"; }
    }
  });
  $("fl-text").textContent = `Search a second person or number to see how they connect to ${p.name}.`;
}

function ego(p) {
  const MAX = 14;
  const called = p.contacts.filter((c) => c.calls > 0);
  const shown = called.slice(0, MAX);
  const order = [...Object.keys(p.groups_touched), ...(p.group ? [p.group] : [])];
  const gkey = (c) => c.group || "—";
  shown.sort((a, b) => {
    const ia = order.indexOf(gkey(a)), ib = order.indexOf(gkey(b));
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || b.calls - a.calls;
  });
  const n = Math.max(shown.length, 1), step = 360 / n;
  const firstSize = shown.filter((c) => gkey(c) === gkey(shown[0] || {})).length;
  const start = 180 - (firstSize - 1) * step / 2;
  const max = Math.max(...shown.map((c) => c.calls), 1);
  const strong = Math.max(5, Math.ceil(max * 0.75));
  const svg = [], labels = [];
  for (let k = 0; k < 16; k++) {
    const [x, y] = pt(k * 22.5, 250);
    svg.push(`<line class="thread" pathLength="1" x1="${CX}" y1="${CY}" x2="${f1(x)}" y2="${f1(y)}" stroke="#D3CEC3" stroke-width="1" style="animation-delay:${(2.5 + k * 0.03).toFixed(2)}s"/>`);
  }
  [40, 82, 126, 172, 214].forEach((r, i) => {
    let d = "";
    for (let k = 0; k < 16; k++) {
      const a0 = k * 22.5, [x0, y0] = pt(a0, r), [x1, y1] = pt(a0 + 22.5, r), [qx, qy] = pt(a0 + 11.25, r * 0.88);
      d += (k === 0 ? `M${f1(x0)} ${f1(y0)} ` : "") + `Q${f1(qx)} ${f1(qy)} ${f1(x1)} ${f1(y1)} `;
    }
    svg.push(`<path class="thread" pathLength="1" d="${d}" fill="none" stroke="#C9C3B7" stroke-width="1.2" style="animation-delay:${(2.9 + i * 0.12).toFixed(2)}s"/>`);
  });
  const byGroup = {};
  shown.forEach((c, i) => {
    const a = start + i * step;
    (byGroup[gkey(c)] ||= []).push(a);
    const [x, y] = pt(a, 150);
    const hot = c.calls >= strong;
    const col = hot ? "#FF3B2F" : "#14161A";
    svg.push(`<line class="thread${hot ? " glow" : ""}" pathLength="1" x1="${CX}" y1="${CY}" x2="${f1(x)}" y2="${f1(y)}" stroke="${col}" stroke-width="${(1 + c.calls / max * 4.5).toFixed(1)}" stroke-linecap="round" style="animation-delay:${(3 + i * 0.05).toFixed(2)}s"/>`);
    svg.push(`<circle class="pop" cx="${f1(x)}" cy="${f1(y)}" r="6" fill="#fff" stroke="${col}" stroke-width="2.5" style="animation-delay:${(3.3 + i * 0.04).toFixed(2)}s"/>`);
    const right = Math.cos(a * Math.PI / 180) >= 0;
    labels.push(`<a class="abs fadein" href="/person.html?id=${c.person_id}" style="${at(x, y)};transform:translate(${right ? "12px" : "calc(-100% - 12px)"},-50%);text-align:${right ? "left" : "right"};white-space:nowrap;background:rgba(255,255,255,.88);padding:1px 4px;text-decoration:none;color:var(--txt);animation-delay:${(3.4 + i * 0.04).toFixed(2)}s"><div class="cp" style="font-size:12px">${esc(c.name.toUpperCase())}</div><div style="font-size:10px;color:${hot ? "var(--red-t)" : "var(--mut)"}">${c.person_id} · ${c.calls} calls${c.transfers ? ` · ${c.transfers} transfer${c.transfers > 1 ? "s" : ""}` : ""}</div></a>`);
  });
  // group arcs just outside the contacts, with a legend in the corner
  const legend = [];
  Object.entries(byGroup).forEach(([g, angles]) => {
    if (g === "—" || angles.length < 2) return;
    const a0 = Math.min(...angles) - step / 2.4, a1 = Math.max(...angles) + step / 2.4;
    const [x0, y0] = pt(a0, 205), [x1, y1] = pt(a1, 205);
    const own = g === p.group;
    svg.push(`<path class="fadein" d="M${f1(x0)} ${f1(y0)} A205 205 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${f1(x1)} ${f1(y1)}" fill="none" stroke="${own ? "#FFB000" : "#14161A"}" stroke-width="5" stroke-linecap="round" opacity=".8" style="animation-delay:3s"/>`);
    const [lx, ly] = pt((a0 + a1) / 2, 222);
    labels.push(`<div class="abs fadein cp" style="${at(lx, ly)};transform:translate(-50%,-50%);font-size:15px;background:rgba(255,255,255,.9);padding:0 4px;color:${own ? "var(--amb-t)" : "var(--txt)"};animation-delay:3s">${g}</div>`);
  });
  const groupsSeen = [...new Set(p.contacts.filter((c) => c.calls > 0).map(gkey))];
  groupsSeen.forEach((g) => {
    const list = p.contacts.filter((c) => gkey(c) === g && c.calls > 0);
    legend.push(`<div><b class="cp" style="color:${g === p.group ? "var(--amb-t)" : "var(--txt)"}">${g === "—" ? "NO GROUP" : g}</b> <span class="mut">${list.length} people · ${list.reduce((s, c) => s + c.calls, 0)} calls</span></div>`);
  });
  labels.push(`<div class="abs fadein" style="left:12px;top:10px;font-size:10px;line-height:1.6;animation-delay:3s">${legend.join("")}</div>`);
  const centre = p.flagged ? "background:var(--red);box-shadow:0 0 22px rgba(255,59,47,.55)" : p.role === "hub" ? "background:#fff;border:1px dashed var(--amb);color:var(--amb-t)" : "background:var(--txt);color:var(--bg)";
  labels.push(`<div class="abs fadein" style="${at(CX, CY)};transform:translate(-50%,-50%);${centre};padding:6px 12px;text-align:center;clip-path:polygon(8px 0,100% 0,calc(100% - 8px) 100%,0 100%);animation-delay:2.9s"><div class="cp" style="font-size:14px;letter-spacing:.06em">${esc(initialName(p.name))}</div><div style="font-size:10px">${p.person_id}</div></div>`);
  $("ego").innerHTML = `<div class="radar abs" aria-hidden="true" style="left:18.75%;top:1.92%;width:62.5%;height:96.15%;border-radius:50%;background:conic-gradient(from 0deg,rgba(255,59,47,.10),rgba(255,59,47,0) 50deg,rgba(255,59,47,0) 360deg)"></div><svg viewBox="0 0 800 520" role="img" aria-label="${esc(p.name)} and their ${shown.length} most-called contacts">${svg.join("")}</svg>${labels.join("")}<div class="abs mut" style="right:12px;bottom:10px;font-size:10px;letter-spacing:.14em">THREAD WIDTH = CALLS</div>`;
  $("web-sub").textContent = called.length > MAX ? `top ${MAX} of ${called.length} people they call` : `${called.length} people they call`;
  $("ego-legend").innerHTML = `<span><span style="display:inline-block;width:20px;height:3px;background:var(--red);vertical-align:middle"></span> ${strong}+ calls</span><span><span style="display:inline-block;width:20px;height:2px;background:var(--txt);vertical-align:middle"></span> fewer calls</span><span>Click a name to open their file</span>`;
}

function suggestions(p) {
  const out = [];
  p.lookalikes.forEach((o) => out.push([o.person_id, o.name, "same bridge pattern", true]));
  p.timeline.filter((t) => t.unresolved).forEach((t) => t.unresolved.candidates.slice(0, 2).forEach((c) => out.push([c, `“${t.unresolved.name}”?`, `unresolved companion, ${dt(t.time)}`])));
  p.contacts.filter((c) => c.transfers && c.calls).slice(0, 2).forEach((c) => out.push([c.person_id, c.name, `${c.calls} calls + money`]));
  $("suggest").innerHTML = out.slice(0, 5).map(([id, name, why, hot]) => `<li><a href="${linkTo(id)}" style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 12px;background:var(--bg);border-left:4px solid ${hot ? "var(--red)" : "var(--line2)"};text-decoration:none;color:var(--txt)"><span><span class="cp">${esc(name.toUpperCase())}</span><br><span class="mut" style="font-size:11px">${id} · ${esc(why)}</span></span><span class="cp">→</span></a></li>`).join("") || `<li class="mut">No suggestions.</li>`;
}

function checks(p) {
  const items = [];
  const g = Object.entries(p.groups_touched);
  if (p.role === "bridge") items.push(["red", "BRIDGE", `Calls into exactly two groups it isn’t part of: ${g.map(([k, v]) => `${k} (${v} people)`).join(" and ")}.`]);
  if (p.role === "hub") items.push(["amb", "HUB", `Calls ${p.contacts.filter((c) => c.calls).length} people, touching ${g.length} groups. Very wide contact lists usually mean a public-facing job, so this is low suspicion on its own.`]);
  p.lookalikes.forEach((o) => items.push(["red", "LOOK-ALIKE", `${o.name} (${o.person_id}) has the same pattern between the same groups (score ${o.score.toFixed(2)}). Call data alone can’t tell them apart. Calls that hop from one group to the other within an hour: <b>${p.relay_calls}</b> here vs <b>${o.relay_calls}</b> for ${esc(o.name)}.`]));
  if (p.group) items.push(["dark", "MEMBER", `Belongs to dense group ${p.group}.`]);
  p.incidents.forEach((i) => items.push(["amb", "INCIDENT", `${i.group} had a ${i.burst_calls}-call burst just before ${i.incident.incident_id} (${esc(i.incident.location)}, ${dayLabel(i.incident.timestamp)} ${hhmm(i.incident.timestamp)}). This person is ${i.relation === "member" ? "a member of" : "one call away from"} that group.`]));
  p.timeline.filter((t) => t.unresolved).forEach((t) => items.push(["mute", "UNRESOLVED", `Seen with “${esc(t.unresolved.name)}” (${t.record_id}, ${dt(t.time)}). ${t.unresolved.candidates.length ? `Could be ${t.unresolved.candidates.join(", ")}.` : "No one in the registry fits."}`]));
  (p.cases || []).forEach((c) => items.push([c.named ? "red" : "amb", "CASE", `<a href="/cases.html?id=${c.case_id}">${c.case_id}</a> — ${esc(c.crime_type)} in ${esc(c.city)} (${c.station_id}, ${dayLabel(c.reported_at)}): ${esc(c.how)}.`]));
  const mg = Object.entries(p.money.with_groups);
  if (mg.length) items.push(["mute", "MONEY", `${mg.reduce((s, [, v]) => s + v, 0)} transfers with group members: ${mg.map(([k, v]) => `${k} ${v}`).join(" · ")}.`]);
  if (p.possible_mentions.length) items.push(["mute", "REVIEW", `Possibly named in ${p.possible_mentions.length} more record${p.possible_mentions.length > 1 ? "s" : ""} waiting for review.`]);
  items.push(["mute", "HISTORY", p.past_cases.length ? `${p.past_cases.length} criminal history record(s).` : "No criminal history record."]);
  $("checks").innerHTML = items.map(([tone, t, text]) => `<li style="display:flex;gap:10px;padding:10px 0;border-top:1px solid var(--sub)"><span style="flex:0 0 96px"><span class="tag ${{ red: "red", amb: "ambo", dark: "dark", mute: "" }[tone]}">${t}</span></span><span style="font-size:12px">${text}</span></li>`).join("");
}

let tlFilter = "ALL";
function timeline(p) {
  const labels = ["ALL", ...new Set(p.timeline.map((t) => t.source_label))];
  $("tl-chips").innerHTML = labels.map((l) => `<button type="button" class="chip" data-f="${l}" aria-pressed="${tlFilter === l}">${l} ${l === "ALL" ? p.timeline.length : p.timeline.filter((t) => t.source_label === l).length}</button>`).join("");
  const rows = p.timeline.filter((t) => tlFilter === "ALL" || t.source_label === tlFilter);
  $("timeline").innerHTML = rows.length ? rows.map((t) => `<li style="display:grid;grid-template-columns:110px 90px minmax(0,1fr);gap:14px;padding:12px 0;border-top:1px solid var(--sub)">
<div class="cp" style="font-size:14px">${t.time ? dayLabel(t.time) : "UNDATED"}<div class="mut" style="font-family:var(--mono);font-weight:400;font-size:11px">${t.time && t.time.length > 10 ? hhmm(t.time) : (t.time || "")}</div></div>
<div><span class="tag${t.unresolved ? " red" : ""}">${t.source_label}</span></div>
<div><div>${esc(t.text)}</div><div class="mut" style="font-size:11px;margin-top:3px">${t.record_id} · “${esc(t.name_in_record)}” · ${esc(t.reason)}</div>${t.note ? `<div style="font-size:11px;margin-top:3px;color:${t.unresolved ? "var(--red-t)" : "var(--mid)"}">${esc(t.note)}</div>` : ""}</div></li>`).join("") : `<li class="empty">No records.</li>`;
}
$("tl-chips").addEventListener("click", (e) => { const b = e.target.closest("button[data-f]"); if (b && window._p) { tlFilter = b.dataset.f; timeline(window._p); } });

function activity(p) {
  const days = p.calls_by_day;
  if (!days.length) { $("activity").innerHTML = `<div class="empty">No calls.</div>`; return; }
  const max = Math.max(...days.map((d) => d.calls), 1);
  $("activity").innerHTML = `<div style="display:flex;align-items:flex-end;gap:2px;height:80px;border-bottom:1px solid #B9B3A7">${days.map((d, i) => `<div class="bar" title="${d.day}: ${d.calls} calls" style="flex:1 1 0;height:${Math.max(2, Math.round(d.calls / max * 80))}px;background:${d.calls === max ? "var(--red)" : "rgba(20,22,26,.55)"};animation-delay:${(3 + i * 0.015).toFixed(3)}s"></div>`).join("")}</div>
<div class="mut" style="display:flex;justify-content:space-between;font-size:10px;margin-top:3px"><span>${dayLabel(days[0].day)}</span><span>busiest: ${max} calls</span><span>${dayLabel(days[days.length - 1].day)}</span></div>`;
}

function money(p) {
  const m = p.money;
  $("money").innerHTML = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
<div style="background:var(--bg);padding:10px 12px;border-top:2px solid var(--txt)"><div class="label">SENT</div><div class="cp" style="font-size:18px">${inr(m.sent.total)}</div><div class="mut" style="font-size:11px">${m.sent.count} transfers</div></div>
<div style="background:var(--bg);padding:10px 12px;border-top:2px solid var(--txt)"><div class="label">RECEIVED</div><div class="cp" style="font-size:18px">${inr(m.received.total)}</div><div class="mut" style="font-size:11px">${m.received.count} transfers</div></div></div>
<div class="label" style="margin-top:12px">LARGEST</div>
<ul style="list-style:none;margin:4px 0 0;padding:0">${m.largest.map((t) => `<li style="display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-top:1px solid var(--sub);font-size:12px"><span>${t.direction === "out" ? "→" : "←"} ${t.other ? `<a href="/person.html?id=${t.other}">${t.other}</a>` : "unknown"} <span class="mut">${dayLabel(t.time)} · ${t.id}</span></span><b>${inr(t.amount)}</b></li>`).join("")}</ul>`;
}

function contacts(p) {
  const rows = p.contacts.slice(0, 60);
  $("ct-sub").textContent = `${p.contacts.length} people linked by calls, money or sightings${p.contacts.length > 60 ? " · showing 60" : ""}`;
  const th = (t) => `<th style="text-align:left;padding:8px 10px;font-weight:500;font-size:10px;letter-spacing:.14em;border-bottom:1px solid var(--line)" class="mut">${t}</th>`;
  $("contacts").innerHTML = `<thead><tr>${th("PERSON")}${th("GROUP")}${th("CALLS")}${th("FIRST – LAST")}${th("MONEY")}${th("")}</tr></thead><tbody>${rows.map((c) => `<tr>
<td style="padding:8px 10px;border-bottom:1px solid var(--sub)"><a href="/person.html?id=${c.person_id}" class="cp" style="color:var(--txt)">${esc(c.name.toUpperCase())}</a> <span class="mut">${c.person_id} · ${esc(c.city)}</span></td>
<td style="padding:8px 10px;border-bottom:1px solid var(--sub)">${c.group || "—"}</td>
<td style="padding:8px 10px;border-bottom:1px solid var(--sub);font-weight:700">${c.calls || "—"}</td>
<td style="padding:8px 10px;border-bottom:1px solid var(--sub)" class="mid">${c.first_call ? `${dayLabel(c.first_call)} – ${dayLabel(c.last_call)}` : "—"}</td>
<td style="padding:8px 10px;border-bottom:1px solid var(--sub)">${c.transfers ? `${c.sent ? "→ " + inr(c.sent) : ""} ${c.received ? "← " + inr(c.received) : ""}` : "—"}</td>
<td style="padding:8px 10px;border-bottom:1px solid var(--sub);text-align:right"><a href="${linkTo(c.person_id)}" class="cp" style="font-size:11px;letter-spacing:.1em">LINK →</a></td></tr>`).join("")}</tbody>`;
}

$("fl-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = $("fl-q").value.trim();
  if (q) location.href = `/link.html?from=${pid}&to=${encodeURIComponent(q)}`;
});

(async () => {
  if (!pid) { $("ident").innerHTML = `<div class="empty">No person selected. <a href="/search.html">Search for someone</a> and open their file.</div>`; return; }
  try {
    const p = await api(`/api/person/${encodeURIComponent(pid)}`);
    window._p = p;
    identity(p); ego(p); suggestions(p); checks(p); timeline(p); activity(p); money(p); contacts(p);
    settleDelays($("main"));
  } catch (err) { showError($("ident"), err); }
})();
