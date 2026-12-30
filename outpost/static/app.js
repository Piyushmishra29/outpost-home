"use strict";
// Outpost's page. Plain JavaScript on purpose: nothing to build, and old tablets can run it.

const main = document.getElementById("main"), nav = document.getElementById("nav");
const sheet = document.getElementById("sheet"), toastBox = document.getElementById("toast");
const PAGES = ["home", "remote", "energy", "add", "settings"];
const TOGGLES = ["light", "switch", "input_boolean", "fan", "humidifier"];
let status = null, house = null, drawn = "", holding = false, waiting = {}, toastTimer = 0, scanResult = null, brands = null;
// The setup code arrives in the address after "#", which browsers never send over the network.
const setupCode = (location.hash.match(/^#setup=([A-Z0-9-]+)/i) || [])[1] || "";

function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else if (key === "style") Object.assign(el.style, value);
    else if (key === "value") el.value = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) if (child !== null && child !== undefined && child !== false) el.append(child);
  return el;
}

async function api(path, body) {
  let reply;
  try {
    reply = await fetch("/api/" + path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json", "X-Outpost": "1" }, body: JSON.stringify(body) });
  } catch (e) {
    throw new Error("Can't reach Outpost. Is the computer it runs on switched on?");
  }
  const data = await reply.json().catch(() => ({}));
  if (reply.status === 401 && status && status.stage !== "login") { start(); }
  if (!reply.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

function toast(text) {
  toastBox.textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastBox.textContent = ""; }, 5000);
}

// Runs a button's work: shows it's busy, and shows any problem in plain words.
async function busy(button, work, problemBox) {
  const label = button.textContent;
  button.disabled = true;
  button.classList.add("busy");
  if (problemBox) problemBox.hidden = true;
  try { return await work(); } catch (e) {
    if (problemBox) { problemBox.textContent = e.message; problemBox.hidden = false; } else toast(e.message);
  } finally { button.disabled = false; button.classList.remove("busy"); if (!button.textContent) button.textContent = label; }
}

function form(fields, action, work, extra) {
  const problem = h("p", { class: "note bad", role: "alert", hidden: true });
  const button = h("button", { class: "btn main", type: "submit" }, action);
  return h("form", { class: "stack", onsubmit: e => { e.preventDefault(); busy(button, work, problem); } },
    fields, problem, h("div", { class: "btns" }, button, extra));
}
function field(label, input, help) {
  return h("label", { class: "field" }, label, input, help ? h("span", { class: "quiet small" }, help) : null);
}
function alone(title, text, ...rest) {
  document.body.className = "alone";
  nav.hidden = true;
  main.replaceChildren(h("p", { class: "mark" }, "outpost"), h("div", { class: "stack" }, h("h1", {}, title), text ? h("p", { class: "quiet" }, text) : null, ...rest));
}

// First run, sign in, and linking Home Assistant

async function start() {
  try { status = await api("status"); } catch (e) {
    alone("Outpost isn't answering", e.message, h("div", {}, h("button", { class: "btn", onclick: start }, "Try again")));
    return;
  }
  if (sheet.open) sheet.close();
  if (status.stage === "setup") return showSetup();
  if (status.stage === "login") return showLogin();
  if (status.stage === "connect") return showConnect();
  document.body.className = "";
  nav.hidden = false;
  document.title = status.home_name + " · Outpost";
  if (location.hash === "#connected") { history.replaceState(null, "", "#home"); toast("Home Assistant is connected."); }
  house = null; drawn = "";
  route();
}

function showSetup() {
  const code = h("input", { type: "text", autocomplete: "off", autocapitalize: "characters", value: setupCode, required: true });
  const name = h("input", { type: "text", maxlength: 40, placeholder: "Home" });
  const pass = h("input", { type: "password", autocomplete: "new-password", minlength: 8, required: true });
  alone("Set up your home", "This takes a minute. Everything stays on this machine.",
    form([field("Setup code", code, "Shown in the window where you installed Outpost."), field("Name for your home", name),
      field("Choose a password", pass, "At least 8 characters. Share it with the people you live with.")], "Continue", async () => {
      await api("setup", { code: code.value, home_name: name.value, password: pass.value });
      history.replaceState(null, "", "/");
      await start();
    }));
}

function showLogin() {
  const pass = h("input", { type: "password", autocomplete: "current-password", required: true });
  alone("Sign in", "", form([field("Household password", pass)], "Sign in", async () => { await api("login", { password: pass.value }); await start(); }));
  pass.focus();
}

function connectForm(url) {
  const address = h("input", { type: "text", inputmode: "url", autocapitalize: "none", placeholder: "http://homeassistant.local:8123", value: url || "", required: true });
  const token = h("input", { type: "password", autocomplete: "off", required: true });
  return h("div", { class: "stack" },
    form([field("Home Assistant address", address)], "Connect", async () => { location.href = (await api("ha/start", { url: address.value })).go; }),
    h("details", {}, h("summary", { class: "quiet" }, "Connect with a token instead"), h("div", { class: "stack", style: { marginTop: "12px" } },
      h("p", { class: "quiet small" }, "In Home Assistant, open your profile, then Security, and create a long-lived access token. Fill in the address above too."),
      form([field("Token", token)], "Use this token", async () => { await api("ha/token", { url: address.value, token: token.value }); await start(); }))));
}

async function showConnect() {
  const failed = { "#connect-failed": "That sign-in didn't finish. Please try again.",
    "#connect-admin": "That Home Assistant account isn't an administrator. Sign in with one that is. The first account made in Home Assistant always is." }[location.hash];
  if (failed) history.replaceState(null, "", "/");
  const spot = h("div", { class: "stack" }, h("p", { class: "quiet busy" }, "Looking for Home Assistant on your network…"));
  alone("Connect Home Assistant", "Outpost uses Home Assistant to talk to your lights, plugs and other devices.",
    failed ? h("p", { class: "note bad", role: "alert" }, failed) : null, spot);
  let found = [];
  try { found = (await api("ha/find")).found; } catch (e) { /* the manual form below still works */ }
  if (!spot.isConnected) return;
  spot.replaceChildren(
    found.length
      ? h("div", { class: "stack" }, h("p", {}, "Found it. You'll sign in to Home Assistant, then come straight back here."), h("div", { class: "list" }, found.map(url => {
        const go = h("button", { class: "btn main", onclick: () => busy(go, async () => { location.href = (await api("ha/start", { url })).go; }) }, "Connect");
        return h("div", { class: "row" }, h("div", {}, h("b", {}, "Home Assistant"), h("span", { class: "quiet small" }, url)), go);
      })), h("details", {}, h("summary", { class: "quiet" }, "Use a different address"), h("div", { style: { marginTop: "12px" } }, connectForm())))
      : h("div", { class: "stack" }, h("p", { class: "note" }, "Couldn't find it. If you have Home Assistant, type its address. If you don't have it yet, the guide in docs/home-assistant.md shows how to install it."),
        connectForm(), h("div", {}, h("button", { class: "btn", onclick: showConnect }, "Look again"))));
}

// Pages

function page() { const p = location.hash.slice(1); return PAGES.includes(p) ? p : "home"; }

function route() {
  if (!status || status.stage !== "ready") return;
  const now = page();
  for (const a of nav.querySelectorAll("[data-page]")) a.dataset.page === now ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  drawn = "";
  main.replaceChildren(h("p", { class: "quiet" }, "Loading…"));
  window.scrollTo(0, 0);
  refresh();
}

let refreshing = false;
async function refresh() {
  if (!status || status.stage !== "ready" || refreshing) return;
  refreshing = true;
  const now = page();
  try {
    if (now === "home" || now === "remote") { house = await api("house"); if (page() === now) draw(now, house.devices, now === "home" ? drawHome : drawRemote); }
    else if (now === "energy") { const e = await api("energy"); if (page() === now) draw(now, e, () => drawEnergy(e)); }
    else if (!drawn && now === "add") { drawn = now; drawAdd(); }
    else if (!drawn && now === "settings") { const s = await api("settings"); if (page() === now) { drawn = now; drawSettings(s); } }
  } catch (e) {
    if (page() === now && status.stage === "ready") {
      drawn = "";
      main.replaceChildren(h("div", { class: "stack" }, h("h1", {}, "No reading right now"), h("p", { class: "note bad", role: "alert" }, e.message),
        h("div", { class: "btns" }, h("button", { class: "btn", onclick: refresh }, "Try again"), h("a", { class: "btn", href: "#settings" }, "Settings"))));
    }
  } finally {
    refreshing = false;
    if (page() !== now) refresh();
  }
}

// Redraws only when something changed, never under a finger, and keeps keyboard focus in place.
function draw(name, data, paint) {
  const mark = name + JSON.stringify(data) + JSON.stringify(waiting);
  if (mark === drawn || holding) return;
  drawn = mark;
  const focus = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.key : null;
  main.replaceChildren(...paint());
  if (focus) { const el = main.querySelector('[data-key="' + CSS.escape(focus) + '"]'); if (el) el.focus({ preventScroll: true }); }
}

function repaint() { drawn = ""; if (house && ["home", "remote"].includes(page())) draw(page(), house.devices, page() === "home" ? drawHome : drawRemote); }

async function act(device, action, value) {
  // A protected device asks every time, whatever the button. Only Stop goes straight through.
  const verb = { off: "Turn off", on: "Turn on", open: "Open", close: "Close", run: "Run", start: "Start", dock: "Dock" }[action];
  const question = verb ? verb + " " + device.name + "?" : "Change " + device.name + (action === "mode" ? " to " + nice(value).toLowerCase() : "") + "?";
  if (device.confirm && action !== "stop" && !window.confirm(question)) return repaint();
  waiting[device.id] = true;
  repaint();
  try { await api("control", { id: device.id, action, value }); } catch (e) { toast(e.message); }
  // Slow devices report back a moment later, so look twice.
  await new Promise(r => setTimeout(r, 500));
  delete waiting[device.id];
  drawn = "";
  await refresh();
  setTimeout(refresh, 1800);
}

const isOn = d => d.domain === "media_player" ? !["off", "standby", "unavailable"].includes(d.state) : d.state === "on";
const nice = s => { s = String(s || "").replace(/_/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };
const watts = w => w >= 1000 ? (w / 1000).toFixed(2) + " kW" : (w > 0 && w < 10 ? w.toFixed(1) : Math.round(w)) + " W";

function describe(d) {
  if (!d.online) return "Not answering";
  const parts = [];
  if (d.domain === "sensor") return d.reading + (d.unit === "%" || d.unit.startsWith("°") ? "" : " ") + d.unit;
  if (d.domain === "binary_sensor") return d.text;
  if (d.domain === "scene" || d.domain === "script") return d.domain === "scene" ? "Scene" : "Script";
  if (d.domain === "climate") parts.push(d.state === "off" ? "Off" : nice(d.state), d.current !== null && d.current !== undefined ? "now " + d.current + d.unit : "");
  else parts.push(nice(d.state));
  if (d.state === "on" && d.brightness) parts.push(d.brightness + "%");
  if (d.state === "on" && d.speed) parts.push(d.speed + "%");
  if (d.watts !== undefined && d.watts !== null && d.state === "on") parts.push(watts(d.watts));
  if (d.title) parts.push(d.title);
  return parts.filter(Boolean).join(", ");
}

function slider(d, action, value, min, max, label) {
  const el = h("input", { type: "range", min, max, value: value || min, "aria-label": label + " for " + d.name, "data-key": d.id + action, disabled: !d.online });
  const hold = () => { holding = true; };
  el.addEventListener("pointerdown", hold);
  el.addEventListener("pointerup", () => { holding = false; });
  el.addEventListener("pointercancel", () => { holding = false; });
  el.addEventListener("change", () => { holding = false; act(d, action, Number(el.value)); });
  return el;
}

function controls(d) {
  const can = a => d.controls.includes(a), out = [];
  const button = (text, action, value, pressed) => h("button", { class: "btn", disabled: !d.online || waiting[d.id], "data-key": d.id + action + (value || ""), "aria-pressed": pressed === undefined ? null : String(pressed),
    onclick: () => act(d, action, value) }, text);
  if (d.domain === "light" && d.state === "on" && can("brightness")) out.push(slider(d, "brightness", d.brightness, 1, 100, "Brightness"));
  if (d.domain === "fan" && d.state === "on" && can("speed")) out.push(slider(d, "speed", d.speed, 0, 100, "Speed"));
  if (d.domain === "cover") out.push(h("div", { class: "mini" }, can("open") && button("Open", "open"), can("stop") && button("Stop", "stop"), can("close") && button("Close", "close")));
  if (d.domain === "climate") {
    if (can("temperature") && d.target !== null && d.target !== undefined && d.state !== "off") {
      const step = by => Math.min(d.limits[1], Math.max(d.limits[0], Math.round((d.target + by) * 10) / 10));
      const cooler = button("−", "temperature", step(-d.step)), warmer = button("+", "temperature", step(d.step));
      cooler.setAttribute("aria-label", "Cooler"); warmer.setAttribute("aria-label", "Warmer");
      cooler.dataset.key = d.id + "cooler"; warmer.dataset.key = d.id + "warmer";
      out.push(h("div", { class: "mini" }, cooler, h("span", { class: "temp num" }, d.target + d.unit), warmer));
    }
    if (d.modes.length) out.push(h("div", { class: "mini" }, d.modes.map(m => button(nice(m), "mode", m, m === d.state))));
  }
  if (d.domain === "media_player" && isOn(d)) {
    if (can("play_pause")) out.push(h("div", { class: "mini" }, button(d.state === "playing" ? "Pause" : "Play", "play_pause")));
    if (can("volume") && d.volume !== undefined) out.push(slider(d, "volume", d.volume, 0, 100, "Volume"));
  }
  if (d.domain === "vacuum") out.push(h("div", { class: "mini" }, button("Start", "start"), button("Dock", "dock")));
  return out;
}

function toggle(d) {
  if (!d.controls.includes("on") || !d.controls.includes("off")) return d.controls.includes("run")
    ? h("button", { class: "btn", disabled: !d.online || waiting[d.id], "data-key": d.id + "run", onclick: () => act(d, "run") }, "Run") : null;
  return h("button", { class: "switch" + (waiting[d.id] ? " busy" : ""), role: "switch", "aria-checked": String(isOn(d)), "aria-label": d.name, disabled: !d.online || waiting[d.id],
    "data-key": d.id + "switch", onclick: () => act(d, isOn(d) ? "off" : "on") });
}

function card(d) {
  const alarm = d.domain === "binary_sensor" && d.state === "on" && ["smoke", "gas", "carbon_monoxide", "moisture"].includes(d.kind);
  const lit = d.online && (TOGGLES.includes(d.domain) || d.domain === "media_player") && isOn(d);
  return h("article", { class: "device" + (lit ? " on" : "") + (d.online ? "" : " off-air") + (alarm ? " alert" : "") },
    h("div", { class: "top" }, h("button", { class: "name", "data-key": d.id + "name", onclick: () => details(d) }, h("b", {}, d.name), h("span", { class: "num" }, describe(d))), toggle(d)), controls(d));
}

function byRoom(devices) {
  const rooms = new Map();
  for (const d of devices) { if (!rooms.has(d.room)) rooms.set(d.room, []); rooms.get(d.room).push(d); }
  return [...rooms];
}

let showHidden = false;
function drawHome() {
  const all = house.devices, plugged = new Set(all.filter(d => d.domain === "switch" && d.watts !== undefined).map(d => d.device_id));
  // Watts already shown on a plug, and batteries that are fine, don't need cards of their own.
  const shown = all.filter(d => (showHidden || !d.hidden) && !(d.kind === "power" && plugged.has(d.device_id)) && !(d.kind === "battery" && (!d.online || d.reading > 20)));
  const lights = all.filter(d => d.domain === "light" && isOn(d)).length, gone = shown.filter(d => !d.online).length, hidden = all.filter(d => d.hidden).length;
  const facts = [lights ? lights + (lights === 1 ? " light on" : " lights on") : "All lights off", gone ? gone + " not answering" : ""].filter(Boolean).join(", ");
  const top = h("div", { class: "head" }, h("div", {}, h("h1", {}, status.demo ? "Demo house" : house.home_name), h("p", { class: "quiet" }, facts)),
    hidden ? h("button", { class: "btn", onclick: () => { showHidden = !showHidden; repaint(); } }, showHidden ? "Hide hidden devices" : "Show " + hidden + " hidden") : null);
  if (!shown.length) return [top, h("div", { class: "note stack" }, h("p", {}, "No devices yet. Outpost can look around your network and add them."), h("div", {}, h("a", { class: "btn main", href: "#add" }, "Find my devices")))];
  return [top, ...byRoom(shown).map(([room, list]) => h("section", { class: "room" }, h("header", {}, h("h2", {}, room || "No room yet")), h("div", { class: "devices" }, list.map(card))))];
}

function drawRemote() {
  const list = house.devices.filter(d => !d.hidden && (d.controls.includes("run") || TOGGLES.includes(d.domain)));
  const lights = list.filter(d => d.domain === "light" && d.online && isOn(d) && !d.confirm);
  const allOff = h("button", { class: "btn", disabled: !lights.length, onclick: () => busy(allOff, async () => {
    const results = await Promise.allSettled(lights.map(d => api("control", { id: d.id, action: "off" })));
    const failed = results.filter(r => r.status === "rejected").length;
    toast(failed ? failed + " lights didn't answer." : "Lights off.");
    setTimeout(refresh, 600);
  }) }, "All lights off");
  const top = h("div", { class: "head" }, h("h1", {}, "Remote"), allOff);
  if (!list.length) return [top, h("p", { class: "note" }, "Lights, plugs and scenes appear here once you add them.")];
  return [top, ...byRoom(list).map(([room, items]) => h("section", { class: "room" }, h("header", {}, h("h2", {}, room || "No room yet")), h("div", { class: "tiles" }, items.map(d => {
    const run = d.controls.includes("run");
    return h("button", { class: "tile" + (waiting[d.id] ? " busy" : ""), "aria-pressed": run ? null : String(d.online && isOn(d)), disabled: !d.online || waiting[d.id], "data-key": d.id + "tile",
      onclick: () => act(d, run ? "run" : isOn(d) ? "off" : "on") }, h("b", {}, d.name), h("span", { class: "num" }, run ? "Tap to run" : describe(d)));
  }))))];
}

function money(amount, currency) {
  try { return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(amount); } catch (e) { return (currency ? currency + " " : "") + amount.toFixed(2); }
}

function drawEnergy(e) {
  const top = h("div", { class: "head" }, h("h1", {}, "Energy"));
  if (!e.meters.length) return [top, h("p", { class: "note" }, "None of your devices report power use yet. Smart plugs with energy monitoring show up here by themselves.")];
  const most = Math.max(...e.hours.map(x => x.kwh), 0.001), clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return [top,
    h("p", { class: "total num" }, e.watts >= 1000 ? (e.watts / 1000).toFixed(2) : Math.round(e.watts), h("small", {}, e.watts >= 1000 ? "kW" : "W")),
    h("div", { class: "facts num" }, h("span", {}, e.today.toFixed(2) + " kWh today"), e.cost !== null ? h("span", {}, money(e.cost, e.currency) + " today") : h("a", { class: "quiet", href: "#settings" }, "Set your electricity price")),
    h("p", { class: "quiet small", style: { marginTop: "8px" } }, "Only devices that measure power are counted. This isn't your whole house unless your main meter is connected."),
    h("section", { class: "section" }, h("h2", {}, "Last 24 hours"),
      h("div", { class: "bars", role: "img", "aria-label": "Energy used in each of the last 24 hours. Highest hour: " + most.toFixed(2) + " kilowatt hours." }, e.hours.map(x => h("i", { class: !x.recorded ? "none" : x.recorded < 0.8 ? "part" : null,
        title: clock(x.start) + ": " + (x.recorded ? x.kwh.toFixed(3) + " kWh" + (x.recorded < 0.8 ? " (partly recorded)" : "") : "not recorded"), style: { height: Math.max(1.5, x.kwh / most * 100) + "%" } }))),
      h("div", { class: "axis quiet small" }, h("span", {}, clock(e.hours[0].start)), h("span", {}, "Highest hour " + most.toFixed(2) + " kWh"), h("span", {}, "Now"))),
    h("section", { class: "section" }, h("h2", {}, "What's using it"), h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Device"), h("th", { class: "right" }, "Now"), h("th", { class: "right" }, "Today"), h("th", { class: "right" }, "Count it"))),
      h("tbody", {}, e.meters.map(m => h("tr", {}, h("td", {}, m.name, m.room ? h("span", { class: "quiet small" }, " " + m.room) : null), h("td", { class: "right num" }, m.watts === null || m.watts === undefined ? "–" : watts(m.watts)),
        h("td", { class: "right num" }, m.today.toFixed(2) + " kWh"), h("td", { class: "right" }, h("input", { type: "checkbox", checked: m.counted, "aria-label": "Count " + m.name + " in the total", "data-key": m.id + "count",
          onchange: async ev => { try { await api("device", { id: m.id, skip_energy: !ev.target.checked }); } catch (x) { toast(x.message); } refresh(); } })))))),
      h("p", { class: "quiet small", style: { marginTop: "10px" } }, "Untick a meter if another one already includes it, so nothing is counted twice."))];
}

// One device, up close

function openSheet(title, ...rest) {
  sheet.replaceChildren(h("div", { class: "stack" }, h("h2", { id: "sheet-title" }, title), ...rest));
  if (!sheet.open) sheet.showModal();
}

function details(d) {
  const room = h("select", {}, h("option", { value: "" }, "No room"), house.rooms.map(r => h("option", { value: r.id, selected: r.id === d.room_id }, r.name)), h("option", { value: "+new" }, "New room…"));
  const fresh = h("input", { type: "text", maxlength: 40 }), freshBox = field("Name of the new room", fresh);
  freshBox.hidden = true;
  room.onchange = () => { freshBox.hidden = room.value !== "+new"; };
  const hide = h("input", { type: "checkbox", checked: d.hidden }), ask = h("input", { type: "checkbox", checked: d.confirm });
  const warmth = d.controls.includes("warmth") && d.state === "on" ? h("label", { class: "field" }, "Warm to cool", slider(d, "warmth", d.warmth, d.warmth_range[0], d.warmth_range[1], "Colour warmth")) : null;
  openSheet(d.name, h("p", { class: "quiet num" }, describe(d)), warmth,
    form([d.movable ? field("Room", room) : null, freshBox, h("label", { class: "check" }, hide, "Hide this device"),
      d.controls.length ? h("label", { class: "check" }, ask, "Ask before switching it. Good for a fridge, router or garage door.") : null], "Save", async () => {
      const change = { id: d.id, hidden: hide.checked, confirm: ask.checked };
      if (d.movable && room.value === "+new") { if (!fresh.value.trim()) throw new Error("Give the new room a name."); change.new_room = fresh.value; }
      else if (d.movable && room.value !== d.room_id) change.room_id = room.value;
      await api("device", change);
      sheet.close(); drawn = ""; refresh();
    }, h("button", { class: "btn", type: "button", onclick: () => sheet.close() }, "Close")),
    h("p", { class: "quiet small" }, d.id));
}

// Adding devices

const POPULAR = [["tplink", "TP-Link Tapo and Kasa"], ["tuya", "Tuya and Smart Life"], ["hue", "Philips Hue"], ["wiz", "WiZ"], ["shelly", "Shelly"], ["matter", "Matter"], ["cast", "Google Cast"], ["esphome", "ESPHome"]];

function drawAdd() {
  const found = h("div", { class: "list" }, h("p", { class: "quiet busy" }, "Checking…")), nearby = h("div", { class: "list" });
  const scan = h("button", { class: "btn main", onclick: () => busy(scan, async () => {
    nearby.replaceChildren(h("p", { class: "quiet busy" }, "Listening for devices. This takes about 10 seconds…"));
    try { scanResult = await api("scan", {}); } finally { showNearby(); }
    loadFound();
  }) }, "Scan my network");

  async function loadFound() {
    try {
      const list = (await api("found")).found;
      found.replaceChildren(...(list.length ? list.map(f => h("div", { class: "row" }, h("div", {}, h("b", {}, f.name), h("span", { class: "quiet small" }, [f.brand !== f.name ? f.brand : "", f.detail].filter(Boolean).join(", "))),
        h("button", { class: "btn main", onclick: ev => busy(ev.target, () => flow({ op: "get", flow_id: f.flow_id }, false)) }, "Add")))
        : [h("p", { class: "quiet" }, "Nothing new is waiting. Try a scan, or pick a brand below.")]));
    } catch (e) { found.replaceChildren(h("p", { class: "note bad" }, e.message)); }
  }
  function showNearby() {
    if (!scanResult) return nearby.replaceChildren(h("p", { class: "quiet" }, "Run a scan to see what's nearby."));
    const list = scanResult.found;
    nearby.replaceChildren(...(list.length ? list.map(d => h("div", { class: "row" }, h("div", {}, h("b", {}, d.name || d.label), h("span", { class: "quiet small" }, [d.name ? d.label : "", d.model, d.ip].filter(Boolean).join(", "))),
      d.added ? h("span", { class: "quiet" }, "Added") : d.can_add ? h("button", { class: "btn", onclick: ev => busy(ev.target, () => flow({ op: "start", handler: d.handler }, true, d.ip)) }, "Add") : null))
      : [h("p", { class: "note" }, "Nothing answered. Check this machine is on the same Wi-Fi as your devices, not a guest network. Zigbee and Bluetooth devices won't show in a scan; add those by brand.")]));
  }
  const search = h("input", { type: "search", placeholder: "Search all brands", "aria-label": "Search all brands", oninput: showBrands }), grid = h("div", { class: "brands" });
  async function showBrands() {
    const text = search.value.trim().toLowerCase();
    if (text && !brands) { try { brands = (await api("brands")).brands; } catch (e) { return toast(e.message); } }
    const now = search.value.trim().toLowerCase();
    const list = now ? (brands || []).filter(b => b.name.toLowerCase().includes(now) || b.id.includes(now)).slice(0, 24).map(b => [b.handler, b.name]) : POPULAR;
    grid.replaceChildren(...(list.length ? list.map(([id, name]) => h("button", { class: "btn", onclick: ev => busy(ev.target, () => flow({ op: "start", handler: id }, true)) }, name)) : [h("p", { class: "quiet" }, "No brand by that name. Many brands are made by Tuya, so try that, or look for a Matter logo on the box.")]));
  }
  window.afterAdd = loadFound;
  main.replaceChildren(h("div", { class: "head" }, h("div", {}, h("h1", {}, "Add devices"), h("p", { class: "quiet" }, "Set the device up in its own app first, so it's on your Wi-Fi.")), scan),
    h("section", {}, h("h2", { style: { marginBottom: "12px" } }, "Found by Home Assistant"), found),
    h("section", { class: "section" }, h("h2", {}, "Seen on your network"), nearby),
    h("section", { class: "section" }, h("h2", {}, "Add by brand"), search, grid));
  loadFound(); showNearby(); showBrands();
}

// Home Assistant asks its own questions when adding a device. This shows them as ordinary forms.
async function flow(ask, started, host) {
  if (ask.op === "start" && ask.handler === "tuya" && !status.demo) {  // needs a QR code, which only Home Assistant can show
    const url = (await api("settings")).ha_url;
    return openSheet("Add Tuya", h("p", {}, "Tuya signs in with a QR code, so this one happens in Home Assistant. Have the Smart Life app ready. You'll need the User Code from its settings."),
      h("div", { class: "btns" }, h("a", { class: "btn main", href: url + "/_my_redirect/config_flow_start?domain=tuya", target: "_blank", rel: "noopener" }, "Open Home Assistant"), h("button", { class: "btn", onclick: () => sheet.close() }, "Close")));
  }
  const step = await api("flow", ask);
  const cancel = () => { if (started && step.flow_id && !["create_entry", "abort"].includes(step.type)) api("flow", { op: "cancel", flow_id: step.flow_id }).catch(() => {}); };
  const close = h("button", { class: "btn", type: "button", onclick: () => { cancel(); sheet.close(); } }, "Cancel");
  const title = step.title || "Add " + (step.brand || "device"), words = step.description ? h("p", { class: "quiet", style: { whiteSpace: "pre-line" } }, step.description) : null;
  const next = answers => flow({ op: "answer", flow_id: step.flow_id, answers }, started, host);
  const elsewhere = async text => {
    const url = (await api("settings")).ha_url;
    if (started) cancel();  // Home Assistant will start its own, with the brand already picked
    openSheet(title, words, h("p", {}, text), h("div", { class: "btns" }, url ? h("a", { class: "btn main", href: url + (started && step.handler ? "/_my_redirect/config_flow_start?domain=" + step.handler : "/config/integrations/dashboard"), target: "_blank", rel: "noopener" }, "Open Home Assistant") : null, close));
  };
  if (step.type === "create_entry") {
    if (window.afterAdd) window.afterAdd();
    return openSheet("Added", h("p", {}, step.message + " is ready. It may take a few seconds to appear."), h("div", { class: "btns" }, h("a", { class: "btn main", href: "#home", onclick: () => sheet.close() }, "See my devices"), h("button", { class: "btn", onclick: () => sheet.close() }, "Add another")));
  }
  if (step.type === "abort") {
    if (window.afterAdd) window.afterAdd();
    return openSheet(title, h("p", {}, step.message), h("div", {}, h("button", { class: "btn", onclick: () => sheet.close() }, "Close")));
  }
  if (step.type === "menu") return openSheet(title, words, h("div", { class: "list" }, step.options.map(o => h("button", { class: "btn", onclick: ev => busy(ev.target, () => next({ next_step_id: o.id })) }, o.label))), h("div", {}, close));
  if (step.type === "external") return openSheet(title, words, h("p", {}, "This brand needs you to sign in on its own page. Come back here afterwards."), h("div", { class: "btns" }, h("a", { class: "btn main", href: step.url, target: "_blank", rel: "noopener" }, "Sign in"),
    h("button", { class: "btn", onclick: ev => busy(ev.target, () => flow({ op: "get", flow_id: step.flow_id }, started, host)) }, "I've done that"), close));
  if (step.type === "progress" || step.type === "external_done" || step.type === "progress_done") {
    openSheet(title, words, h("p", { class: "quiet busy" }, "Working on it…"), h("div", {}, close));
    setTimeout(() => { if (sheet.open && close.isConnected) flow({ op: "get", flow_id: step.flow_id }, started, host).catch(e => toast(e.message)); }, 2000);
    return;
  }
  if (step.type !== "form") return elsewhere("This step has to be finished in Home Assistant.");

  const made = (step.fields || []).map(f => question(f, step, host));
  if (made.some(q => q === null)) return elsewhere("This device asks for something Outpost can't show yet. Finish adding it in Home Assistant, and it will appear here.");
  const general = step.errors && step.errors.base ? h("p", { class: "note bad", role: "alert" }, step.errors.base) : null;
  openSheet(title, words, general, form(made.map(q => q.el), step.fields.length ? "Continue" : "Add it", () => {
    const answers = {};
    for (const q of made) { const v = q.read(); if (v !== undefined) answers[q.name] = v; }
    return next(answers);
  }, close));
}

// Turns one Home Assistant question into an input. Returns null if it's a kind Outpost can't show.
function question(f, step, host) {
  const labels = step.labels || {}, wrong = step.errors && step.errors[f.name], label = labels[f.name] || nice(f.name), sel = f.selector || {};
  const help = (step.help || {})[f.name], preset = f.default !== undefined ? f.default : (f.description || {}).suggested_value;
  if (f.type === "expandable") {
    const inner = (f.schema || []).map(x => question(x, step, host));
    if (inner.some(q => q === null)) return null;
    return { name: f.name, el: h("details", {}, h("summary", { class: "quiet" }, label), h("div", { class: "stack", style: { marginTop: "12px" } }, inner.map(q => q.el))),
      read: () => { const out = {}; for (const q of inner) { const v = q.read(); if (v !== undefined) out[q.name] = v; } return out; } };
  }
  const wrap = (input, read) => ({ name: f.name, read, el: h("div", { class: "stack", style: { gap: "6px" } }, field(label, input, help), wrong ? h("span", { class: "note bad small" }, wrong) : null) });
  if (f.type === "boolean" || sel.boolean) {
    const box = h("input", { type: "checkbox", checked: preset === true });
    return { name: f.name, el: h("label", { class: "check" }, box, h("span", {}, label, help ? h("span", { class: "quiet small", style: { display: "block" } }, help) : null)), read: () => box.checked };
  }
  let options = f.options || (sel.select && sel.select.options);
  if (options) {
    options = Array.isArray(options) ? options.map(o => Array.isArray(o) ? { value: o[0], label: o[1] } : typeof o === "object" ? o : { value: o, label: /^[a-z]+(_[a-z0-9]+)+$/.test(o) ? nice(o) : o }) : Object.entries(options).map(([value, text]) => ({ value, label: text }));
    const many = f.type === "multi_select" || (sel.select && sel.select.multiple);
    if (sel.select && sel.select.custom_value && !options.length) {
      const text = h("input", { type: "text", required: f.required });
      return wrap(text, () => { const v = text.value.split(",").map(s => s.trim()).filter(Boolean); return v.length ? (many ? v : v[0]) : undefined; });
    }
    if (many) {
      const chosen = new Set(preset || []), boxes = options.map(o => [o.value, h("input", { type: "checkbox", checked: chosen.has(o.value) }), o.label]);
      return { name: f.name, el: h("fieldset", { style: { border: 0, padding: 0, margin: 0 } }, h("legend", {}, label), boxes.map(([, box, text]) => h("label", { class: "check" }, box, text))), read: () => boxes.filter(b => b[1].checked).map(b => b[0]) };
    }
    const pick = h("select", { required: f.required }, !f.required || preset === undefined ? h("option", { value: "" }, "Choose…") : null, options.map((o, i) => h("option", { value: String(i), selected: o.value === preset }, o.label)));
    return wrap(pick, () => pick.value === "" ? undefined : options[Number(pick.value)].value);
  }
  const numeric = ["integer", "float", "positive_int"].includes(f.type) || sel.number;
  if (f.selector && !sel.text && !sel.number) return null;
  if (!numeric && !["string", undefined].includes(f.type)) return null;
  const secret = f.secret || /pass|token|secret|api_key|^pin$/i.test(f.name) || (sel.text && sel.text.type === "password");
  const start = f.name === "host" && host ? host : preset;
  const input = h("input", { type: numeric ? "number" : secret ? "password" : "text", step: numeric ? (f.type === "integer" ? 1 : "any") : null, required: f.required, autocomplete: "off", autocapitalize: "none", value: start === undefined || start === null ? "" : String(start) });
  return wrap(input, () => input.value === "" ? (f.required ? "" : undefined) : numeric ? Number(input.value) : input.value);
}

function drawSettings(s) {
  const name = h("input", { type: "text", maxlength: 40, value: s.home_name }), price = h("input", { type: "number", min: 0, step: "any", value: s.price_per_kwh || "" });
  const currency = h("input", { type: "text", maxlength: 8, value: s.currency, placeholder: "From Home Assistant" });
  const old = h("input", { type: "password", autocomplete: "current-password", required: true }), next = h("input", { type: "password", autocomplete: "new-password", minlength: 8, required: true });
  const change = form([field("Current password", old), field("New password", next)], "Change password", async () => { await api("password", { old: old.value, new: next.value }); old.value = next.value = ""; toast("Password changed. Other devices are signed out."); });
  const off = h("button", { class: "btn", onclick: () => { if (window.confirm("Disconnect Home Assistant? Your devices stay set up there.")) busy(off, async () => { await api("ha/disconnect", {}); await start(); }); } }, "Disconnect");
  const out = h("button", { class: "btn", onclick: () => busy(out, async () => { await api("logout", {}); await start(); }) }, "Sign out");
  main.replaceChildren(h("div", { class: "head" }, h("h1", {}, "Settings")), h("div", { style: { maxWidth: "460px" } },
    form([field("Name of your home", name), field("Electricity price per kWh", price), field("Currency code", currency, "Three letters, like USD, EUR or INR.")], "Save", async () => {
      await api("settings", { home_name: name.value, price_per_kwh: price.value, currency: currency.value.toUpperCase() }); toast("Saved."); }),
    h("section", { class: "section stack" }, h("h2", {}, "Home Assistant"), h("p", { class: "quiet" }, status.demo ? "Not used in the demo." : "Connected."), status.demo ? null : h("div", { class: "btns" }, h("a", { class: "btn", href: s.ha_url, target: "_blank", rel: "noopener" }, "Open Home Assistant"), off)),
    status.demo ? null : h("section", { class: "section stack" }, h("h2", {}, "Password"), change, h("div", {}, out)),
    h("p", { class: "quiet small section" }, "Outpost " + s.version)));
}

window.addEventListener("hashchange", () => { if (status && status.stage === "ready") route(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
setInterval(() => { if (!document.hidden && !sheet.open) refresh(); }, 5000);
start();
