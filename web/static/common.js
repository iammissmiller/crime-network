// Shared helpers for every page: header, intro, fetch, formatting.
const NAV = [
  ["OVERVIEW", "/"], ["SEARCH", "/search.html"], ["PERSON", "/person.html"],
  ["LINK FINDER", "/link.html"], ["CASES", "/cases.html"], ["WATCHLIST", "/watchlist.html"], ["LOG", "/log.html"],
];

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const fmt = (n) => Number(n).toLocaleString("en-IN");
const inr = (n) => "₹" + fmt(n);
const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
const dayLabel = (iso) => `${iso.slice(8, 10)} ${MONTHS[Number(iso.slice(5, 7)) - 1]}`;
const hhmm = (iso) => iso.slice(11, 16);
const initialName = (name) => { const p = name.split(" "); return (p.length > 1 ? `${p[0][0]}. ${p.slice(1).join(" ")}` : name).toUpperCase(); };

// Who is using the app. There is no login yet: the name is typed once and kept in this browser,
// then sent with every request so the access log can record it.
function officerName() {
  try { return localStorage.getItem("cna-officer") || ""; } catch (e) { return ""; }
}
function askOfficer() {
  const name = (prompt("Your name or badge number (for the access log):", officerName()) || "").trim().slice(0, 60);
  if (name) { try { localStorage.setItem("cna-officer", name); } catch (e) { /* ignore */ } }
  const el = document.getElementById("officer");
  if (el) el.textContent = name || officerName() || "SET NAME";
}
function headers(extra = {}) {
  return { "X-Officer": officerName() || "unknown", ...extra };
}

async function api(path) {
  const res = await fetch(path, { headers: headers() });
  if (!res.ok) throw new Error(`${path} → HTTP ${res.status}`);
  return res.json();
}

// POST/DELETE that return the JSON body plus the status, so callers can show errors.
async function send(method, path, body) {
  const res = await fetch(path, { method, headers: headers({ "Content-Type": "application/json" }), body: body ? JSON.stringify(body) : undefined });
  let data = {};
  try { data = await res.json(); } catch (e) { /* empty body */ }
  return { ok: res.ok, status: res.status, data };
}

function header(active) {
  const nav = NAV.map(([name, href]) =>
    `<a href="${href}"${name === active ? ' aria-current="page"' : ""}>${name}</a>`).join("");
  const lamps = [0, 1, 2, 3, 4].map((k) => {
    const d = (0.2 + k * 0.4).toFixed(1);
    return `<div><span class="lamp" style="animation-delay:${d}s,2.3s"></span><span class="lamp" style="animation-delay:${d}s,2.3s"></span></div>`;
  }).join("");
  return `<div class="speed"></div>
<div class="topbar-in">
  <a class="brand" href="/"><span class="brand-badge">CNA</span><span><span class="brand-title" style="display:block">CRIME NETWORK ANALYSIS</span><span class="brand-sub">STAGE 06 · JAN 2026 · UTC</span></span></a>
  <nav class="nav" aria-label="Main">${nav}</nav>
  <div class="status"><div class="lights" role="img" aria-label="Start lights">${lamps}</div><span class="live"><i></i>LIVE</span><button type="button" id="officer" class="badge-out" title="Change the name used in the access log" style="cursor:pointer;background:transparent">${esc(officerName() || "SET NAME")}</button><span class="badge-out">FICTIONAL DATA</span></div>
</div>`;
}

// Start lights play once per visit; later pages keep only the fast panel slide-in.
function setupPage(active) {
  const bar = document.getElementById("topbar");
  if (bar) bar.innerHTML = header(active);
  const who = document.getElementById("officer");
  if (who) who.addEventListener("click", askOfficer);
  let seen = false;
  try { seen = sessionStorage.getItem("cna-intro") === "1"; sessionStorage.setItem("cna-intro", "1"); } catch (e) { /* storage blocked */ }
  if (seen) {
    document.body.classList.add("no-intro");
    // shift every delay down so panels arrive immediately instead of after the lights
    document.querySelectorAll("[style*='animation-delay']").forEach((n) => shiftDelay(n, 2.3));
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
      const q = document.querySelector("input[type=search]");
      if (q) { e.preventDefault(); q.focus(); q.select(); }
    }
  });
}

function shiftDelay(node, by) {
  const d = node.style.animationDelay;
  if (!d) return;
  node.style.animationDelay = d.split(",").map((v) => `${Math.max(0, parseFloat(v) - by).toFixed(2)}s`).join(",");
}

// Call after rendering dynamic content so it also skips the intro delay.
function settleDelays(root) {
  if (document.body.classList.contains("no-intro")) root.querySelectorAll("[style*='animation-delay']").forEach((n) => shiftDelay(n, 2.3));
}

function showError(target, err) {
  target.innerHTML = `<div class="error"><b>Couldn’t load data.</b> ${esc(err.message)}<br>Is <code>python app.py</code> running?</div>`;
}
