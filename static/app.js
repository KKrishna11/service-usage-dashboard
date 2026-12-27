const state = { service: "all", days: 30, search: "" };

const fmtInt = (n) => n == null ? "—" : n.toLocaleString("en-US");
const fmtPct = (n) => n == null ? "—" : `${n.toFixed(2)}%`;
const fmtMoney = (n) => n == null ? "—" : `$${n.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;

async function loadServices() {
  const res = await fetch("/api/services");
  const data = await res.json();
  const select = document.getElementById("service");
  for (const name of data.services) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    select.appendChild(option);
  }
  renderNotes(data.notes);
}

function renderNotes(notes) {
  const box = document.getElementById("notes");
  if (!notes || !notes.length) { box.innerHTML = ""; return; }
  box.innerHTML = `<h2>What I did to the data</h2><ul>${notes.map((n) => `<li>${escapeHtml(n)}</li>`).join("")}</ul>`;
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function renderCards(summary) {
  const cards = document.getElementById("cards");
  const worst = summary.per_service.find((s) => (s.error_rate_pct || 0) > 0);
  const latest = summary.latest_day || {};
  const overall = summary.overall || {};
  const items = [
    {
      label: "Error rate, latest day",
      value: fmtPct(latest.error_rate_pct),
      sub: `${fmtInt(latest.errors)} errors of ${fmtInt(latest.requests)} requests`,
      bad: (latest.error_rate_pct || 0) > (overall.error_rate_pct || 0) * 1.5,
    },
    {
      label: `Error rate, ${summary.days} days`,
      value: fmtPct(overall.error_rate_pct),
      sub: worst ? `worst service: ${escapeHtml(worst.service)} at ${fmtPct(worst.error_rate_pct)}` : "no errors recorded",
      bad: false,
    },
    {
      label: "Spend in window",
      value: fmtMoney(overall.cost_usd),
      sub: `${fmtInt(overall.requests)} requests across ${overall.days} days`,
      bad: false,
    },
  ];
  cards.innerHTML = items.map((item) => `
    <div class="card ${item.bad ? "bad" : ""}">
      <div class="label">${item.label}</div>
      <div class="value">${item.value}</div>
      <div class="sub">${item.sub}</div>
    </div>`).join("");
}

function renderCallout(summary) {
  const box = document.getElementById("callout");
  const worse = summary.getting_worse;
  if (!worse || worse.change_pct_points <= 0) { box.hidden = true; return; }
  box.hidden = false;
  box.innerHTML = `<strong>${escapeHtml(worse.service)} is getting worse.</strong>
    Error rate went from ${fmtPct(worse.error_rate_before_pct)} to ${fmtPct(worse.error_rate_now_pct)}
    over the last three days, on ${fmtInt(worse.requests_now)} requests. That is a
    ${worse.change_pct_points.toFixed(2)} point rise.`;
}

function renderChart(series) {
  const chart = document.getElementById("chart");
  if (!series.length) { chart.innerHTML = `<p class="empty">No days in this window.</p>`; return; }
  const max = Math.max(...series.map((d) => d.error_rate_pct || 0), 0.01);
  const bars = series.map((d) => {
    const rate = d.error_rate_pct || 0;
    const height = Math.max(2, Math.round((rate / max) * 100));
    const cls = rate >= 1 ? "bad" : rate >= 0.5 ? "warn" : "";
    return `<div class="bar ${cls}" style="height:${height}%" title="${d.date}: ${fmtPct(rate)} (${fmtInt(d.errors)} errors)"></div>`;
  }).join("");
  chart.innerHTML = bars + `<p class="chart-note">Peak ${fmtPct(max)} · red is 1% or worse, amber 0.5% to 1%</p>`;
}

function renderTable(rows) {
  const body = document.querySelector("#table tbody");
  const filtered = rows.filter((r) => r.service.includes(state.search));
  body.innerHTML = filtered.map((r) => `
    <tr>
      <td>${escapeHtml(r.service)}</td>
      <td class="num">${fmtInt(r.requests)}</td>
      <td class="num">${fmtInt(r.errors)}</td>
      <td class="num">${fmtPct(r.error_rate_pct)}</td>
      <td class="num">${r.p95_ms_median == null ? "—" : r.p95_ms_median + " ms"}</td>
      <td class="num">${fmtMoney(r.cost_usd)}</td>
    </tr>`).join("") || `<tr><td colspan="6" class="empty">No service matches that search.</td></tr>`;
}

async function refresh() {
  const query = `days=${state.days}&service=${encodeURIComponent(state.service)}`;
  const [summary, daily] = await Promise.all([
    fetch(`/api/summary?${query}`).then((r) => r.json()),
    fetch(`/api/daily?${query}`).then((r) => r.json()),
  ]);
  renderCards(summary);
  renderCallout(summary);
  renderChart(daily.series);
  renderTable(summary.per_service);
}

document.getElementById("service").addEventListener("change", (e) => { state.service = e.target.value; refresh(); });
document.getElementById("days").addEventListener("change", (e) => { state.days = Number(e.target.value); refresh(); });
document.getElementById("search").addEventListener("input", (e) => { state.search = e.target.value.toLowerCase(); refresh(); });

loadServices().then(refresh);
