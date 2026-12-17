// HMI page logic: poll /api/state, render, send operator commands.
"use strict";

const $ = (id) => document.getElementById(id);
const BELT_X0 = 40, BELT_PX_PER_M = 425;            // svg x = 40 + pos * 425
const PES = [
  ["pe_infeed", 0.15, "INFEED"], ["pe_scan", 0.55, "SCAN"],
  ["pe_divert", 1.05, "DIVERT"], ["pe_exit", 1.50, "EXIT"],
];
const PERM_TEXT = {
  estop_ok: "E-stop healthy / reset", guard_closed: "Guard closed", air_ok: "Air pressure",
  drive_ok: "Drive healthy", no_trip: "No trip alarm", io_ok: "Remote I/O OK",
  auto_mode: "Auto mode", stop_released: "Stop PB released", takeaway_ready: "Reject take-away ready",
};
const TK_TEXT = [
  ["line_run", "Line demand (ST)", false], ["permissive", "Permissive chain", true],
  ["ready", "Ready (bin not full)", true], ["running", "M2 running (fb)", false],
  ["fault", "Fault latched", "bad"], ["bin_full", "Bin full", "bad"],
];

async function post(url, body) {
  const r = await fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) { console.warn(url, r.status, await r.text()); }
  return r.ok ? r.json() : null;
}

// ------------------------------------------------------------- static svg
function buildPes() {
  const g = $("pes");
  for (const [id, pos, label] of PES) {
    const x = BELT_X0 + pos * BELT_PX_PER_M;
    g.insertAdjacentHTML("beforeend",
      `<line x1="${x}" y1="104" x2="${x}" y2="160" stroke="#555" stroke-dasharray="2 2"/>` +
      `<circle id="m-${id}" cx="${x}" cy="104" r="6" class="pe"/>` +
      `<text x="${x}" y="96" class="lbl" text-anchor="middle">${label}</text>`);
  }
}

// ----------------------------------------------------------------- render
function setClass(el, cls, on) { if (el) el.classList.toggle(cls, !!on); }

