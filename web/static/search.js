// Search page: live search against GET /api/search?q=
setupPage("SEARCH");

const KIND = { case: "CASE", name: "NAME", phone: "PHONE", account: "ACCOUNT", vehicle: "VEHICLE", record: "RECORD",
  person: "PERSON ID", number: "NUMBER", phone_or_account: "NUMBER" };
const HELP = [
  ["NAME", "Meena Sharma", "spelling mistakes are fine: “Meea” works"],
  ["PHONE", "9000095561", "+91, spaces and dashes ignored"],
  ["ACCOUNT", "788087209613", "12 digits"],
  ["VEHICLE", "HR06ZX2388", "HR-06-ZX-2388 works too"],
  ["RECORD", "SYN-SURV-00155", "FIR, sighting, post or report ID"],
  ["PERSON ID", "P0286", ""],
  ["CASE", "SYN-CASE-0041", "police case from any station"],
];
const $ = (id) => document.getElementById(id);
let last = null, filter = "ALL", timer = null, seq = 0;

$("help").innerHTML = HELP.map(([k, ex, note]) => `<li style="display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-top:1px solid var(--sub)"><span class="cp" style="letter-spacing:.08em">${k}</span><span style="text-align:right"><a href="?q=${encodeURIComponent(ex)}" data-q="${esc(ex)}">${esc(ex)}</a>${note ? `<br><span class="mut" style="font-size:10px">${esc(note)}</span>` : ""}</span></li>`).join("");
$("help").addEventListener("click", (e) => { const a = e.target.closest("a[data-q]"); if (a) { e.preventDefault(); $("q").value = a.dataset.q; run(); } });

function recent(add) {
  let list = [];
  try { list = JSON.parse(localStorage.getItem("cna-recent") || "[]"); } catch (e) { /* ignore */ }
  if (add) { list = [add, ...list.filter((x) => x.q !== add.q)].slice(0, 6); try { localStorage.setItem("cna-recent", JSON.stringify(list)); } catch (e) { /* ignore */ } }
  $("recent").innerHTML = list.length ? list.map((x) => `<li><a href="?q=${encodeURIComponent(x.q)}" data-q="${esc(x.q)}" style="display:flex;justify-content:space-between;gap:8px;padding:10px 12px;background:var(--bg);text-decoration:none;color:var(--txt)"><span style="font-weight:600">${esc(x.q)}</span><span class="mut">${esc(x.kind)}</span></a></li>`).join("") : `<li class="mut">Nothing yet.</li>`;
}
$("recent").addEventListener("click", (e) => { const a = e.target.closest("a[data-q]"); if (a) { e.preventDefault(); $("q").value = a.dataset.q; run(); } });

function personCard(p, i) {
  const touched = Object.keys(p.groups_touched || {});
  const tags = [];
  if (p.role === "bridge") tags.push(`<span class="tag red">BRIDGE ${touched.join("↔")}</span>`);
  if (p.role === "hub") tags.push(`<span class="tag ambo">HUB · ${touched.length} GROUPS</span>`);
  if (p.group) tags.push(`<span class="tag dark">GROUP ${p.group}</span>`);
  if (p.connector_rank) tags.push(`<span class="tag">CONNECTOR #${p.connector_rank}</span>`);
  if (!tags.length) tags.push(`<span class="tag">NO ALERTS</span>`);
  const strong = p.role === "bridge" || p.role === "hub";
  const kv = (k, v) => `<div><div class="label">${k}</div><div style="font-weight:500">${esc(v)}</div></div>`;
  const src = Object.entries(p.linked_by_source).map(([s, n]) => `${n} ${s.replace("_", " ")}`).join(" · ");
  return `<a href="/person.html?id=${p.person_id}" class="enter" style="display:block;text-decoration:none;color:var(--txt);background:#fff;border:1px solid ${strong ? "var(--txt)" : "var(--line)"};border-left:6px solid ${strong ? "var(--red)" : "var(--line2)"};padding:16px 18px;animation-delay:${(2.6 + i * 0.06).toFixed(2)}s">
<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px 16px;align-items:baseline"><div style="display:flex;flex-wrap:wrap;gap:6px 12px;align-items:baseline"><span class="cp" style="font-size:20px;letter-spacing:.06em">${esc(p.name.toUpperCase())}</span><span class="mut">${p.person_id} · ${esc(p.city.toUpperCase())}</span></div><div style="display:flex;flex-wrap:wrap;gap:6px">${tags.join("")}</div></div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:12px">${kv("PHONE", p.phone)}${kv("ACCOUNT", p.account)}${kv("VEHICLE", p.vehicle)}${kv("CONTACTS", p.contacts)}</div>
<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;margin-top:12px;padding-top:10px;border-top:1px dashed var(--line);font-size:12px"><span class="mid">${esc(p.why)} · ${p.linked_records} linked records${src ? ` (${esc(src)})` : ""}</span><span class="cp" style="letter-spacing:.12em">OPEN FILE →</span></div></a>`;
}

