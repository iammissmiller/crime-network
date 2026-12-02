// Evidence pack: GET /api/evidence?person= | case= | from=&to=  — print or "Save as PDF"
const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);

function table(s) {
  if (!s.rows.length) return `<p class="mut" style="font-size:11px;margin:6px 0 0">None.</p>`;
  const head = s.columns ? `<thead><tr>${s.columns.map((c) => `<th>${esc(c.toUpperCase())}</th>`).join("")}</tr></thead>` : "";
  return `<table>${head}<tbody>${s.rows.map((r) => `<tr>${r.map((c, i) => `<td${!s.columns && i === 0 ? ' style="width:190px;color:#5B616C"' : ""}>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

(async () => {
  try {
    const res = await fetch(`/api/evidence?${params}`, { headers: headers() });
    let p;
    try { p = await res.json(); } catch (e) {
      throw new Error(`The server answered with a web page instead of data (HTTP ${res.status}). It is probably still running the old code: stop python app.py with Ctrl+C and start it again.`);
    }
    if (!res.ok) throw new Error(p.error || `HTTP ${res.status}`);
    document.title = `Evidence pack — ${p.subject}`;
    $("sheet").innerHTML = `<div class="tools"><button class="btn" type="button" onclick="history.back()">← BACK</button><button class="btn primary" type="button" onclick="window.print()">PRINT / SAVE AS PDF</button></div>
<div style="display:flex;justify-content:space-between;gap:16px;align-items:flex-end;border-bottom:3px solid #14161A;padding-bottom:10px;margin-top:10px">
<div><div class="brand-sub">CRIME NETWORK ANALYSIS · EVIDENCE PACK · ${esc(p.kind.toUpperCase())}</div><div class="cp" style="font-size:26px;letter-spacing:.04em">${esc(p.subject)}</div></div>
<div style="text-align:right;font-size:11px" class="mid">Generated ${esc(p.generated_at.replace("T", " "))} UTC<br>by ${esc(p.generated_by)}</div></div>
<p style="font-size:11px;margin:8px 0 0" class="mid">${esc(p.data_note)} Every row names the source file or record it came from.</p>
${p.sections.map((s) => `<h2>${esc(s.title)}</h2>${table(s)}`).join("")}
<div style="margin-top:24px;padding-top:8px;border-top:1px solid #D9D5CB;font-size:10px" class="mid">SHA-256 of this pack’s content: <code style="word-break:break-all">${p.sha256}</code><br>Generate the pack again from the same data to check a printed copy: the fingerprint must match.</div>`;
    if (params.get("print") === "1") setTimeout(() => window.print(), 400);
  } catch (err) { showError($("sheet"), err); }
})();
