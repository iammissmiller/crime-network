// Access log: GET /api/log
setupPage("LOG");
const $ = (id) => document.getElementById(id);
const td = (html, extra = "") => `<td style="padding:7px 10px;border-bottom:1px solid var(--sub);${extra}">${html}</td>`;
const th = (t) => `<th style="text-align:left;padding:8px 10px;font-weight:500;font-size:10px;letter-spacing:.14em;border-bottom:1px solid var(--line)" class="mut">${t}</th>`;
let filled = false;

function target(t) {
  if (!t) return "—";
  if (/^P\d{4}$/.test(t)) return `<a href="/person.html?id=${t}">${t}</a>`;
  if (/^SYN-CASE-\d+$/.test(t)) return `<a href="/cases.html?id=${t}">${t}</a>`;
  const m = t.match(/^(P\d{4})→(P\d{4})$/);
  if (m) return `<a href="/link.html?from=${m[1]}&to=${m[2]}">${t}</a>`;
  return esc(t);
}

async function load() {
  const q = new URLSearchParams();
  if ($("f-officer").value) q.set("officer", $("f-officer").value);
  if ($("f-action").value) q.set("action", $("f-action").value);
  try {
    const d = await api(`/api/log?${q}`);
    if (!filled) {
      $("f-officer").innerHTML += d.officers.map((o) => `<option>${esc(o)}</option>`).join("");
      $("f-action").innerHTML += d.actions.map((a) => `<option>${esc(a)}</option>`).join("");
      filled = true;
    }
    $("l-sub").textContent = `${d.total} entries in total · showing the latest ${d.entries.length}. Opening this page is not itself logged.`;
    $("log").innerHTML = `<thead><tr>${th("TIME (UTC)")}${th("OFFICER")}${th("ACTION")}${th("TARGET")}${th("DETAIL")}${th("FROM")}</tr></thead><tbody>${d.entries.map((e) =>
      `<tr>${td(esc(e.at.replace("T", " ").slice(0, 19)), "white-space:nowrap;color:var(--mid)")}${td(`<b>${esc(e.officer)}</b>`)}${td(`<span class="tag">${esc(e.action.toUpperCase())}</span>`)}${td(target(e.target))}${td(esc(e.detail || ""), "max-width:360px")}${td(esc(e.address || ""), "color:var(--mut)")}</tr>`).join("") || `<tr><td class="empty" colspan="6">Nothing logged yet.</td></tr>`}</tbody>`;
  } catch (err) { showError($("log"), err); }
}
$("f-officer").addEventListener("change", load);
$("f-action").addEventListener("change", load);
load();