function recordItem(r, i) {
  const who = r.decision === "matched"
    ? `<a href="/person.html?id=${r.person_id}">${esc(r.person_name)} ${r.person_id}</a> · ${esc(r.reason)}`
    : r.decision === "review" ? `<span style="color:var(--amb-t)">Needs review</span> · ${esc(r.reason)}${r.candidates.length ? ` · candidates ${r.candidates.join(", ")}` : ""}`
    : esc(r.reason);
  const field = r.field && r.field !== "report" ? ` · ${r.field.replace("_", " ")}` : "";
  return `<li class="enter" style="display:flex;gap:14px;padding:12px 0;border-top:1px solid var(--sub);animation-delay:${(2.9 + Math.min(i, 12) * 0.04).toFixed(2)}s">
<div style="width:96px;flex:0 0 auto"><span class="tag${r.decision === "review" ? " ambo" : ""}">${r.source_label}</span></div>
<div style="flex:1 1 auto;min-width:0"><div>${esc(r.text)}</div><div class="mut" style="font-size:11px;margin-top:3px">${r.record_id}${r.time ? ` · ${esc(r.time.slice(0, 16).replace("T", " "))}` : ""}${field} · “${esc(r.name_in_record || "")}” → ${who}</div></div>
<div style="flex:0 0 auto;text-align:right"><div style="font-weight:700">${r.score}%</div><div class="mut" style="font-size:10px">NAME MATCH</div></div></li>`;
}

function render() {
  const r = last;
  const kind = $("kind");
  kind.hidden = !r || r.kind === "empty";
  if (r) kind.textContent = KIND[r.kind] || r.kind.toUpperCase();
  if (!r || r.kind === "empty") return;
  const chips = [["ALL", r.people.length + r.total_records], ["PEOPLE", r.counts.people], ...Object.entries(r.counts).filter(([k]) => k !== "people")];
  $("chips").innerHTML = `<span class="mut" style="font-size:11px;margin-right:6px">Read as <b style="color:var(--txt)">${(KIND[r.kind] || r.kind).toLowerCase()}</b> · ${r.people.length + r.total_records} results in ${r.seconds}s</span>` +
    chips.map(([k, n]) => `<button type="button" class="chip" data-f="${k}" aria-pressed="${filter === k}">${k} ${n}</button>`).join("");
  if (r.kind === "case") {
    const c = r.case;
    $("chips").innerHTML = `<span class="mut" style="font-size:11px">Read as <b style="color:var(--txt)">police case</b></span>`;
    $("p-sub").textContent = r.people.length ? "named as suspect in this case" : "";
    $("people").innerHTML = `<a href="/cases.html?id=${c.case_id}" style="display:block;text-decoration:none;color:var(--txt);background:#fff;border:1px solid var(--txt);border-left:6px solid var(--red);padding:16px 18px"><div class="cp" style="font-size:20px">${c.case_id} · ${esc(c.city.toUpperCase())}</div><div class="mut">${c.station_id} · ${dayLabel(c.reported_at)} · ${esc(c.crime_type)}</div><p style="margin:8px 0 0">${esc(c.description)}</p><div class="cp" style="margin-top:8px;letter-spacing:.12em">OPEN CASE & SIMILAR CASES →</div></a>` + r.people.map(personCard).join("");
    $("records").innerHTML = `<li class="empty">Cases aren’t linked to records; open the case to see similar cases at other stations.</li>`;
    return;
  }
  const showPeople = filter === "ALL" || filter === "PEOPLE";
  $("p-sub").textContent = r.people.length > 1 && r.kind === "name" ? `${r.people.length} match — pick the right one` : "";
  $("people").innerHTML = showPeople ? (r.people.length ? r.people.map(personCard).join("") : `<div class="empty">No person matches “${esc(r.query)}”.</div>`) : `<div class="empty">People hidden by the ${esc(filter)} filter.</div>`;
  const recs = r.records.filter((x) => filter === "ALL" || x.source_label === filter);
  $("records").innerHTML = filter === "PEOPLE" ? `<li class="empty">Records hidden by the PEOPLE filter.</li>` :
    recs.length ? recs.map(recordItem).join("") + (r.total_records > r.records.length ? `<li class="mut" style="padding-top:10px">Showing ${r.records.length} of ${r.total_records}.</li>` : "") : `<li class="empty">No records.</li>`;
  settleDelays(document.querySelector("main"));
}
$("chips").addEventListener("click", (e) => { const b = e.target.closest("button[data-f]"); if (b) { filter = b.dataset.f; render(); } });

async function run() {
  const q = $("q").value.trim();
  const url = new URL(location.href);
  if (q) url.searchParams.set("q", q); else url.searchParams.delete("q");
  history.replaceState(null, "", url);
  if (!q) { last = null; $("chips").innerHTML = ""; $("kind").hidden = true; return; }
  const mine = ++seq;
  try {
    const r = await api(`/api/search?q=${encodeURIComponent(q)}`);
    if (mine !== seq) return; // a newer search started
    last = r; filter = "ALL"; render();
    if (r.people.length || r.total_records) recent({ q, kind: KIND[r.kind] || r.kind });
  } catch (err) { showError($("people"), err); }
}

$("form").addEventListener("submit", (e) => { e.preventDefault(); clearTimeout(timer); run(); });
$("q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 300); });
recent();
const start = new URLSearchParams(location.search).get("q");
if (start) { $("q").value = start; run(); } else { $("q").focus(); }
