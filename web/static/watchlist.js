// Watchlist: GET/POST /api/watchlist, DELETE /api/watchlist/<id>
setupPage("WATCHLIST");
const $ = (id) => document.getElementById(id);
const LEVEL = { high: "red", medium: "ambo" };

function item(w, i) {
  const alerts = w.alerts.map((a) => `<li style="display:grid;grid-template-columns:110px 90px minmax(0,1fr) auto;gap:12px;padding:8px 0;border-top:1px solid var(--sub);font-size:12px">
<span class="cp">${dayLabel(a.time)} <span class="mut" style="font-family:var(--mono);font-weight:400">${hhmm(a.time)}</span></span>
<span><span class="tag ${LEVEL[a.level]}">${esc(a.kind.toUpperCase())}</span></span>
<span>${esc(a.text)}${a.other ? ` · <a href="/person.html?id=${a.other}">open</a>` : ""}</span>
<span class="mut">${a.record ? (a.record.startsWith("SYN-CASE") ? `<a href="/cases.html?id=${a.record}">${a.record}</a>` : esc(a.record)) : ""}</span></li>`).join("");
  return `<section class="panel enter" style="animation-delay:${(2.5 + i * 0.08).toFixed(2)}s;border-left:6px solid ${w.high ? "var(--red)" : w.alert_count ? "var(--amb)" : "var(--line2)"}">
<div class="panel-head"><div><a href="/person.html?id=${w.person_id}" class="cp" style="font-size:20px;letter-spacing:.06em;color:var(--txt);text-decoration:none">${esc(w.name.toUpperCase())}</a><span class="mut">${w.person_id} · ${esc(w.city)}${w.group ? ` · ${w.group}` : ""}${w.role ? ` · ${w.role}` : ""}</span></div>
<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="tag ${w.high ? "red" : w.alert_count ? "ambo" : ""}">${w.alert_count} ALERT${w.alert_count === 1 ? "" : "S"}${w.high ? ` · ${w.high} HIGH` : ""}</span><a class="btn" href="/evidence.html?person=${w.person_id}" target="_blank">EVIDENCE PACK</a><button class="btn" type="button" data-remove="${w.person_id}">REMOVE</button></div></div>
<div class="mut" style="font-size:11px;margin-top:6px">Watching since ${esc(w.since)} · added by ${esc(w.officer)} on ${esc(w.added_at.slice(0, 10))} as “${esc(w.added_as)}”${w.reason ? ` · ${esc(w.reason)}` : ""}</div>
<ul style="list-style:none;margin:10px 0 0;padding:0">${alerts || `<li class="empty">Nothing since ${esc(w.since)}.</li>`}</ul>
${w.alert_count > w.alerts.length ? `<div class="mut" style="font-size:11px;margin-top:6px">Showing ${w.alerts.length} of ${w.alert_count}.</div>` : ""}</section>`;
}

async function load() {
  try {
    const d = await api("/api/watchlist");
    $("w-total").innerHTML = d.items.length ? `${d.items.length} watched · <b>${d.total_alerts}</b> alerts · <b style="color:var(--red-t)">${d.high_alerts} high</b>` : "";
    $("w-list").innerHTML = d.items.length ? d.items.map(item).join("") : `<div class="empty">No one on the watchlist yet. Add someone above, or use WATCH on a person file.</div>`;
    settleDelays($("w-list"));
  } catch (err) { showError($("w-list"), err); }
}

$("w-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("w-q").value.trim();
  if (!q) return;
  const r = await send("POST", "/api/watchlist", { q, reason: $("w-reason").value.trim(), since: $("w-since").value });
  if (r.ok) { $("w-msg").innerHTML = `<span style="color:var(--mid)">Added ${esc(r.data.person_id)}.</span>`; $("w-q").value = $("w-reason").value = ""; load(); }
  else if (r.data.candidates) $("w-msg").innerHTML = `<span style="color:var(--red-t)">${esc(r.data.error)} — pick one:</span> ${r.data.candidates.map((c) => `<button type="button" class="chip" data-pick="${c.person_id}">${esc(c.name)} · ${c.person_id} · ${esc(c.city)}</button>`).join(" ")}`;
  else $("w-msg").innerHTML = `<span style="color:var(--red-t)">${esc(r.data.error || "Could not add")}</span>`;
});
document.addEventListener("click", async (e) => {
  const pick = e.target.closest("[data-pick]");
  if (pick) { $("w-q").value = pick.dataset.pick; $("w-form").requestSubmit(); }
  const rm = e.target.closest("[data-remove]");
  if (rm) { await send("DELETE", `/api/watchlist/${rm.dataset.remove}`); load(); }
});
const pre = new URLSearchParams(location.search).get("add");
if (pre) $("w-q").value = pre;
load();
