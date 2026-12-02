// Case linking: GET /api/cases and /api/cases/<id>
setupPage("CASES");

const $ = (id) => document.getElementById(id);
let caseId = (new URLSearchParams(location.search).get("id") || "").toUpperCase();
const td = (html, extra = "") => `<td style="padding:8px 10px;border-bottom:1px solid var(--sub);${extra}">${html}</td>`;
const th = (t) => `<th style="text-align:left;padding:8px 10px;font-weight:500;font-size:10px;letter-spacing:.14em;border-bottom:1px solid var(--line)" class="mut">${t}</th>`;
const when = (iso) => `${dayLabel(iso)} ${hhmm(iso)}`;
const typeLabel = (t) => t.toUpperCase();

function caseHeader(d) {
  const c = d.case;
  const sus = c.suspects.map((s) => `<a href="/person.html?id=${s.person_id}">${esc(s.name)} ${s.person_id}</a> <span class="mut">(${s.via} ${esc(s.value)})</span>`).join(" · ");
  const groups = Object.entries(c.groups).map(([g, why]) => `<span class="tag dark">${g}</span> <span class="mut">${esc(why)}</span>`).join("<br>");
  $("head").innerHTML = `<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:16px;align-items:flex-start">
<div style="min-width:0;flex:1 1 520px"><div style="display:flex;flex-wrap:wrap;gap:6px"><span class="tag ${c.status === "closed" ? "" : "red"}">${esc(c.status.toUpperCase())}</span><span class="tag">${c.station_id}</span><span class="tag">${typeLabel(c.crime_type)}</span>${c.incident_id ? `<span class="tag ambo">INCIDENT ${c.incident_id}</span>` : ""}</div>
<h1 class="cp" style="margin:6px 0 0;font-size:34px;line-height:1.1;letter-spacing:.04em">${c.case_id} · ${esc(c.city.toUpperCase())}</h1>
<div class="mut" style="margin-top:2px">${when(c.reported_at)} UTC</div>
<p style="margin:10px 0 0;max-width:820px">${esc(c.description)}</p>
<div style="margin-top:8px;font-size:12px">${sus ? `Suspect: ${sus}` : `<span class="mut">No suspect identifier recorded.</span>`}</div>
${groups ? `<div style="margin-top:6px;font-size:12px">${groups}</div>` : ""}</div>
<div style="display:flex;flex-wrap:wrap;gap:8px"><a class="btn" href="/cases.html">ALL CASES</a><a class="btn" href="/evidence.html?case=${c.case_id}" target="_blank">EVIDENCE PACK</a>${d.lead ? `<a class="btn" style="background:var(--txt);color:var(--bg)" href="/person.html?id=${d.suspects[0] ? d.suspects[0].person_id : ""}">OPEN TOP SUSPECT →</a>` : ""}</div></div>`;
  document.title = `${c.case_id} — Case linking`;
}