function render(s) {
  $("clock").textContent = new Date().toLocaleTimeString();
  $("comm").textContent = s.connected ? "ONLINE" : "OFFLINE";
  $("comm").style.background = s.connected ? "#555" : "#c62828";
  const t = s.tags, io = s.io;
  if (!t || !io) return;

  $("mode").textContent = t.mode;
  $("step").textContent = `${t.step} ${t.step_name}`;
  setClass($("lamp-red"), "on", io.lamp_red);
  setClass($("lamp-amber"), "on", io.lamp_amber);
  setClass($("lamp-green"), "on", io.lamp_green);
  setClass($("horn"), "on", io.horn);

  // mimic
  setClass($("belt"), "run", t.status.motor_running);
  const motor = $("m-motor");
  motor.setAttribute("class", "motor" + (t.status.motor_running ? " run" : "") + (io.m1_ol_ok ? "" : " flt"));
  for (const [id] of PES) setClass($("m-" + id), "blk", io[id]);
  setClass($("m-pe_reject"), "blk", io.pe_reject);
  $("m-feeder").setAttribute("class", io.feeder_release ? "on" : "off");
  const rod = $("m-pusher");
  rod.setAttribute("height", io.div_extended ? 40 : (io.div_retracted ? 10 : 25));
  rod.setAttribute("class", "rod" + (io.div_extend ? " ext" : ""));
  $("m-weight").textContent = `${t.weight_g} g`;

  $("k-sp").textContent = `${t.speed_sp_mm_s} mm/s`;
  $("k-pv").textContent = `${t.speed_mm_s} mm/s`;
  $("k-ref").textContent = `${t.speed_ref_pct.toFixed(1)} %`;
  $("k-last").textContent = t.last_result === "-" ? "-" : `${t.last_weight_g} g ${t.last_result}`;
  $("k-total").textContent = t.counts.total;
  $("k-pass").textContent = t.counts.pass;
  $("k-rej").textContent = t.counts.reject;

  // setpoints (do not overwrite while the operator is typing)
  for (const [id, v] of [["sp-speed", t.speed_sp_mm_s], ["sp-wmin", t.weight_min_g], ["sp-wmax", t.weight_max_g],
    ["sp-bincap", t.takeaway.bin_capacity]]) {
    if (document.activeElement !== $(id)) $(id).value = v;
  }
  setClass(document.querySelector('[data-cmd="auto"]'), "active", t.mode === "AUTO");
  setClass(document.querySelector('[data-cmd="manual"]'), "active", t.mode === "MANUAL");

  // permissives
  $("perm").innerHTML = Object.entries(t.permissive)
    .map(([k, ok]) => `<li class="${ok ? "ok" : "nok"}">${PERM_TEXT[k] || k}</li>`).join("");

  // reject take-away (ladder program): status from %MW35, field bits from the I/O image
  const tk = t.takeaway;
  $("tk").innerHTML = TK_TEXT.map(([k, label, kind]) => {
    const on = tk[k], cls = kind === "bad" ? (on ? "bad" : "") : (on ? "on" : (kind === true ? "bad" : ""));
    return `<div class="${cls}">${label}</div>`;
  }).join("") +
    `<div class="${io.m2_run ? "on" : ""}">M2 contactor (Q)</div>` +
    `<div class="${io.m2_ol_ok ? "on" : "bad"}">M2 overload OK</div>` +
    `<div class="${io.bin_in_place ? "on" : "bad"}">Bin in place</div>` +
    `<div class="${io.bin_lamp ? "bad" : ""}">Bin beacon</div>`;
  const frac = tk.bin_capacity > 0 ? Math.min(1, tk.bin_count / tk.bin_capacity) : 0;
  $("bin-fill").style.width = `${Math.round(frac * 100)}%`;
  setClass($("bin-fill"), "full", tk.bin_full);
  $("bin-text").textContent = `${tk.bin_count} / ${tk.bin_capacity}`;

  // alarms
  const rows = t.alarms.map((a) =>
    `<tr class="${a.state}${a.trip ? "" : " warn"}"><td>${a.text}<br><small>${a.name}` +
    `${a.name === "JAM" ? " &middot; zone " + t.jam_zone : ""}${a.name === "PE_FAULT" ? " &middot; eye " + t.pe_fault_id : ""}</small></td>` +
    `<td>${a.trip ? "TRIP" : "WARN"}</td><td>${a.state.replace("_", " ")}</td>` +
    `<td>${a.unacked ? `<button data-ack="${a.name}">ACK</button>` : ""}</td></tr>`).join("");
  document.querySelector("#alm-table tbody").innerHTML = rows ||
    '<tr><td colspan="4" style="color:#666">no alarms</td></tr>';
  $("alm-count").textContent = t.alarms.length;
  setClass($("alm-count"), "alm", t.alarms.some((a) => a.active));
  $("journal").innerHTML = s.journal.map((e) =>
    `<div class="${e.kind}">${e.ts} ${e.kind.padEnd(7, " ")} ${e.text}</div>`).join("");

  // raw I/O
  $("io").innerHTML = Object.entries(io).map(([k, v]) =>
    `<div class="${v === true ? "on" : ""}">${k.padEnd(15, ".")} ${typeof v === "boolean" ? (v ? "1" : "0") : v}</div>`).join("");
  const d = t.diag;
  $("diag").textContent = `scan #${d.scan_count}  exec ${d.exec_last_us} us (max ${d.exec_max_us})  ` +
    `wake-up latency ${d.lat_last_us} us (max ${d.lat_max_us})  poll age ${s.age_s} s`;
}

function renderSim(p) {
  if (!p) return;
  $("items").innerHTML = p.items.map((it) => {
    const x = BELT_X0 + (it.x - 0.05) * BELT_PX_PER_M;
    return `<rect x="${x}" y="98" width="${0.10 * BELT_PX_PER_M}" height="22" class="item${it.jammed ? " jam" : ""}"/>` +
      `<text x="${x + 21}" y="113" class="lbl" text-anchor="middle">${Math.round(it.weight_g)}</text>`;
  }).join("");
  setClass($("sim-estop"), "pressed", p.panel.estop_pressed);
  $("sim-estop").textContent = p.panel.estop_pressed ? "E-STOP (PRESSED - click to pull out)" : "E-STOP";
  setClass($("sim-guard"), "active", p.panel.guard_open);
  setClass($("sim-bin"), "active", p.panel.bin_removed);
  $("sim-bin").textContent = p.panel.bin_removed ? "PUT REJECT BIN BACK (emptied)" : "PULL REJECT BIN";
  $("sim-guard").textContent = p.panel.guard_open ? "GUARD DOOR (OPEN)" : "GUARD DOOR";
  const f = p.faults, act = [];
  if (Object.keys(f.stuck).length) act.push("stuck " + JSON.stringify(f.stuck));
  if (f.jam_x !== null) act.push(`jam at x=${f.jam_x} m`);
  for (const k of ["overload", "air_loss", "io_freeze", "feeder_empty", "m2_overload", "m2_run_fb_broken"]) if (f[k]) act.push(k);
  if (f.analog_dropout.length) act.push("dropout " + f.analog_dropout.join(","));
  $("sim-faults").textContent = `active faults: ${act.length ? act.join(" | ") : "none"}   ` +
    `bins: accept ${p.accepted.length}, reject ${p.rejected.length}`;
  window._sim = p;
}

