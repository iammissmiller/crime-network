// Link finder: GET /api/link?from=&to=
setupPage("LINK FINDER");

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
$("from").value = params.get("from") || "";
$("to").value = params.get("to") || "";
const range = (a, b) => a ? (a.slice(0, 10) === b.slice(0, 10) ? dayLabel(a) : `${dayLabel(a)} – ${dayLabel(b)}`) : "";

function chip(text, tone) {
  const border = { red: "var(--red)", dark: "var(--txt)" }[tone] || "var(--line)";
  return `<span style="background:#fff;border:1px solid ${border};padding:4px 8px;font-size:11px;font-weight:${tone ? 700 : 400};white-space:nowrap">${text}</span>`;
}

function hopChips(h) {
  const out = [];
  if (h.calls) out.push(chip(`${h.calls} CALL${h.calls > 1 ? "S" : ""}`, "dark"), chip(range(h.first_call, h.last_call)));
  if (h.transfer_count) {
    const t = h.transfers[0];
    out.push(chip(`${h.transfer_count > 1 ? `${h.transfer_count} TRANSFERS · ${inr(h.transfer_total)}` : `${inr(t.amount)} · ${dayLabel(t.time)} ${hhmm(t.time)}`}`, "red"));
    out.push(chip(`${t.id}${h.transfer_count > 1 ? " +" + (h.transfer_count - 1) : ""} · ${t.from === h.from ? "→" : "←"}`));
  }
  if (h.sightings.length) out.push(chip(`SEEN TOGETHER ×${h.sightings.length}`, "red"));
  if (h.possible_sightings.length) out.push(chip(`POSSIBLY SEEN TOGETHER ×${h.possible_sightings.length} (unconfirmed)`));
  return out.join("");
}

function node(p, style, delay) {
  return `<a href="/person.html?id=${p.person_id}" class="fadein" style="flex:0 0 auto;width:170px;${style};padding:12px 14px;text-decoration:none;color:var(--txt);animation-delay:${delay}s"><div class="cp" style="font-size:15px;letter-spacing:.04em">${esc(p.name.toUpperCase())}</div><div style="font-size:11px;opacity:.85">${p.person_id}</div><div style="font-size:11px;margin-top:6px;opacity:.85">${p.group ? `${p.group} · ` : ""}${esc(p.city)}</div></a>`;
}

function best(r) {
  const route = r.routes[0];
  if (!route) {
    $("best").innerHTML = `<div class="empty">No route within 4 steps. These two people aren’t connected by calls, money or sightings in the data.</div>`;
    $("best-actions").innerHTML = "";
    return;
  }
  const parts = [];
  route.people.forEach((p, i) => {
    const style = i === 0 ? "background:var(--red);clip-path:polygon(10px 0,100% 0,calc(100% - 10px) 100%,0 100%)"
      : i === route.people.length - 1 ? "background:var(--amb);clip-path:polygon(10px 0,100% 0,calc(100% - 10px) 100%,0 100%)"
      : "background:#fff;border:2px solid var(--txt)";
    parts.push(node(p, style, (2.9 + i * 0.3).toFixed(1)));
    if (i < route.hops.length) {
      parts.push(`<div style="flex:1 1 0;min-width:190px;display:flex;flex-direction:column;justify-content:center;gap:10px;padding:0 10px">
<div style="position:relative;height:8px;background:var(--sub);overflow:hidden"><div class="speed" style="position:absolute;inset:0;transform-origin:left;transform:scaleX(0);animation:grow .6s cubic-bezier(.2,.8,.2,1) ${(3 + i * 0.3).toFixed(1)}s forwards,speed 1s linear infinite"></div></div>
<div style="display:flex;flex-wrap:wrap;gap:6px;justify-content:center">${hopChips(route.hops[i])}</div></div>`);
    }
  });
  const kinds = route.kinds.map((k) => k.toUpperCase()).join(" + ");
  $("best").innerHTML = `<div style="overflow-x:auto"><div style="min-width:${route.people.length * 380}px;display:flex;align-items:stretch;background:var(--bg);padding:22px 18px;border:1px solid #E3DFD5">${parts.join("")}</div></div>
<div class="mid" style="display:flex;flex-wrap:wrap;gap:8px 20px;margin-top:12px;font-size:12px"><span><span class="tag dark">P1</span> ${kinds} · weakest step ${route.strength}</span><span class="mut">Step strength = calls + 25 per transfer + 25 per confirmed sighting; a route is only as strong as its weakest step.</span></div>`;
  const vias = route.people.slice(1, -1);
  $("best-actions").innerHTML = `<a class="btn" href="/evidence.html?from=${route.people[0].person_id}&to=${route.people[route.people.length - 1].person_id}" target="_blank">EVIDENCE PACK</a>` + vias.map((v) => `<a class="btn" href="/person.html?id=${v.person_id}">OPEN ${esc(initialName(v.name))} →</a>`).join("");
}

function others(r) {
  const rest = r.routes.slice(1);
  $("oth-sub").textContent = r.route_count > r.routes.length ? `top ${r.routes.length} of ${r.route_count} shortest routes` : `${r.route_count} shortest route${r.route_count === 1 ? "" : "s"}`;
  $("others").innerHTML = rest.length ? rest.map((x) => {
    const names = x.people.map((p) => esc(initialName(p.name))).join(" → ");
    const steps = x.hops.map((h) => [h.calls ? `${h.calls} calls` : "", h.transfer_count ? `${h.transfer_count} transfer${h.transfer_count > 1 ? "s" : ""}` : "", h.sightings.length ? "seen" : ""].filter(Boolean).join(" + ")).join(" | ");
    return `<li><a href="/link.html?from=${x.people[0].person_id}&to=${x.people[x.people.length - 1].person_id}" onclick="return false" style="cursor:default"><span class="pos">P${x.position}</span><span class="who"><b>${names}</b><small>${x.people.slice(1, -1).map((p) => p.person_id).join(", ")} · ${esc(steps)}</small></span><span class="val" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;justify-content:flex-end">${x.kinds.map((k) => `<span class="tag ${k === "calls" ? "dark" : "redo"}">${k.toUpperCase()}</span>`).join("")}</span></a></li>`;
  }).join("") : `<li class="empty">No other routes of the same length.</li>`;
}