function map(d) {
  const W = 560, H = 620, xy = ([lat, lon]) => [30 + (lon - 68) / 22 * 500, 30 + (33 - lat) / 25 * 560];
  const pos = ([x, y]) => `left:${(x / W * 100).toFixed(2)}%;top:${(y / H * 100).toFixed(2)}%`;
  const [px, py] = xy(d.case.coords);
  const svg = [], marks = [];
  for (let lon = 70; lon < 90; lon += 4) { const [x] = xy([0, lon]); svg.push(`<line x1="${x}" y1="20" x2="${x}" y2="${H - 20}" stroke="#E3DFD5"/>`); }
  for (let lat = 10; lat < 34; lat += 4) { const [, y] = xy([lat, 0]); svg.push(`<line x1="20" y1="${y}" x2="${W - 20}" y2="${y}" stroke="#E3DFD5"/>`); }
  [101, 202, 303].forEach((r, i) => {
    svg.push(`<circle class="thread" pathLength="1" cx="${px}" cy="${py}" r="${r}" fill="none" stroke="#C9C3B7" style="animation-delay:${2.8 + i * 0.15}s"/>`);
    svg.push(`<text x="${px + r * 0.71 + 4}" y="${py - r * 0.71}" font-size="10" fill="#5B616C" font-family="JetBrains Mono, monospace">${(i + 1) * 500} km</text>`);
  });
  const byCity = {};
  d.similar.slice(0, 6).forEach((s) => { if (s.case.city !== d.case.city || true) (byCity[s.case.city] ||= []).push(s); });
  Object.entries(d.coords).forEach(([city, ll]) => {
    const [x, y] = xy(ll);
    const hits = byCity[city] || [];
    const best = hits[0];
    if (city === d.case.city && !hits.length) return;
    if (best) {
      const col = best.linked ? "#FF3B2F" : "#9AA0AA";
      const bend = (Object.keys(byCity).indexOf(city) % 2 ? -1 : 1) * 0.22;
      const mx = (px + x) / 2 - (y - py) * bend, my = (py + y) / 2 + (x - px) * bend;
      if (city !== d.case.city) svg.push(`<path class="thread" pathLength="1" d="M${px} ${py} Q${mx} ${my} ${x} ${y}" fill="none" stroke="${col}" stroke-width="${best.linked ? 2.6 : 1.2}" style="animation-delay:3.3s"/>`);
      const label = hits.map((h) => `${h.case.case_id.slice(-4)} ${Math.round(h.score * 100)}%`).join(" · ");
      marks.push(`<a class="abs fadein" href="/cases.html?id=${best.case_id}" style="${pos([x, y])};transform:translate(-7px,-50%);display:flex;align-items:center;gap:6px;text-decoration:none;color:var(--txt);animation-delay:3.6s"><span style="width:14px;height:14px;background:${best.linked ? "var(--red)" : "#9AA0AA"};border:2px solid var(--txt);display:inline-block;transform:rotate(45deg)"></span><span class="cp" style="background:#fff;border:1px solid var(--txt);padding:1px 6px;font-size:11px;white-space:nowrap">${esc(city.toUpperCase())} ${label}</span></a>`);
    } else {
      marks.push(`<div class="abs" style="${pos([x, y])};transform:translate(-4px,-50%);display:flex;align-items:center;gap:6px"><span style="width:8px;height:8px;border-radius:50%;background:#BDB7AB;display:inline-block"></span><span class="mut" style="font-size:10px">${esc(city)}</span></div>`);
    }
  });
  marks.push(`<div class="abs fadein" style="${pos([px, py])};transform:translate(-50%,-50%);animation-delay:2.8s"><div style="width:18px;height:18px;border-radius:50%;background:var(--red);box-shadow:0 0 16px var(--red)"></div></div>`);
  marks.push(`<div class="abs fadein cp" style="${pos([px, py])};transform:translate(-50%,16px);background:var(--red);padding:2px 8px;font-size:12px;white-space:nowrap;animation-delay:2.9s">${esc(d.case.city.toUpperCase())} · THIS CASE</div>`);
  $("map").innerHTML = `<svg viewBox="0 0 560 620" role="img" aria-label="Map of the most similar cases" style="position:absolute;inset:0;width:100%;height:100%">${svg.join("")}</svg>${marks.join("")}<div class="abs mut" style="left:10px;top:8px;font-size:10px;letter-spacing:.14em">SCHEMATIC · RED = LINKED · GREY = SIMILAR, NOT LINKED</div>`;
}

