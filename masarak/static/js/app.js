/* Masarak — page behaviour (no framework). */
window.Masarak = (function () {
  const csrf = () => (document.querySelector('meta[name="csrf-token"]') || {}).content || "";
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const sar = n => "SAR " + Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const getJSON = url => fetch(url, { headers: { Accept: "application/json" } }).then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });
  const postJSON = (url, body) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() }, body: JSON.stringify(body || {}) })
    .then(r => r.json().then(j => { if (!r.ok) throw new Error(j.error || "HTTP " + r.status); return j; }));

  /* confirm before destructive submits: <button data-confirm="…"> */
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-confirm]");
    if (b && !window.confirm(b.dataset.confirm)) e.preventDefault();
  });

  /* ---------------- home: live search ---------------- */
  function homeSearch() {
    const q = document.getElementById("q"), box = document.getElementById("results");
    if (!q) return;
    let t;
    q.addEventListener("input", () => {
      clearTimeout(t);
      t = setTimeout(async () => {
        if (!q.value.trim()) { box.hidden = true; return; }
        const res = await getJSON("/api/search?q=" + encodeURIComponent(q.value));
        box.hidden = false;
        const href = r => r.type === "restaurant" ? "/restaurant/" + r.id : r.type === "dish" ? "/food?dish=" + r.dish : r.type === "product" ? "/grocery" : r.type === "hotel" ? "/hotels" : "/ride?to=" + r.code;
        const label = { restaurant: "Food", dish: "Food", product: "Grocery", hotel: "Hotel", place: "Ride" };
        box.innerHTML = res.length ? res.map(r => '<a class="list-row" href="' + href(r) + '"><span class="grow"><strong>' + esc(r.title) + '</strong><br><span class="small muted">' + esc(r.sub) + '</span></span><span class="badge badge-neutral">' + label[r.type] + "</span></a>").join("")
          : '<p class="muted small" style="padding:14px">No results. Try “kabsa”, “milk” or “airport”.</p>';
      }, 200);
    });
  }

  /* ---------------- live prices (HungerStation / Ninja) ---------------- */
  function livePrices(panel) {
    if (!panel) return;
    const kind = panel.dataset.kind;
    const status = panel.querySelector("#liveStatus"), table = panel.querySelector("#liveTable"), tbody = table.querySelector("tbody");
    let poll;
    function draw(items) {
      table.hidden = !items.length;
      tbody.innerHTML = items.map(i => "<tr><td>" + esc(i.name) + (i.category ? '<br><span class="xs muted">' + esc(i.category) + "</span>" : "") + "</td>" +
        "<td>" + esc(kind === "grocery" ? (i.product || "—") : i.vendor) + '</td><td class="t-end">' + sar(i.price) + "</td>" +
        '<td><a class="src-badge src-' + esc(i.source.toLowerCase()) + '" href="' + esc(i.url) + '" target="_blank" rel="noopener">' + esc(i.source) + " · " + esc(i.scraped_at) + "</a></td></tr>").join("");
    }
    async function search(q) {
      clearInterval(poll);
      status.textContent = "Checking live prices…";
      try {
        const res = await getJSON("/api/live?kind=" + kind + "&q=" + encodeURIComponent(q));
        const off = res.sources.filter(s => !s.ready);
        draw(res.items);
        if (!res.runs.length) {
          status.textContent = res.items.length ? res.items.length + " live prices" : off.length ? off.map(s => s.name + ": " + s.problem).join(" ") : "No live prices found for “" + q + "”.";
          return;
        }
        status.textContent = "Reading " + res.sources.filter(s => s.ready).map(s => s.name).join(" and ") + "…";
        poll = setInterval(async () => {
          const r = await getJSON("/api/live/runs?ids=" + res.runs.join(",") + "&q=" + encodeURIComponent(q));
          const run = r.runs[0];
          if (!r.done) { if (run) status.textContent = "Reading " + run.source + ": page " + run.pages_done + " of " + (run.pages_total || "…"); return; }
          clearInterval(poll);
          const items = res.items.concat(r.items || []);
          draw(items.sort((a, b) => a.price - b.price));
          const msgs = r.runs.filter(x => x.status !== "success").map(x => x.source + ": " + (x.message || x.status).split("\n")[0]);
          status.textContent = (items.length ? items.length + " live prices" : "No matching items on the pages read.") + (msgs.length ? " · " + msgs.join(" · ") : "");
        }, 1500);
      } catch (e) { status.textContent = "Live prices are unavailable right now."; }
    }
    const form = panel.querySelector("#liveForm");
    if (form) {
      form.addEventListener("submit", e => { e.preventDefault(); const v = panel.querySelector("#liveQ").value.trim(); if (v.length > 1) search(v); });
      search(panel.querySelector("#liveQ").value);
    } else search(panel.dataset.query);
  }

  /* ---------------- maps ---------------- */
  function makeMap(el) {
    if (!el || !window.L || !el.dataset.a) return null;
    const [a, b] = [el.dataset.a, el.dataset.b].map(s => s.split(",").map(Number));
    const map = L.map(el, { scrollWheelZoom: false });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap contributors" }).addTo(map);
    const pin = cls => L.divIcon({ className: "", html: '<div class="pin ' + cls + '"></div>', iconSize: [18, 18], iconAnchor: [9, 9] });
    const mid = [(a[0] + b[0]) / 2 + (b[1] - a[1]) * 0.12, (a[1] + b[1]) / 2 - (b[0] - a[0]) * 0.12];
    const path = [];
    for (let i = 0; i <= 60; i++) { const t = i / 60; path.push([(1 - t) ** 2 * a[0] + 2 * (1 - t) * t * mid[0] + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * mid[1] + t * t * b[1]]); }
    const line = L.polyline(path, { color: "#0E6B57", weight: 5 }).addTo(map);
    L.marker(a, { icon: pin("pin-a") }).addTo(map); L.marker(b, { icon: pin("pin-b") }).addTo(map);
    map.fitBounds(line.getBounds(), { padding: [36, 36] });
    let car = null;
    return {
      at: f => path[Math.max(0, Math.min(path.length - 1, Math.round(f * (path.length - 1))))],
      car(latlng) {
        if (!car) car = L.marker(latlng, { icon: L.divIcon({ className: "", html: '<div class="car-pin"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 16h14v-4l-2-5H7l-2 5z"/><circle cx="8" cy="17" r="1.6"/><circle cx="16" cy="17" r="1.6"/></svg></div>', iconSize: [34, 34], iconAnchor: [17, 17] }) }).addTo(map);
        else car.setLatLng(latlng);
      }
    };
  }
  function routeMap(el) { makeMap(el); }

  const LABEL = { placed: "Placed", accepted: "Accepted", preparing: "Preparing", on_the_way: "On the way", delivered: "Delivered", confirmed: "Confirmed",
    driver_on_way: "Driver on the way", arrived: "Driver arrived", in_trip: "On trip", completed: "Completed", cancelled: "Cancelled", refunded: "Refunded", failed: "Payment failed" };
  function tracking(card, mapEl) {
    const map = makeMap(mapEl);
    const service = mapEl ? mapEl.dataset.service : null;
    async function tick() {
      const p = await getJSON(card.dataset.url);
      const head = card.querySelector("#tHead");
      head.textContent = p.active && service && service !== "hotel" ? "About " + Math.max(1, Math.ceil(p.seconds_left / 60)) + " min" : (LABEL[p.status] || p.status);
      const bar = card.querySelector("#tBar");
      if (bar && p.step >= 0) bar.style.width = Math.round((p.step + 1) / p.steps.length * 100) + "%";
      card.querySelectorAll("#tSteps li").forEach((li, i) => { li.className = i < p.step ? "done" : i === p.step ? "current" : ""; });
      card.querySelector("#tBadge").innerHTML = '<span class="badge ' + (p.active ? "badge-warn" : "badge-good") + '">' + esc(LABEL[p.status] || p.status) + "</span>";
      if (map) {
        map.car(map.at(p.leg));
      }
      if (!p.active) { clearInterval(timer); if (card.dataset.active === "true") setTimeout(() => location.reload(), 800); }
    }
    const timer = setInterval(tick, 2000);
    tick();
  }

  /* ---------------- assistant ---------------- */
  function assistant() {
    const chat = document.getElementById("chat"), form = document.getElementById("composer"), input = document.getElementById("msg");
    function bubble(r) {
      return '<div class="bubble bot" dir="auto"><span>' + esc(r.text) + "</span>" +
        (r.list ? '<div class="stack" style="gap:6px">' + r.list.map(x => '<div class="opt"><span>' + esc(x.label) + '</span><span class="num">' + esc(x.value) + "</span></div>").join("") + "</div>" : "") +
        (r.actions ? '<div class="row-wrap">' + r.actions.map((a, i) => a.url ? '<a class="btn btn-sm' + (i === 0 ? " btn-primary" : "") + '" href="' + esc(a.url) + '">' + esc(a.label) + "</a>" : '<button class="btn btn-sm" data-say="' + esc(a.say) + '">' + esc(a.label) + "</button>").join("") + "</div>" : "") + "</div>";
    }
    async function send(text) {
      text = (text || "").trim(); if (!text) return;
      chat.insertAdjacentHTML("beforeend", '<div class="bubble me" dir="auto">' + esc(text) + '</div><div class="bubble bot typing" id="typing"><span></span><span></span><span></span></div>');
      window.scrollTo(0, document.body.scrollHeight);
      try { const r = await postJSON("/api/assistant", { text }); document.getElementById("typing").outerHTML = bubble(r); }
      catch (e) { document.getElementById("typing").outerHTML = '<div class="bubble bot">Sorry, I could not answer. Try again.</div>'; }
      window.scrollTo(0, document.body.scrollHeight);
    }
    chat.addEventListener("click", e => { const b = e.target.closest("[data-say]"); if (b) send(b.dataset.say); });
    form.addEventListener("submit", e => { e.preventDefault(); send(input.value); input.value = ""; });
    document.getElementById("clearChat").addEventListener("click", async () => { await postJSON("/api/assistant/clear"); location.reload(); });
    window.scrollTo(0, document.body.scrollHeight);
  }

  /* ---------------- admin ---------------- */
  function adminMenu() {
    const btn = document.getElementById("menuBtn"), side = document.getElementById("side"), scrim = document.getElementById("scrim");
    if (!btn) return;
    const set = open => { side.classList.toggle("open", open); scrim.hidden = !open; btn.setAttribute("aria-expanded", open); };
    btn.addEventListener("click", () => set(!side.classList.contains("open")));
    scrim.addEventListener("click", () => set(false));
  }
  function adminScraping() {
    document.querySelectorAll("[data-run]").forEach(btn => btn.addEventListener("click", async () => {
      const out = btn.parentElement.querySelector("[data-run-status]");
      btn.disabled = true; out.textContent = "Starting…";
      const { run } = await postJSON(btn.dataset.run);
      const timer = setInterval(async () => {
        const r = await getJSON("/admin/scraping/runs/" + run);
        out.textContent = r.status === "running" ? "Page " + r.pages_done + " of " + (r.pages_total || "…") + " · " + r.records + " items" : r.status + " · " + r.records + " items" + (r.message ? " · " + r.message.split("\n")[0] : "");
        if (r.status !== "running") { clearInterval(timer); btn.disabled = false; setTimeout(() => location.reload(), 2500); }
      }, 1500);
    }));
    document.querySelectorAll("[data-test]").forEach(form => form.addEventListener("submit", async e => {
      e.preventDefault();
      const out = form.querySelector("[data-test-out]");
      out.textContent = "Reading the page (robots.txt is checked first)…";
      const body = new FormData(form); body.append("csrf", csrf());
      const r = await fetch(form.dataset.test, { method: "POST", body }).then(x => x.json());
      if (r.error) { out.innerHTML = '<span class="error">' + esc(r.error) + "</span>"; return; }
      out.innerHTML = "<p><strong>" + esc(r.vendor) + "</strong> · " + r.count + " items found with the <span class=\"kbd\">" + esc(r.method || "none") + "</span> parser" + (r.cached ? " (cached page)" : "") + "</p>" +
        (r.items.length ? '<div class="table-wrap"><table class="table"><thead><tr><th>Item</th><th>Category</th><th class="t-end">Price</th></tr></thead><tbody>' +
        r.items.map(i => "<tr><td>" + esc(i.name) + "</td><td>" + esc(i.category || "") + '</td><td class="t-end">' + sar(i.price) + "</td></tr>").join("") + "</tbody></table></div>" : "");
    }));
  }

  return { homeSearch, livePrices, routeMap, tracking, assistant, adminMenu, adminScraping };
})();