// ------------------------------------------------------------------ trend
function drawTrend(d) {
  const c = $("trend"), g = c.getContext("2d"), W = c.width, H = c.height;
  g.clearRect(0, 0, W, H);
  if (!d.t || d.t.length < 2) return;
  const t1 = d.t[d.t.length - 1], t0 = t1 - 120, ymax = 1000;
  const X = (t) => (t - t0) / 120 * (W - 40) + 35, Y = (v) => H - 15 - v / ymax * (H - 25);
  g.strokeStyle = "#ccc"; g.fillStyle = "#666"; g.font = "10px monospace"; g.lineWidth = 1;
  for (let v = 0; v <= ymax; v += 250) {
    g.beginPath(); g.moveTo(35, Y(v)); g.lineTo(W - 5, Y(v)); g.stroke(); g.fillText(String(v), 2, Y(v) + 3);
  }
  for (let s = 0; s <= 120; s += 30) g.fillText(`-${120 - s}s`, X(t0 + s) - 10, H - 2);
  const series = [["speed_sp", "#555", 1], ["speed_pv", "#1f5fa8", 1], ["speed_ref_pct", "#2f7d32", 10], ["weight_g", "#b26a00", 1]];
  for (const [k, col, scale] of series) {
    g.strokeStyle = col; g.lineWidth = 1.5; g.beginPath();
    d[k].forEach((v, i) => { if (d.t[i] < t0) return; const x = X(d.t[i]), y = Y(v * scale); i ? g.lineTo(x, y) : g.moveTo(x, y); });
    g.stroke();
  }
}
async function pollTrend() {
  try { drawTrend(await (await fetch("/api/trend")).json()); } catch (e) { /* keep polling */ }
  setTimeout(pollTrend, 1000);
}

// --------------------------------------------------------------- polling
async function poll() {
  try { render(await (await fetch("/api/state")).json()); } catch (e) { $("comm").textContent = "HMI?"; }
  setTimeout(poll, 250);
}
async function pollSim() {
  try { renderSim(await (await fetch("/api/sim/state")).json()); } catch (e) { /* sim optional */ }
  setTimeout(pollSim, 250);
}

// ----------------------------------------------------------------- events
document.addEventListener("click", (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  if (b.dataset.cmd === "start") {
    post("/api/cmd/start").then((r) => {
      const f = $("cmd-feedback");
      if (!r) return;
      f.className = "feedback " + (r.accepted ? "ok" : "nok");
      f.textContent = r.accepted ? "START accepted" :
        "START refused - missing: " + (r.blocked_by.map((k) => PERM_TEXT[k] || k).join(", ") || "sequence not stopped");
    });
  } else if (b.dataset.cmd) post(`/api/cmd/${b.dataset.cmd}`);
  if (b.dataset.ack) post(`/api/ack/${b.dataset.ack}`);
  if (b.dataset.pulse) post(`/api/sim/pulse/${b.dataset.pulse}`);
  if (b.dataset.fault) post("/api/sim/faults", JSON.parse(b.dataset.fault));
});
$("sim-clear").addEventListener("click", () => post("/api/sim/faults/clear"));
$("sim-estop").addEventListener("click", () =>
  post("/api/sim/panel", { estop_pressed: !(window._sim && window._sim.panel.estop_pressed) }));
$("sim-guard").addEventListener("click", () =>
  post("/api/sim/panel", { guard_open: !(window._sim && window._sim.panel.guard_open) }));
$("sim-bin").addEventListener("click", () =>
  post("/api/sim/panel", { bin_removed: !(window._sim && window._sim.panel.bin_removed) }));

// hold-to-run jog: refresh every 100 ms while held; the PLC drops the jog
// 300 ms after the last refresh (dead-man)
let jogTimer = null;
function jogStart() { if (!jogTimer) { post("/api/jog", { on: true }); jogTimer = setInterval(() => post("/api/jog", { on: true }), 100); } }
function jogStop() { if (jogTimer) { clearInterval(jogTimer); jogTimer = null; post("/api/jog", { on: false }); } }
$("jog").addEventListener("mousedown", jogStart);
$("jog").addEventListener("touchstart", jogStart);
for (const e of ["mouseup", "mouseleave", "touchend"]) $("jog").addEventListener(e, jogStop);

$("sp-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  post("/api/setpoints", {
    speed_sp: parseInt($("sp-speed").value, 10),
    weight_min: parseInt($("sp-wmin").value, 10),
    weight_max: parseInt($("sp-wmax").value, 10),
    bin_capacity: parseInt($("sp-bincap").value, 10),
  });
});

buildPes();
poll();
pollSim();
pollTrend();