function matches(d) {
  $("m-sub").textContent = `${d.linked_count} linked · score ≥ ${d.threshold}`;
  $("matches").innerHTML = d.similar.slice(0, 6).map((s, i) => {
    const c = s.case, f = s.factors, col = s.linked ? "var(--red)" : f.type ? "var(--amb)" : "#9AA0AA";
    const chips = [];
    chips.push([f.type ? "SAME TYPE" : "OTHER TYPE", f.type]);
    chips.push([`${s.days_apart} DAYS`, f.time >= 0.4]);
    chips.push([`TIME OF DAY ±${s.hours_apart}H`, f.hour >= 0.5]);
    if (s.shared_words.length) chips.push([`WORDS: ${s.shared_words.slice(0, 4).join(", ")}`, f.method >= 0.3]);
    s.same_person.forEach((p) => chips.push([`SAME PERSON ${p}`, true, true]));
    s.same_group.forEach((g) => chips.push([`SAME CREW ${g}`, true, true]));
    return `<li class="enter" style="animation-delay:${(2.7 + i * 0.06).toFixed(2)}s"><a href="/cases.html?id=${c.case_id}" style="display:block;background:var(--bg);border-left:6px solid ${col};padding:12px 14px;text-decoration:none;color:var(--txt)">
<div style="display:flex;justify-content:space-between;gap:10px;align-items:baseline"><span class="cp" style="font-size:15px;letter-spacing:.04em">${esc(c.city.toUpperCase())} · ${c.station_id}</span><span class="cp" style="font-size:20px">${Math.round(s.score * 100)}%</span></div>
<div style="height:4px;background:var(--sub);margin:6px 0"><div style="width:${Math.round(s.score * 100)}%;height:4px;background:${col}"></div></div>
<div class="mid" style="font-size:11px">${c.case_id} · ${when(c.reported_at)} · ${typeLabel(c.crime_type)}${s.linked ? ` · <b style="color:var(--red-t)">LINKED</b>` : ""}</div>
<div style="font-size:12px;margin-top:4px">${esc(c.description)}</div>
<div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:8px">${chips.map(([t, on, red]) => `<span style="border:1px solid ${red ? "var(--red)" : on ? "var(--txt)" : "var(--line2)"};padding:1px 6px;font-size:10px;font-weight:700;letter-spacing:.06em;color:${red ? "var(--red-t)" : on ? "var(--txt)" : "var(--mut)"}">${esc(t)}</span>`).join("")}</div></a></li>`;
  }).join("");
  $("how").innerHTML = `Score = ${Object.entries(d.weights).map(([k, w]) => `${w} × ${esc(d.labels[k].toLowerCase())}`).join(" + ")}. Each clue is between 0 and 1. A case is <b>linked</b> at ${d.threshold} or more. The threshold was picked on 10 generated datasets and checked on 10 others.`;
}

function suspects(d) {
  $("suspects").innerHTML = d.suspects.length ? d.suspects.slice(0, 8).map((s, i) => {
    const dots = [0, 1, 2, 3].map((k) => `<span style="width:12px;height:12px;display:inline-block;background:${k < s.cases.length ? "var(--red)" : "var(--sub)"};transform:skewX(-12deg)"></span>`).join("");
    return `<li><a href="/person.html?id=${s.person_id}"><span class="pos${i > 2 ? " low" : ""}">${i + 1}</span><span class="who"><b>${esc(initialName(s.name))}</b><small>${s.person_id} · ${esc(s.how)}</small></span><span class="val" style="display:flex;align-items:center;gap:8px"><span style="display:flex;gap:3px">${dots}</span><small style="min-width:60px">${s.cases.length} case${s.cases.length > 1 ? "s" : ""}</small></span></a></li>`;
  }).join("") : `<li class="empty">No suspect is tied to more than one of these cases.</li>`;
  $("lead").innerHTML = d.lead ? `<div style="margin-top:14px;padding:12px 14px;background:var(--txt);color:var(--bg);display:flex;gap:10px;align-items:baseline"><span class="cp" style="color:var(--amb);letter-spacing:.1em">LEAD</span><span>Call group ${d.lead.group} (${d.lead.size} people) is tied to ${d.lead.cases.length} of these cases in ${d.lead.cities.join(", ")}. Likely one crew working across cities.</span></div>` : "";
}

function notes(list) {
  $("notes").innerHTML = list.length ? list.map((n) => `<li style="padding:8px 0;border-top:1px solid var(--sub);font-size:12px"><span class="cp">${esc(n.officer)}</span> <span class="mut">· ${esc(n.case_id)} · ${esc(n.at.replace("T", " ").slice(0, 16))} UTC</span><div style="margin-top:2px;white-space:pre-wrap">${esc(n.text)}</div></li>`).join("") : `<li class="mut" style="font-size:12px;padding-top:8px">No notes yet. Notes are shared by every station on this board.</li>`;
}