function shared(r) {
  const s = r.shared, a = r.from, b = r.to;
  const item = (k, v, note, hot) => `<li style="padding:10px 0;border-top:1px solid var(--sub)"><div class="label">${k}</div><div class="cp" style="color:${hot ? "var(--red-t)" : "var(--txt)"}">${v}</div>${note ? `<div class="mid" style="font-size:11px">${note}</div>` : ""}</li>`;
  const rows = [];
  rows.push(s.same_city ? item("CITY", esc(s.same_city.toUpperCase()), "Both registered there") : item("CITIES", `${esc(s.cities[0])} · ${esc(s.cities[1])}`, "Different cities"));
  rows.push(item("CONTACTS IN COMMON", `${s.common_contacts.length} ${s.common_contacts.length === 1 ? "PERSON" : "PEOPLE"}`,
    s.common_contacts.length ? `${s.common_contacts.slice(0, 6).map((c) => esc(initialName(c.name))).join(", ")}${s.common_contacts.length > 6 ? "…" : ""}${s.common_contact_groups.length ? ` · in ${s.common_contact_groups.join(", ")}` : ""}` : ""));
  if (s.groups.some(Boolean)) rows.push(item("GROUPS", `${a.person_id}: ${s.groups[0] || "none"} · ${b.person_id}: ${s.groups[1] || "none"}`));
  if (s.records_naming_both.length) rows.push(item("RECORDS NAMING BOTH", s.records_naming_both.length, s.records_naming_both.join(", "), true));
  s.lookalike_names.forEach((l) => rows.push(item("POSSIBLE SIGHTING", `“${esc(l.name)}” · ${l.record_id}`, `${l.seen_with} was seen with this unresolved name; it ${l.candidate ? "lists" : "looks like"} ${l.looks_like} (${l.similarity}% name match). Needs review.`, true)));
  const pc = Object.entries(s.past_cases).filter(([, v]) => v.length);
  rows.push(item("PAST CASES", pc.length ? pc.map(([k, v]) => `${k}: ${v.length}`).join(" · ") : "NONE", pc.length ? "" : "Neither matches a criminal history record"));
  $("shared").innerHTML = rows.join("");
}

function summary(r) {
  const tile = (k, v) => `<div style="background:var(--bg);padding:10px 14px;border-top:2px solid var(--txt)"><div class="label">${k}</div><div class="cp" style="font-size:22px">${v}</div></div>`;
  $("summary").innerHTML = tile("DIRECT CONTACT", r.direct ? "YES" : "NONE") + tile("SHORTEST", r.hops === null ? "—" : `${r.hops} HOP${r.hops === 1 ? "" : "S"}`) +
    tile("ROUTES FOUND", r.route_count) + tile(r.shared.same_city ? "SAME CITY" : "CITIES", esc((r.shared.same_city || r.shared.cities.join(" / ")).toUpperCase())) +
    `<div class="mut" style="grid-column:1/-1;font-size:11px">Searched in ${r.backend === "neo4j" ? "Neo4j" : "the data files"} in ${r.seconds}s.</div>`;
  $("backend").textContent = r.backend === "neo4j" ? "ROUTES FROM NEO4J" : "ROUTES FROM DATA FILES";
}

function picker(side, candidates, error) {
  $(`${side}-pick`).innerHTML = `<div style="margin-top:8px;font-size:11px;color:var(--red-t)">${esc(error)} — pick one:</div><div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px">${candidates.map((c) => `<button type="button" class="chip" data-side="${side}" data-id="${c.person_id}">${esc(c.name)} · ${c.person_id} · ${esc(c.city)}</button>`).join("")}</div>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button[data-side]");
  if (b) { $(b.dataset.side).value = b.dataset.id; run(); }
});

async function run() {
  const from = $("from").value.trim(), to = $("to").value.trim();
  $("from-pick").innerHTML = $("to-pick").innerHTML = "";
  if (!from || !to) return;
  const url = new URL(location.href);
  url.searchParams.set("from", from); url.searchParams.set("to", to);
  history.replaceState(null, "", url);
  $("best").innerHTML = `<div class="empty">Searching…</div>`;
  try {
    const res = await fetch(`/api/link?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`, { headers: headers() });
    const r = await res.json();
    if (!res.ok) {
      if (r.candidates) picker(r.side, r.candidates, r.error);
      $("best").innerHTML = `<div class="${r.candidates ? "empty" : "error"}">${esc(r.error)}</div>`;
      $("others").innerHTML = $("shared").innerHTML = $("summary").innerHTML = "";
      return;
    }
    $("from").value = r.from.person_id; $("to").value = r.to.person_id;
    document.title = `${r.from.name} → ${r.to.name} — Link finder`;
    summary(r); best(r); others(r); shared(r);
    settleDelays($("main"));
  } catch (err) { showError($("best"), err); }
}

$("form").addEventListener("submit", (e) => { e.preventDefault(); run(); });
$("swap").addEventListener("click", () => { [$("from").value, $("to").value] = [$("to").value, $("from").value]; run(); });
if ($("from").value && $("to").value) run(); else ($("from").value ? $("to") : $("from")).focus();
