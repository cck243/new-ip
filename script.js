const form = document.getElementById("form");
const ipInput = document.getElementById("ip");
const go = document.getElementById("go");
const out = document.getElementById("out");

const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const row = (k, v) => `<div class="row"><span>${k}</span><span>${v ? esc(v) : "—"}</span></div>`;

async function lookup(ip) {
  out.innerHTML = '<p class="sub">Looking up…</p>';
  go.disabled = true;
  try {
    const res = await fetch("/api/lookup?ip=" + encodeURIComponent(ip));
    const json = await res.json();
    if (!json.ok) {
      out.innerHTML = `<p class="err">${esc(json.error)}</p>`;
      return;
    }
    const d = json.data;
    const short = [d.city, d.region, d.postal, d.country].filter(Boolean).join(", ");
    out.innerHTML = `<div class="card">
      ${row("IP address", d.ip)}
      ${row("Address", short)}
      ${row("Nearby area", d.nearby_area)}
      ${row("Timezone", d.timezone)}
      ${row("Provider (ISP)", d.isp)}
      <div class="coords">
        <div><small>Latitude</small><strong>${esc(d.lat)}</strong></div>
        <div><small>Longitude</small><strong>${esc(d.lon)}</strong></div>
      </div>
      <a class="map" target="_blank" rel="noopener" href="https://www.google.com/maps?q=${d.lat},${d.lon}">Open in Google Maps</a>
    </div>
    <p class="note">IP locations are approximate (usually the city or the provider's area).</p>`;
  } catch (e) {
    out.innerHTML = '<p class="err">Cannot reach the Python server. Make sure <b>python app.py</b> is running.</p>';
  } finally {
    go.disabled = false;
  }
}

form.addEventListener("submit", e => {
  e.preventDefault();
  const v = ipInput.value.trim();
  if (v) lookup(v);
});
document.getElementById("mine").addEventListener("click", () => { ipInput.value = ""; lookup(""); });