function board(d) {
  $("board").innerHTML = `<thead><tr>${th("STATION")}${th("CASE")}${th("CITY")}${th("REPORTED")}${th("TYPE")}${th("STATUS")}</tr></thead><tbody>${d.board.map((b, i) =>
    `<tr>${td(`<span class="cp">${b.station_id}${i === 0 ? " (this case)" : ""}</span>`)}${td(`<a href="/cases.html?id=${b.case_id}">${b.case_id}</a>`)}${td(esc(b.city))}${td(when(b.reported_at), "color:var(--mid)")}${td(typeLabel(b.crime_type))}${td(`<span class="tag${b.status === "open" ? " red" : b.status === "under investigation" ? " ambo" : ""}">${esc(b.status.toUpperCase())}</span>`)}</tr>`).join("")}</tbody>`;
}

let register = null;
async function loadRegister() {
  const city = $("f-city").value, type = $("f-type").value;
  const q = new URLSearchParams(); if (city) q.set("city", city); if (type) q.set("type", type);
  const r = await api(`/api/cases?${q}`);
  if (!register) {
    $("f-city").innerHTML += r.cities.map((c) => `<option>${esc(c)}</option>`).join("");
    $("f-type").innerHTML += r.types.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("");
  }
  register = r;
  $("all-sub").textContent = `${r.cases.length} cases`;
  $("register").innerHTML = `<thead><tr>${th("CASE")}${th("STATION")}${th("REPORTED")}${th("TYPE")}${th("WHAT HAPPENED")}${th("LINKED")}</tr></thead><tbody>${r.cases.map((c) =>
    `<tr style="${c.case_id === caseId ? "background:#FFF6E0" : ""}">${td(`<a class="cp" href="/cases.html?id=${c.case_id}" style="color:var(--txt)">${c.case_id}</a>${c.incident_id ? ` <span class="tag ambo">INCIDENT</span>` : ""}`)}${td(`${c.station_id} <span class="mut">${esc(c.city)}</span>`)}${td(when(c.reported_at), "color:var(--mid);white-space:nowrap")}${td(typeLabel(c.crime_type))}${td(esc(c.description), "max-width:420px")}${td(c.linked ? `<b style="color:${c.linked >= 2 ? "var(--red-t)" : "var(--txt)"}">${c.linked}</b>` : "—")}</tr>`).join("")}</tbody>`;
  return r;
}
$("note-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("note").value.trim();
  if (!text || !caseId) return;
  const r = await send("POST", `/api/cases/${caseId}/notes`, { text });
  if (!r.ok) { $("note-msg").textContent = r.data.error || "Could not save"; return; }
  $("note").value = ""; $("note-msg").textContent = "";
  const d = await api(`/api/cases/${encodeURIComponent(caseId)}`);
  notes(d.notes || []);
});
$("f-city").addEventListener("change", loadRegister);
$("f-type").addEventListener("change", loadRegister);

(async () => {
  try {
    const r = await loadRegister();
    if (!caseId) {
      const first = r.cases.find((c) => c.incident_id) || r.cases[0];
      $("head").innerHTML = `<div class="cp" style="font-size:26px;letter-spacing:.06em">CASE REGISTER</div><p class="mid" style="margin:6px 0 0">${r.cases.length} cases from ${new Set(r.cases.map((c) => c.station_id)).size} police stations. Open a case to see similar cases at other stations.</p>${first ? `<p><a class="btn" style="background:var(--txt);color:var(--bg)" href="/cases.html?id=${first.case_id}">OPEN ${first.case_id}${first.incident_id ? " (INCIDENT)" : ""} →</a></p>` : ""}`;
      $("head").style.borderLeftColor = "var(--txt)";
      return;
    }
    const d = await api(`/api/cases/${encodeURIComponent(caseId)}`);
    $("detail").hidden = $("detail2").hidden = false;
    caseHeader(d); map(d); matches(d); suspects(d); board(d); notes(d.notes || []);
    settleDelays($("main"));
  } catch (err) { showError($("head"), err); }
})();
