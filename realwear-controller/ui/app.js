/* RealWear Controller — interface logic. Talks to Python through window.pywebview.api. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  const S = {
    lang: "en", devices: [], selected: null, info: null, quick: null, history: [], apps: [],
    stay: true, userDisconnected: false, reconnecting: false, live: false, liveBusy: false,
    lastConnected: null, frozen: false, installed: false,
  };

  /* ---------------- i18n ---------------- */
  const T = (key, vars = {}) => {
    const s = (STRINGS[S.lang] && STRINGS[S.lang][key]) ?? STRINGS.en[key] ?? key;
    return s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ""));
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function applyLang(lang) {
    S.lang = STRINGS[lang] ? lang : "en";
    document.documentElement.lang = S.lang;
    $$("[data-i18n]").forEach((el) => (el.textContent = T(el.dataset.i18n)));
    $$("[data-i18n-html]").forEach((el) => (el.innerHTML = T(el.dataset.i18nHtml)));
    $$("[data-i18n-ph]").forEach((el) => (el.placeholder = T(el.dataset.i18nPh)));
    $$("[data-i18n-title]").forEach((el) => (el.title = el.ariaLabel = T(el.dataset.i18nTitle)));
    $$(".lang-toggle").forEach((seg) => {
      seg.dataset.value = S.lang;
      $$("button", seg).forEach((b) => b.setAttribute("aria-checked", String(b.dataset.lang === S.lang)));
    });
    renderDevice(); renderInfo(); renderQuick(); renderHistory(); renderApps(); renderPreview(); renderInstall(); renderFound(); renderLog();
    $("#live-badge") && ($("#live-badge").textContent = T("live_badge"));
  }

  async function setLang(lang) {
    applyLang(lang);
    await call("set_language", lang).catch(() => {});
    if (!S.quickCustom) S.quick = await call("default_quick").catch(() => S.quick);
    renderQuick();
  }

  /* ---------------- backend bridge ---------------- */
  let ready;
  const apiReady = new Promise((r) => (ready = r));
  if (window.pywebview && window.pywebview.api) ready();
  window.addEventListener("pywebviewready", () => ready());

  async function call(name, ...args) {
    await apiReady;
    return window.pywebview.api[name](...args);
  }
  const errText = (e) => (e && (e.message || e.toString())) || T("error");

  async function run(btn, name, args = [], onOk) {
    if (btn) btn.classList.add("busy"), (btn.disabled = true);
    try {
      const res = await call(name, ...args);
      if (onOk) await onOk(res);
      return res;
    } catch (e) {
      toast(errText(e), "err");
      logErr(errText(e));
      return undefined;
    } finally {
      if (btn) btn.classList.remove("busy"), (btn.disabled = false);
    }
  }

  /* ---------------- toasts, log, modal ---------------- */
  function toast(text, kind = "ok") {
    const el = document.createElement("div");
    el.className = `toast glass ${kind}`;
    el.innerHTML = `<svg><use href="#i-${kind === "err" ? "x" : "check"}"/></svg><span>${esc(text)}</span>`;
    $("#toasts").append(el);
    setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 300); }, kind === "err" ? 6000 : 3200);
  }

  // Log entries keep their translation key, so the log re-renders when the language changes.
  const logEntries = [];
  function log(key, vars = {}, err = false, extra = "") {
    logEntries.unshift({ at: new Date(), key, vars, err, extra });
    logEntries.length = Math.min(logEntries.length, 60);
    renderLog();
  }
  const logErr = (text) => log(null, {}, true, text);
  function renderLog() {
    const loc = S.lang === "fr" ? "fr-FR" : "en-GB";
    $("#log").innerHTML = logEntries.map((e) =>
      `<div class="${e.err ? "err" : ""}"><span>${e.at.toLocaleTimeString(loc)}</span>${esc((e.key ? T(e.key, e.vars) : "") + e.extra)}</div>`).join("");
  }

  function modal({ title, text = "", body = null, okText, danger = false }) {
    return new Promise((resolve) => {
      $("#modal-title").textContent = title;
      $("#modal-text").textContent = text;
      const bodyEl = $("#modal-body");
      bodyEl.innerHTML = "";
      if (body) bodyEl.append(body);
      $("#modal-ok").textContent = okText || T("ok");
      $("#modal-ok").style.background = danger ? "linear-gradient(180deg,#ff7a7e,#e5383f)" : "";
      $("#modal-cancel").textContent = T("cancel");
      $("#modal").hidden = false;
      const field = bodyEl.querySelector("input,textarea");
      (field || $("#modal-ok")).focus();
      const done = (v) => { $("#modal").hidden = true; $("#modal-ok").onclick = $("#modal-cancel").onclick = null; resolve(v); };
      $("#modal-ok").onclick = () => done(field ? field.value : true);
      $("#modal-cancel").onclick = () => done(null);
    });
  }
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#modal").hidden) $("#modal-cancel").click(); });

  /* ---------------- navigation ---------------- */
  function go(page) {
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.nav === page));
    $$(".page").forEach((p) => p.classList.toggle("active", p.dataset.page === page));
    if (page === "apps" && !S.apps.length && S.selected) loadApps();
    if (page !== "remote" && S.live) setLive(false);
  }
  $$(".nav-item").forEach((b) => b.addEventListener("click", () => go(b.dataset.nav)));

  /* ---------------- devices ---------------- */
  const current = () => S.devices.find((d) => d.serial === S.selected);
  const isReady = () => current()?.state === "device";

  function renderDevice() {
    const d = current();
    const dotTop = $("#top-dot"), dotSide = $("#side-dot"), link = $("#device-link");
    const cls = !d ? "" : d.state === "device" ? "on" : "warn";
    dotTop.className = dotSide.className = `dot ${cls}`;
    if (!d) {
      $("#device-name").textContent = T("no_headset");
      link.hidden = true;
      $("#side-state").textContent = T("state_offline");
      $("#side-sub").textContent = "—";
      $("#battery-mini").hidden = true;
      return;
    }
    $("#device-name").textContent = d.model || d.serial;
    link.hidden = false;
    link.textContent = T(d.wifi ? "via_wifi" : "via_usb");
    link.className = `chip ${d.wifi ? "" : "usb"}`;
    $("#side-state").textContent = T(d.state === "device" ? "state_online" : d.state === "unauthorized" ? "state_auth" : "state_offline");
    $("#side-sub").textContent = d.serial;
  }

  function renderMenu() {
    const menu = $("#device-menu");
    if (!S.devices.length) { menu.innerHTML = `<p class="muted small" style="padding:10px 12px">${esc(T("menu_none"))}</p>`; return; }
    menu.innerHTML = S.devices.map((d) => `
      <button data-serial="${esc(d.serial)}">
        <span class="dot ${d.state === "device" ? "on" : "warn"}"></span>
        <span class="grow"><b>${esc(d.model || d.serial)}</b><br><small>${esc(d.serial)} · ${esc(T(d.wifi ? "via_wifi" : "via_usb"))} · ${esc(T("st_" + d.state) )}</small></span>
        ${d.serial === S.selected ? '<svg><use href="#i-check"/></svg>' : ""}
      </button>`).join("") +
      (current()?.wifi ? `<button data-act="disconnect"><svg><use href="#i-x"/></svg><span>${esc(T("menu_disconnect"))}</span></button>` : "");
  }
  $("#device-pill").addEventListener("click", (e) => {
    e.stopPropagation();
    renderMenu();
    $("#device-menu").hidden = !$("#device-menu").hidden;
  });
  $("#device-menu").addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    $("#device-menu").hidden = true;
    if (b.dataset.act === "disconnect") return disconnect();
    await selectDevice(b.dataset.serial);
  });
  document.addEventListener("click", () => ($("#device-menu").hidden = true));

  async function selectDevice(serial) {
    if (S.selected === serial) return;
    S.selected = serial;
    S.info = null; S.apps = [];
    await call("select", serial);
    renderDevice(); renderInfo(); renderApps();
    if (isReady()) refreshInfo();
  }

  async function refreshDevices(silent = true) {
    let res;
    try { res = await call("devices"); }
    catch (e) { if (!silent) toast(errText(e), "err"); return; }
    S.devices = res.devices;
    const ready = S.devices.filter((d) => d.state === "device");
    let pick = S.devices.find((d) => d.serial === S.selected) ? S.selected : null;
    if (!pick) pick = (ready.find((d) => d.wifi) || ready[0] || S.devices[0] || {}).serial || null;
    if (pick !== S.selected) {
      if (!pick && S.selected && S.selected.includes(":")) S.lastConnected = S.selected;
      S.selected = pick;
      S.info = null; S.apps = [];
      await call("select", pick);
      if (pick && isReady()) refreshInfo();
      renderInfo(); renderApps();
    }
    renderDevice();
    if (!silent) log("found_n", { n: S.devices.length });
    maybeReconnect();
  }

  async function maybeReconnect() {
    const target = S.lastConnected;
    if (!S.stay || S.userDisconnected || S.reconnecting || !target || current()) return;
    S.reconnecting = true;
    log("reconnecting", { target });
    const [host, port] = target.split(":");
    try {
      await call("connect", host, Number(port));
      log("reconnected", { target });
      toast(T("reconnected", { target }));
      await refreshDevices();
    } catch { /* try again on the next tick */ }
    finally { setTimeout(() => (S.reconnecting = false), 8000); }
  }

  $("#btn-refresh").addEventListener("click", (e) => { e.stopPropagation(); refreshDevices(false); if (isReady()) refreshInfo(); });

  /* ---------------- headset info ---------------- */
  async function refreshInfo() {
    try { S.info = await call("info"); } catch (e) { S.info = null; }
    renderInfo();
  }

  // "43G" -> "43 GB" / "43 Go"
  const size = (v) => {
    const m = /^([\d.,]+)\s*([KMGT])?/i.exec(v || "");
    if (!m) return v;
    const unit = (m[2] || "").toUpperCase() + (S.lang === "fr" ? "o" : "B");
    return `${m[1].replace(".", S.lang === "fr" ? "," : ".")} ${unit}`;
  };

  function renderInfo() {
    const g = $("#info-grid"), info = S.info;
    $("#info-sub").textContent = T(info ? "info_live" : "info_none");
    $("#battery-mini").hidden = !info || info.battery_level == null;
    if (!info) { g.innerHTML = ""; return; }
    const lvl = info.battery_level ?? 0;
    $("#battery-mini span").textContent = `${lvl}%`;
    const ringColor = lvl <= 15 ? "var(--red)" : lvl <= 35 ? "var(--amber)" : "var(--green)";
    const tile = (k, v) => `<div class="tile"><small>${esc(T(k))}</small><b title="${esc(v)}">${esc(v || "—")}</b></div>`;
    const temp = info.battery_temp != null ? `${info.battery_temp.toLocaleString(S.lang)} °C` : "";
    g.innerHTML = `
      <div class="tile batt"><div class="ring" style="--p:${lvl};--ring:${ringColor}"><span>${lvl}%</span></div>
        <small>${esc(T("b_" + info.battery_status))}${temp ? " · " + esc(temp) : ""}</small></div>
      ${tile("i_model", info.model || info.manufacturer)}
      ${tile("i_android", info.android)}
      ${tile("i_ip", info.wifi_ip || T("not_on_wifi"))}
      ${tile("i_storage", info.storage_free ? T("storage_of", { free: size(info.storage_free), total: size(info.storage_total) }) : "")}
      ${tile("i_serial", info.serial)}
      ${tile("i_build", info.build)}`;
    if (info.wifi_ip && !$("#host").value) $("#host").value = info.wifi_ip;
    if (info.wifi_ip && !$("#pair-host").value) $("#pair-host").value = info.wifi_ip;
  }

  /* ---------------- wireless connection ---------------- */
  async function connect(host, port, btn) {
    await run(btn, "connect", [host, Number(port) || 5555], async (serial) => {
      S.userDisconnected = false;
      S.lastConnected = serial;
      toast(T("connected_to", { target: serial }));
      log("connected_to", { target: serial });
      await refreshDevices();
      await selectDevice(serial);
    });
  }
  $("#btn-connect").addEventListener("click", (e) => connect($("#host").value, $("#port").value, e.currentTarget));
  $("#host").addEventListener("keydown", (e) => e.key === "Enter" && $("#btn-connect").click());

  async function disconnect() {
    S.userDisconnected = true;
    await run($("#btn-disconnect"), "disconnect", [], async () => {
      toast(T("disconnected")); log("disconnected");
      S.selected = null; S.info = null;
      await refreshDevices();
      renderInfo();
    });
  }
  $("#btn-disconnect").addEventListener("click", disconnect);

  function renderFound() {
    const box = $("#found"), f = S.found;
    if (!f) { box.innerHTML = ""; return; }
    if (f.scanning) { box.innerHTML = `<p class="muted small">${esc(T("scanning", { subnet: "Wi-Fi" }))}</p>`; return; }
    if (!f.found.length) { box.innerHTML = `<p class="muted small">${esc(T("found_none", { subnet: f.subnet || "Wi-Fi" }))}</p>`; return; }
    box.innerHTML = f.found.map((h) => `
      <div class="found-item">
        <div class="card-icon ${h.kind === "pairing" ? "amber" : "teal"}" style="width:34px;height:34px;border-radius:11px"><svg><use href="#i-headset"/></svg></div>
        <div class="grow"><b>${esc(h.host)}:${h.port}</b><small>${esc(T("kind_" + h.kind))}${h.name ? " · " + esc(h.name) : ""}</small></div>
        ${h.kind === "pairing"
          ? `<button class="btn sm" data-pair="${esc(h.host)}" data-port="${h.port}">${esc(T("use_for_pair"))}</button>`
          : `<button class="btn sm primary" data-host="${esc(h.host)}" data-port="${h.port}">${esc(T("connect"))}</button>`}
      </div>`).join("");
  }
  $("#btn-discover").addEventListener("click", async (e) => {
    S.found = { scanning: true };
    renderFound();
    const res = await run(e.currentTarget, "discover");
    S.found = res || null;
    renderFound();
    if (res) log("found_n", { n: res.found.length });
  });
  $("#found").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.pair) { $("#pair-host").value = b.dataset.pair; $("#pair-port").value = b.dataset.port; $("#pair-code").focus(); return; }
    $("#host").value = b.dataset.host; $("#port").value = b.dataset.port;
    connect(b.dataset.host, b.dataset.port, b);
  });

  $("#btn-pair").addEventListener("click", (e) =>
    run(e.currentTarget, "pair", [$("#pair-host").value, $("#pair-port").value, $("#pair-code").value.replace(/\s/g, "")], () => {
      toast(T("paired")); log("paired");
      if (!$("#host").value) $("#host").value = $("#pair-host").value;
    }));

  $("#btn-usb-wifi").addEventListener("click", (e) =>
    run(e.currentTarget, "usb_to_wifi", [Number($("#port").value) || 5555], async (res) => {
      $("#host").value = res.host;
      S.lastConnected = res.serial; S.userDisconnected = false;
      toast(T("usb_done", { host: res.host })); log("usb_done", { host: res.host });
      await refreshDevices();
      await selectDevice(res.serial);
    }));

  $("#stay-connected").addEventListener("change", (e) => {
    S.stay = e.target.checked;
    call("save_settings", { stayConnected: S.stay });
  });

  /* ---------------- messaging ---------------- */
  const sender = () => $("#sender").value.trim();
  function renderPreview() {
    const text = $("#msg").value.trim();
    $("#pv-title").textContent = sender() || T("from_ph");
    $("#pv-text").textContent = text || T("pv_empty");
    $("#char-count").textContent = T("chars", { n: $("#msg").value.length });
    const now = new Date();
    $("#pv-clock").textContent = now.toLocaleTimeString(S.lang === "fr" ? "fr-FR" : "en-GB", { hour: "2-digit", minute: "2-digit" });
  }
  ["input", "change"].forEach((ev) => { $("#msg").addEventListener(ev, renderPreview); $("#sender").addEventListener(ev, renderPreview); });

  async function sendMessage(text, btn) {
    text = (text || "").trim();
    const res = await run(btn, "send_message", [sender(), text, $("#wake").checked]);
    if (!res) return false;
    S.history.unshift(res);
    renderHistory();
    toast(T("sent_ok"));
    log("sent_ok", {}, false, ` — ${text}`);
    const notif = $(".notif");
    notif.style.animation = "none"; void notif.offsetWidth; notif.style.animation = "";
    $("#pv-title").textContent = res.title;
    $("#pv-text").textContent = res.text;
    return true;
  }
  $("#btn-send").addEventListener("click", async (e) => {
    if (await sendMessage($("#msg").value, e.currentTarget)) { $("#msg").value = ""; $("#char-count").textContent = T("chars", { n: 0 }); }
  });
  $("#msg").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); $("#btn-send").click(); } });
  $("#btn-type").addEventListener("click", (e) => run(e.currentTarget, "type_text", [$("#msg").value], () => toast(T("typed_ok"))));

  function renderQuick() {
    const q = S.quick || [];
    $("#quick").innerHTML = q.map((m, i) =>
      `<button data-i="${i}" class="${/alert|alerte|urgent|danger/i.test(m) ? "alert" : ""}">${esc(m)}</button>`).join("");
  }
  $("#quick").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b) sendMessage(S.quick[+b.dataset.i], b);
  });
  $("#btn-edit-quick").addEventListener("click", async () => {
    const ta = document.createElement("textarea");
    ta.value = (S.quick || []).join("\n");
    const val = await modal({ title: T("quick_edit_title"), text: T("quick_edit_text"), body: ta });
    if (val == null) return;
    S.quick = val.split("\n").map((s) => s.trim()).filter(Boolean);
    S.quickCustom = true;
    renderQuick();
    call("save_settings", { quick: S.quick });
  });

  function renderHistory() {
    const h = $("#history");
    if (!S.history.length) { h.innerHTML = `<p class="muted small empty">${esc(T("history_empty"))}</p>`; return; }
    h.innerHTML = S.history.map((m, i) =>
      `<div class="bubble" data-i="${i}">${esc(m.text)}<small>${esc(T("delivered", { time: m.time }))}</small></div>`).join("");
  }
  $("#history").addEventListener("click", (e) => {
    const b = e.target.closest(".bubble");
    if (b) { $("#msg").value = S.history[+b.dataset.i].text; renderPreview(); $("#msg").focus(); }
  });
  $("#sender").addEventListener("change", () => call("save_settings", { sender: sender() }));
  $("#wake").addEventListener("change", () => call("save_settings", { wake: $("#wake").checked }));

  /* ---------------- remote control ---------------- */
  $$("[data-key]").forEach((b) => b.addEventListener("click", () =>
    run(null, "key", [b.dataset.key], () => { if (S.live) setTimeout(capture, 350); })));

  $("#btn-reboot").addEventListener("click", async () => {
    const ok = await modal({ title: T("reboot_title"), text: T("reboot_text"), okText: T("reboot_ok"), danger: true });
    if (ok) run(null, "reboot", [], () => toast(T("reboot_sent")));
  });

  function showScreen(dataUrl) {
    const img = $("#screen");
    img.src = dataUrl;
    $("#screen-empty").hidden = true;
  }
  async function capture(btn) {
    if (S.liveBusy) return;
    S.liveBusy = true;
    try {
      const url = await (btn ? run(btn, "screenshot") : call("screenshot"));
      if (url) showScreen(url);
    } catch (e) { if (S.live) setLive(false); toast(errText(e), "err"); }
    finally { S.liveBusy = false; }
  }
  $("#btn-capture").addEventListener("click", (e) => capture(e.currentTarget));

  let liveTimer = null;
  function setLive(on) {
    S.live = on;
    $("#live").checked = on;
    clearInterval(liveTimer);
    $("#live-badge")?.remove();
    if (on) {
      const b = document.createElement("span");
      b.className = "live-badge"; b.id = "live-badge"; b.textContent = T("live_badge");
      $("#screen-frame").append(b);
      capture();
      liveTimer = setInterval(capture, 1500);
    }
  }
  $("#live").addEventListener("change", (e) => setLive(e.target.checked));

  $("#screen").addEventListener("click", async (e) => {
    const img = e.currentTarget, r = img.getBoundingClientRect();
    const fx = (e.clientX - r.left) / r.width, fy = (e.clientY - r.top) / r.height;
    const fr = $("#screen-frame").getBoundingClientRect();
    const rip = document.createElement("span");
    rip.className = "ripple";
    rip.style.left = `${e.clientX - fr.left}px`; rip.style.top = `${e.clientY - fr.top}px`;
    $("#screen-frame").append(rip);
    setTimeout(() => rip.remove(), 650);
    const url = await run(null, "tap", [fx, fy, img.naturalWidth, img.naturalHeight]);
    if (url) showScreen(url);
  });
  $("#btn-save-shot").addEventListener("click", (e) => run(e.currentTarget, "save_screenshot", [], (p) => p && toast(T("saved_to", { path: p }))));
  $("#btn-mirror").addEventListener("click", (e) => run(e.currentTarget, "scrcpy", [], () => toast(T("mirror_ok"))));

  /* ---------------- apps & files ---------------- */
  const appName = (pkg) => {
    const parts = pkg.split(".").filter((p) => !["com", "org", "net", "android", "app", "apps"].includes(p));
    return (parts[parts.length - 1] || pkg).replace(/[_-]/g, " ");
  };
  const hue = (s) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);

  async function loadApps(btn) {
    await run(btn, "packages", [$("#sys-apps").checked], (list) => { S.apps = list; renderApps(); });
  }
  function renderApps() {
    const box = $("#app-list");
    if (!S.apps.length) { box.innerHTML = `<p class="muted small empty">${esc(T(S.selected ? "apps_none" : "apps_empty"))}</p>`; return; }
    const q = $("#app-filter").value.toLowerCase();
    const list = S.apps.filter((p) => p.toLowerCase().includes(q) || appName(p).toLowerCase().includes(q));
    if (!list.length) { box.innerHTML = `<p class="muted small empty">${esc(T("apps_none"))}</p>`; return; }
    box.innerHTML = list.map((p) => {
      const h = hue(p);
      return `<div class="app" data-pkg="${esc(p)}">
        <div class="app-ico" style="background:linear-gradient(145deg,hsl(${h} 80% 62%),hsl(${(h + 40) % 360} 70% 45%))">${esc(appName(p)[0].toUpperCase())}</div>
        <div class="grow"><b>${esc(appName(p))}</b><small>${esc(p)}</small></div>
        <div class="acts">
          <button class="icon-btn" data-act="launch" title="${esc(T("app_launch"))}"><svg><use href="#i-play"/></svg></button>
          <button class="icon-btn" data-act="force_stop" title="${esc(T("app_stop"))}"><svg><use href="#i-stop"/></svg></button>
          <button class="icon-btn" data-act="uninstall" title="${esc(T("app_uninstall"))}"><svg><use href="#i-trash"/></svg></button>
        </div></div>`;
    }).join("");
  }
  $("#app-filter").addEventListener("input", renderApps);
  $("#sys-apps").addEventListener("change", () => loadApps());
  $("#btn-apps-refresh").addEventListener("click", (e) => loadApps(e.currentTarget));
  $("#app-list").addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-act]");
    if (!b) return;
    const pkg = b.closest(".app").dataset.pkg, app = appName(pkg), act = b.dataset.act;
    if (act === "uninstall") {
      const ok = await modal({ title: T("uninstall_title", { app }), text: T("uninstall_text"), okText: T("app_uninstall"), danger: true });
      if (!ok) return;
    }
    const msg = { launch: "launched", force_stop: "stopped", uninstall: "uninstalled" }[act];
    run(b, act, [pkg], () => { toast(T(msg, { app })); log(msg, { app }); if (act === "uninstall") loadApps(); });
  });
  $("#btn-install").addEventListener("click", (e) => run(e.currentTarget, "install_apk", [], (r) => {
    if (r) { toast(T("installed_apk", { file: r.file })); log("installed_apk", { file: r.file }); loadApps(); }
  }));
  $("#btn-push").addEventListener("click", (e) => run(e.currentTarget, "push_files", [$("#remote-dir").value], (r) => r && toast(T("pushed", { n: r.count, dir: r.dir }))));
  $("#btn-pull").addEventListener("click", async (e) => {
    const input = document.createElement("input");
    input.value = $("#remote-dir").value.replace(/\/?$/, "/");
    const path = await modal({ title: T("pull_title"), text: T("pull_text"), body: input });
    if (path) run(e.currentTarget, "pull", [path], (p) => p && toast(T("pulled", { path: p })));
  });
  $("#btn-photos").addEventListener("click", (e) => run(e.currentTarget, "pull", ["/sdcard/DCIM/"], (p) => p && toast(T("pulled", { path: p }))));
  $("#btn-url").addEventListener("click", (e) => run(e.currentTarget, "open_url", [$("#url").value.trim()], () => toast(T("opened_url"))));

  /* ---------------- shell ---------------- */
  async function runShell() {
    const cmd = $("#term-cmd").value.trim();
    if (!cmd) return;
    const out = $("#term-out");
    const res = await run($("#btn-run"), "shell", [cmd]);
    if (res === undefined) return;
    out.insertAdjacentHTML("beforeend", `<span class="cmd">$ ${esc(cmd)}</span>\n${esc(res)}\n\n`);
    out.scrollTop = out.scrollHeight;
    $("#term-cmd").select();
  }
  $("#btn-run").addEventListener("click", runShell);
  $("#term-cmd").addEventListener("keydown", (e) => e.key === "Enter" && runShell());

  /* ---------------- settings ---------------- */
  $$(".lang-toggle button").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));

  function showAdb(res) {
    $("#adb-path").textContent = res.adb || "—";
    $("#adb-version").textContent = res.adbVersion || "—";
  }
  async function downloadAdb(btn) {
    const bar = $("#dl-progress");
    bar.hidden = false;
    const timer = setInterval(async () => {
      const p = await call("progress");
      if (p != null) { $("i", bar).style.width = `${p}%`; btn.lastElementChild.textContent = T("downloading", { pct: p }); }
    }, 300);
    await run(btn, "download_adb", [], async (res) => {
      showAdb(res); toast(T("adb_ready")); log("adb_ready");
      await refreshDevices(false);
      startPolling();
    });
    clearInterval(timer);
    bar.hidden = true;
    btn.lastElementChild.textContent = T("download_adb");
  }
  $("#btn-download-adb").addEventListener("click", (e) => downloadAdb(e.currentTarget));
  $("#btn-browse-adb").addEventListener("click", (e) => run(e.currentTarget, "browse_adb", [], async (r) => { if (r) { showAdb(r); await refreshDevices(false); startPolling(); } }));

  function renderInstall() {
    const el = $("#install-state");
    if (!el) return;
    el.textContent = S.installed ? T("install_already") : S.frozen ? T("install_portable") : "";
  }
  $("#btn-install-me").addEventListener("click", (e) => run(e.currentTarget, "install_for_me", [], (p) => {
    S.installed = true; renderInstall(); toast(T("install_done", { path: p }));
  }));

  /* ---------------- start ---------------- */
  async function init() {
    const cfg = await call("init");
    S.frozen = cfg.frozen; S.installed = cfg.installed; S.stay = cfg.stayConnected;
    S.quickCustom = Array.isArray(cfg.quick);
    S.quick = S.quickCustom ? cfg.quick : await call("default_quick");
    $("#host").value = cfg.host || "";
    $("#port").value = cfg.port || 5555;
    $("#sender").value = cfg.sender || "";
    $("#wake").checked = cfg.wake;
    $("#stay-connected").checked = cfg.stayConnected;
    $("#app-version").textContent = cfg.version;
    showAdb(cfg);
    applyLang(cfg.lang);
    if (!cfg.adb) {
      go("settings");
      const ok = await modal({ title: T("adb_needed_title"), text: T("adb_needed"), okText: T("download_adb") });
      if (ok) await downloadAdb($("#btn-download-adb"));
      return;
    }
    if (cfg.host) S.lastConnected = `${cfg.host}:${cfg.port || 5555}`;
    await refreshDevices();
    startPolling();
  }

  let polling = false;
  function startPolling() {
    if (polling) return;
    polling = true;
    setInterval(refreshDevices, 5000);
    setInterval(() => isReady() && refreshInfo(), 60000);
  }

  applyLang("en");
  window.RW = { setLang, go, state: S };
  apiReady.then(init).catch((e) => toast(errText(e), "err"));
})();
