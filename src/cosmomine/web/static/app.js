"use strict";
// Presentation only. Secrets live in `state` in this page's memory and vanish when it closes.
const token = document.querySelector("meta[name=token]").content;
const main = document.getElementById("main"), tip = document.getElementById("tip");
const state = { status: null, catalogues: [], key: "", keyId: "", mapping: null, map: null, sealed: null, incoming: null };

// Small helpers --------------------------------------------------------------------------
function h(tag, attrs, ...kids) {
  const svg = ["svg", "g", "path", "circle", "rect", "line", "text"].includes(tag);
  const e = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "value" || k === "checked") e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(3)) if (kid !== null && kid !== undefined && kid !== false) e.append(kid);
  return e;
}
const tag = (kind) => h("span", { class: "tag " + kind }, { public: "Public", secret: "Secret", system: "System" }[kind]);
const lab = (text, forId, kind) => h("label", { for: forId }, text, kind ? [" ", tag(kind)] : null);
const hint = (text) => h("p", { class: "hint" }, text);
const field = (text, id, input, help, kind) => [lab(text, id, kind), Object.assign(input, { id }), help ? hint(help) : null];
const select = (options, value) => h("select", {}, options.map(([v, t]) => h("option", { value: v, selected: v === value }, t)));
const pairs = (rows) => h("dl", { class: "pairs" }, rows.filter(Boolean).map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
const table = (head, rows) => h("div", { class: "scroll" }, h("table", {},
  h("thead", {}, h("tr", {}, head.map((c) => h("th", { class: c.startsWith("#") ? "n" : null }, c.replace("#", ""))))),
  h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c, i) => h("td", { class: head[i].startsWith("#") ? "n" : null }, c === null || c === undefined ? "–" : c)))))));
const num = (v, d = 3) => v === null || v === undefined ? "–" : Number(v).toLocaleString("en", { maximumSignificantDigits: d });
const size = (n) => n >= 1048576 ? num(n / 1048576) + " MiB" : n >= 1024 ? num(n / 1024) + " KiB" : n + " B";
const mark = (ok) => h("span", { class: ok ? "pass" : "fail" }, ok ? "✓ Passed" : "✗ Failed");
const note = (kind, title, text) => h("div", { class: "note " + kind, role: kind === "bad" ? "alert" : "status" }, h("strong", {}, title), text ? h("p", {}, text) : null);

async function api(path, body) {
  let r, data;
  try {
    r = await fetch("/api/" + path, { method: body ? "POST" : "GET", headers: { "X-Cosmomine-Token": token, ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
    data = await r.json();
  } catch { throw new Error("COSMOMINE is not answering. Check that its window is still open."); }
  if (!r.ok) throw new Error(data.error.message[0].toUpperCase() + data.error.message.slice(1) + ".");
  return data;
}
function toBase64(bytes) { let s = ""; for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768)); return btoa(s); }
const fromBase64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const readFile = async (file) => toBase64(new Uint8Array(await file.arrayBuffer()));
function download(bytes, name, type = "application/octet-stream") {
  const url = URL.createObjectURL(new Blob([bytes], { type }));
  const a = h("a", { href: url, download: name }); a.click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
}
// Runs an action with its button disabled and puts any error in `out`.
function act(button, out, work) {
  return async () => {
    button.disabled = true; out.replaceChildren();
    try { await work(); } catch (e) { out.replaceChildren(note("bad", "That did not work", e.message)); }
    button.disabled = false;
  };
}
const button = (text, primary) => h("button", { type: "button", class: primary ? "primary" : null }, text);
function hover(el, text) {
  el.addEventListener("pointermove", (e) => { tip.textContent = text; tip.hidden = false; tip.style.left = Math.min(e.clientX + 14, innerWidth - 330) + "px"; tip.style.top = e.clientY + 16 + "px"; });
  el.addEventListener("pointerleave", () => { tip.hidden = true; });
  return el;
}
const head = (title, lead) => [h("h1", {}, title), h("p", { class: "lead" }, lead)];
const card = (title, ...kids) => h("section", { class: "card" }, title ? h("h2", {}, title) : null, kids);

// Overview -------------------------------------------------------------------------------
async function overview() {
  const s = state.status = await api("status"), e = s.environment;
  return [
    head("Overview", "COSMOMINE ties an encrypted message to a reproducible map of real stars at a chosen date. The secrecy comes from a standard cipher and a secret key. The stars are public and add no secrecy."),
    card("System status", h("dl", { class: "facts" },
      [["Catalogues ready", s.catalogues], ["With real star data", s.real_catalogues], ["Messages opened here", s.replay_entries], ["Experiment runs", s.runs], ["Current epoch", "J" + s.epoch_now]].map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, String(v))))),
      s.catalogue_problems.map((p) => note("bad", "A catalogue was refused", p))),
    card("How a message is protected", table(["Ingredient", "Label", "Where it comes from", "What it does"], [
      ["Star catalogue, epoch and map settings", tag("public"), "Gaia catalogue file on this computer", "Fixes which map a message belongs to. A different map cannot open the message."],
      ["Secret key or passphrase", tag("secret"), "Your operating system, or you", "The only thing that keeps the message confidential."],
      ["Salt, nonce and message number", tag("system"), "New for each message, then stored openly", "Gives every message its own encryption key."],
      ["Encrypted file", tag("public"), "AES-256-GCM or ChaCha20-Poly1305", "Any change to it or to its metadata is detected."]])),
    card("Software", pairs([["COSMOMINE", e.cosmomine], ["Python", e.python], ["Cryptography library", `cryptography ${e.cryptography}, ${e.openssl}`], ["System", e.platform]])),
    card("Limits to keep in mind", h("p", {}, "This is a research prototype. Its design has not been formally analysed or independently reviewed. Do not use it to protect information that matters.")),
  ];
}

// Catalogues -----------------------------------------------------------------------------
async function cataloguesPage() {
  state.catalogues = await api("catalogues");
  const detail = h("div");
  async function show(c) {
    const p = c.provenance, sample = await api(`catalogues/${encodeURIComponent(c.id)}/rows`);
    const link = (u) => /^https:\/\//.test(u || "") ? h("a", { href: u, target: "_blank", rel: "noreferrer noopener" }, u) : u;
    detail.replaceChildren(card(c.name,
      c.kind === "synthetic" ? note("warn", "Invented data", "These stars do not exist. Use this catalogue only for software tests.") : null,
      pairs([["Release", c.release], ["Records", c.records.toLocaleString("en")], ["Reference epoch", `J${c.reference_epoch} (${c.time_scale}), ${c.frame}`],
        p.origin && ["Origin", p.origin], p.origin_url && ["Source", link(p.origin_url)], p.obtained_from && ["Obtained from", link(p.obtained_from)], p.obtained_note && ["Note on the copy", p.obtained_note],
        p.accessed && ["Accessed", p.accessed], p.licence && ["Licence", h("span", {}, p.licence, p.licence_url ? [", ", link(p.licence_url)] : null)], p.licence_note && ["Licence note", p.licence_note], p.credit && ["Credit", p.credit],
        p.selection && ["Selection", p.selection], p.preprocessing && ["Preprocessing", p.preprocessing], ["Content SHA-256", h("code", {}, c.sha256)]]),
      h("details", {}, h("summary", {}, "Units and first 20 records"), h("p", { class: "hint" }, Object.entries(c.units).filter(([, u]) => u).map(([f, u]) => `${f}: ${u}`).join(", ")), table(sample.fields, sample.rows))));
  }
  const list = card("Installed", table(["Catalogue", "Kind", "Release", "#Stars", ""], state.catalogues.map((c) => {
    const b = button("Details"); b.onclick = () => show(c).catch((e) => detail.replaceChildren(note("bad", "That did not work", e.message)));
    return [c.name, h("span", { class: "tag plain" }, c.kind), c.release, c.records.toLocaleString("en"), b];
  })));
  // Import form
  const f = {}, out = h("div"), go = button("Import catalogue", true), units = state.status.options.units;
  const text = (k, label, help, value) => field(label, "imp-" + k, f[k] = h("input", { value: value || "" }), help);
  const file = h("input", { type: "file", accept: ".csv,text/csv", id: "imp-file" }), u = {};
  go.onclick = act(go, out, async () => {
    if (!file.files[0]) throw new Error("Choose a CSV file first.");
    const c = await api("catalogues", { file: await readFile(file.files[0]), id: f.id.value, name: f.name.value, release: f.release.value, epoch: f.epoch.value, source_url: f.url.value, licence: f.licence.value, selection: f.selection.value,
      pm_convention: f.pm.value, units: Object.fromEntries(Object.entries(u).map(([k, s]) => [k, s.value])) });
    await render(); main.prepend(note("ok", "Catalogue imported", `${c.name}: ${c.records} stars passed every check.`));
  });
  return [head("Catalogues", "Star data stored on this computer. Encryption and decryption never contact an online service."), list, detail,
    card("Import your own", h("p", {}, "A CSV from the Gaia Archive works as it is. One malformed record rejects the whole file, so nothing is dropped without you knowing."),
      lab("CSV file", "imp-file"), file, h("div", { class: "row" }, h("div", {}, text("id", "Short id", "Lower-case, for example gaia-dr3-mine")), h("div", {}, text("name", "Name")), h("div", {}, text("release", "Release", "For example Gaia DR3")), h("div", {}, text("epoch", "Reference epoch", "Julian year", "2016.0"))),
      h("div", { class: "row" }, h("div", {}, text("url", "Source address")), h("div", {}, text("licence", "Licence")), h("div", {}, text("selection", "Selection used", "The query, if you have it"))),
      h("details", {}, h("summary", {}, "Units and proper-motion convention"), h("div", { class: "row" }, Object.entries(units).map(([k, list]) => h("div", {}, field(k, "unit-" + k, u[k] = select(list.map((x) => [x, x]), list[0]))))),
        field("Proper motion in right ascension", "imp-pm", f.pm = select([["mu_alpha_star", "Already multiplied by cos(dec), as in Gaia"], ["mu_alpha", "Not multiplied by cos(dec)"]], "mu_alpha_star"))),
      h("div", { class: "actions" }, go), out)];
}

// Celestial map --------------------------------------------------------------------------
function defaults() {
  const real = state.catalogues.find((c) => c.id === "gaia-dr3-sample-1000") || state.catalogues[0];
  return { catalogue: real.id, epoch: "2026.5", count: 64, rank_by: "magnitude", shuffle_label: "", ordering: "declination", quantum_exponent: 10, propagation: "standard-model-1",
    mag_min: "", mag_max: "", parallax_snr_min: "", ruwe_max: "", cone_ra: "", cone_dec: "", cone_radius: "" };
}
function hammer(ra, dec) { // equal-area all-sky projection, RA increasing to the left as on the sky
  const l = -(((ra + 180) % 360) - 180) * Math.PI / 180, b = dec * Math.PI / 180, d = Math.sqrt(1 + Math.cos(b) * Math.cos(l / 2));
  return [400 + 390 * Math.cos(b) * Math.sin(l / 2) / d, 200 - 195 * Math.sin(b) / d];
}
function sky(m) {
  const line = (pts) => "M" + pts.map((p) => hammer(...p).map((v) => v.toFixed(1)).join(",")).join("L"), span = (a, b, n) => Array.from({ length: n + 1 }, (_, i) => a + (b - a) * i / n), g = [];
  for (const dec of [-60, -30, 0, 30, 60]) g.push(h("path", { class: "grid", d: line(span(-179.99, 179.99, 90).map((x) => [x + 360, dec])) }));
  for (const ra of [-120, -60, 0, 60, 120]) g.push(h("path", { class: "grid", d: line(span(-90, 90, 45).map((y) => [ra + 360, y])) }));
  for (const e of [180.01, 179.99]) g.push(h("path", { class: "axis", d: line(span(-90, 90, 60).map((y) => [e, y])) }));
  const labels = [[0, 0, "0h"], [90, 0, "6h"], [270, 0, "18h"], [0, 60, "+60°"], [0, -60, "−60°"]].map(([r, d, t]) => { const [x, y] = hammer(r, d); return h("text", { x: x + 4, y: y - 4 }, t); });
  return h("svg", { viewBox: "0 0 800 400", role: "img", "aria-label": `All-sky map with ${m.stars.length} selected stars. The table below lists them.` }, g,
    m.others.map(([r, d]) => { const [x, y] = hammer(r, d); return h("circle", { class: "other", cx: x.toFixed(1), cy: y.toFixed(1), r: 1.4 }); }), labels,
    m.stars.map((s, i) => { const [x, y] = hammer(s.ra, s.dec); return hover(h("circle", { class: "star", cx: x.toFixed(1), cy: y.toFixed(1), r: 5 }), `Position ${i + 1}: source ${s.source_id}, RA ${s.ra.toFixed(5)}°, Dec ${s.dec.toFixed(5)}°`); }));
}
async function mapPage() {
  state.catalogues = await api("catalogues");
  const m = state.mapping ||= defaults(), out = h("div"), err = h("div"), go = button("Build map", true), o = state.status.options, f = {};
  const words = { magnitude: "Brightest first", source_id: "Lowest source id first", public_shuffle: "Public shuffle", declination: "Declination at the epoch" };
  const input = (k, props) => f[k] = h("input", { value: String(m[k]), ...props });
  const read = () => { for (const [k, e] of Object.entries(f)) m[k] = ["count", "quantum_exponent"].includes(k) ? Number(e.value) : e.value.trim(); };
  const now = button("Use today"); now.onclick = async () => { f.epoch.value = (await api("status")).epoch_now; };
  const show = (r) => out.replaceChildren(
    card(`${r.stars.length} stars at J${r.config.epoch}`, sky(r), h("div", { class: "key" }, h("span", {}, h("i"), "In the map"), h("span", {}, h("i", { class: "o" }), "Other catalogue stars (at the reference epoch)")),
      h("h3", {}, "Map fingerprint ", tag("public")), h("code", {}, r.fingerprint),
      hint("Anyone with the same catalogue and settings gets exactly this value. It identifies the map; it is not a key.")),
    card(null, h("details", {}, h("summary", {}, "Stars in map order"), table(["#Position", "Source id", "#RA (deg)", "#Dec (deg)", "Grid cell x, y, z"], r.stars.map((s, i) => [i + 1, s.source_id, s.ra.toFixed(7), s.dec.toFixed(7), h("code", {}, s.cell.join(", "))]))),
      h("details", {}, h("summary", {}, "Full configuration"), h("pre", {}, JSON.stringify(r.config, null, 2))),
      hint(`${r.eligible} stars passed the filters. ${r.with_radial_velocity} of the chosen stars have a radial velocity, which the motion model used.`)));
  go.onclick = act(go, err, async () => { read(); state.map = await api("map", { mapping: m }); show(state.map); });
  if (state.map) show(state.map); else api("map", { mapping: m }).then((r) => { state.map = r; show(r); }).catch((e) => err.replaceChildren(note("bad", "That did not work", e.message)));
  const form = card("Settings",
    field("Catalogue", "m-cat", f.catalogue = select(state.catalogues.map((c) => [c.id, c.name]), m.catalogue)),
    field("Epoch", "m-epoch", input("epoch"), "Julian year from 1800 to 2200. Star positions are moved to this date."), h("div", { class: "actions" }, now),
    field("Number of stars", "m-count", input("count", { type: "number", min: 1, max: 5000 })),
    field("Choose stars by", "m-rank", f.rank_by = select(o.rankings.map((x) => [x, words[x]]), m.rank_by)),
    field("Order them by", "m-order", f.ordering = select(o.orderings.map((x) => [x, words[x]]), m.ordering)),
    h("details", {}, h("summary", {}, "Filters and precision"),
      h("div", { class: "row" }, h("div", {}, field("Magnitude from", "m-min", input("mag_min"))), h("div", {}, field("to", "m-max", input("mag_max")))),
      h("div", { class: "row" }, h("div", {}, field("Parallax / error at least", "m-snr", input("parallax_snr_min"))), h("div", {}, field("RUWE at most", "m-ruwe", input("ruwe_max")))),
      h("div", { class: "row" }, h("div", {}, field("Region RA", "m-cra", input("cone_ra"))), h("div", {}, field("Dec", "m-cdec", input("cone_dec"))), h("div", {}, field("Radius", "m-crad", input("cone_radius")))),
      field("Grid exponent", "m-q", input("quantum_exponent", { type: "number", min: 4, max: 14 }), "Positions are rounded to steps of 10 to the minus this number. 10 is about 0.02 milliarcseconds."),
      field("Public shuffle label", "m-label", input("shuffle_label"), "Only for the public shuffle. It is stored openly in the message."),
      field("Star motion", "m-prop", f.propagation = select([["standard-model-1", "Standard uniform motion"], ["none", "Ignore motion"]], m.propagation))),
    h("div", { class: "actions" }, go), err);
  return [head("Celestial map", "Choose stars and a date. The result is a reproducible, public description of the sky that a message can be tied to."), h("div", { class: "two" }, form, out)];
}

// Keys -----------------------------------------------------------------------------------
function setKey(k) { state.key = k.key; state.keyId = k.key_id; }
async function keysPage() {
  const out = h("div"), current = h("div"), make = button("Generate secret key", true), mix = h("input", { type: "checkbox", id: "k-mix" });
  function show() {
    if (!state.key) return current.replaceChildren(card("Current key", h("p", {}, "No key is loaded. Keys stay in this window's memory and disappear when you close it.")));
    const box = h("input", { type: "password", readonly: true, value: state.key, "aria-label": "Secret key" }), reveal = button("Show"), copy = button("Copy"), forget = button("Forget key"), msg = h("div");
    reveal.onclick = () => { const hidden = box.type === "password"; box.type = hidden ? "text" : "password"; reveal.textContent = hidden ? "Hide" : "Show"; };
    copy.onclick = act(copy, msg, async () => { await navigator.clipboard.writeText(state.key); msg.replaceChildren(note("ok", "Copied", "Clear your clipboard after pasting it somewhere safe.")); });
    forget.onclick = () => { state.key = state.keyId = ""; show(); };
    const pass = h("input", { type: "password", autocomplete: "new-password" }), save = button("Save protected key file");
    save.onclick = act(save, msg, async () => { const r = await api("keys/protect", { key: state.key, passphrase: pass.value }); download(fromBase64(r.file), `cosmomine-${r.key_id}.cosmokey`); pass.value = ""; });
    current.replaceChildren(card("Current key", h("p", {}, tag("secret"), " Key label ", h("code", {}, state.keyId), ". The label tells keys apart and reveals nothing about the key."), box, h("div", { class: "actions" }, reveal, copy, forget),
      field("Passphrase for the key file", "k-pass", pass, `At least ${state.status.options.min_passphrase} characters. The file is useless without it.`, "secret"), h("div", { class: "actions" }, save), msg));
  }
  make.onclick = act(make, out, async () => { setKey(await api("keys", { mix_observations: mix.checked })); show(); });
  const text = h("input", { type: "password", autocomplete: "off" }), use = button("Use this key"), out2 = h("div");
  use.onclick = act(use, out2, async () => { const key = text.value.trim(); setKey({ key, ...(await api("keys/check", { key })) }); text.value = ""; show(); });
  const file = h("input", { type: "file", accept: ".cosmokey" }), fpass = h("input", { type: "password", autocomplete: "off" }), open = button("Open key file");
  open.onclick = act(open, out2, async () => { if (!file.files[0]) throw new Error("Choose a key file first."); setKey(await api("keys/open", { file: await readFile(file.files[0]), passphrase: fpass.value })); fpass.value = ""; show(); });
  show();
  return [head("Keys", "The secret key is what protects your messages. The person who decrypts needs the same key, sent by a separate safe route."),
    card("New key", h("p", {}, "32 random bytes from your operating system's cryptographic generator. ", tag("system")),
      h("label", { class: "check", for: "k-mix" }, mix, h("span", {}, "Experiment: also mix in real TESS brightness measurements. They are public, so they are credited with 0 extra bits. The key keeps its full strength from the operating system.")), h("div", { class: "actions" }, make), out),
    current, card("Use an existing key", field("Key text", "k-text", text, "Starts with cosmokey1_", "secret"), h("div", { class: "actions" }, use), field("Or a protected key file", "k-file", file), field("Its passphrase", "k-fpass", fpass, null, "secret"), h("div", { class: "actions" }, open), out2)];
}
function secretInput(prefix) {
  const mode = select([["key", "Secret key"], ["passphrase", "Passphrase"]], "key"), value = h("input", { type: "password", autocomplete: "off", value: state.key }), help = hint("");
  const sync = () => { const k = mode.value === "key"; value.value = k ? state.key : ""; help.textContent = k ? (state.key ? `Loaded key ${state.keyId}.` : "Paste a key, or make one under Keys.") : `At least ${state.status.options.min_passphrase} characters. A long random key is stronger than a passphrase.`; };
  mode.onchange = sync; sync();
  return { nodes: [field("Protect with", prefix + "-mode", mode), lab("Secret", prefix + "-secret", "secret"), Object.assign(value, { id: prefix + "-secret" }), help], get: () => mode.value === "key" ? { key: value.value } : { passphrase: value.value } };
}

// Encrypt and decrypt --------------------------------------------------------------------
function reportCard(r) {
  const c = r.header, m = c.mapping, ok = r.mapping_check.ok;
  return card("Public metadata", h("p", {}, tag("public"), " Everything here travels openly with the message. It contains no secret."),
    pairs([["Star map", ok ? h("span", { class: "pass" }, "✓ Rebuilt here and identical") : h("span", { class: "fail" }, "✗ " + r.mapping_check.reason)], ["Catalogue", `${m.catalogue.release}, ${m.selection.count} stars at J${m.epoch}`], ["Map fingerprint", h("code", {}, c.mapping_fingerprint)],
      ["Cipher", `${c.suite}, key derived with ${c.kdf}` + (c.passphrase ? ", passphrase through Argon2id" : "")], ["Message representation", c.representation === "none" ? "Plain bytes" : "Star index (keyless, gives no protection)"], ["Created", c.created_utc], ["File", `${size(r.total_bytes)}, SHA-256 ${r.sha256}`]]),
    h("details", {}, h("summary", {}, "Raw metadata"), h("pre", {}, JSON.stringify(c, null, 2))));
}
async function encryptPage() {
  state.catalogues = await api("catalogues");
  const m = state.mapping ||= defaults(), text = h("textarea", { placeholder: "Type a message" }), file = h("input", { type: "file" }), s = secretInput("e"), o = state.status.options;
  const suite = select(o.suites.map((x) => [x, x]), o.suites[0]), rep = select([["none", "Plain bytes"], ["star-index-1", "Star index (experiment, needs 256 stars)"]], "none"), go = button("Encrypt", true), err = h("div"), out = h("div");
  go.onclick = act(go, err, async () => {
    out.replaceChildren(); const f = file.files[0];
    if (!f && !text.value) throw new Error("Type a message or choose a file first.");
    const content = f ? await readFile(f) : toBase64(new TextEncoder().encode(text.value));
    const r = await api("encrypt", { content, filename: f ? f.name : "message.txt", media_type: f ? "application/octet-stream" : "text/plain", ...s.get(), mapping: m, suite: suite.value, representation: rep.value });
    const bytes = fromBase64(r.file), stamp = r.report.header.message_id.slice(0, 8), save = button("Download encrypted file", true), meta = button("Download metadata report"), next = button("Try decrypting it");
    save.onclick = () => download(bytes, `message-${stamp}.cosmo`); meta.onclick = () => download(new TextEncoder().encode(JSON.stringify(r.report, null, 2)), `message-${stamp}-metadata.json`, "application/json");
    next.onclick = () => { state.incoming = { name: `message-${stamp}.cosmo`, data: r.file }; location.hash = "decrypt"; };
    out.replaceChildren(note("ok", "Encrypted", "Send the file by any route. Send the secret separately."), h("div", { class: "actions" }, save, meta, next), h("p", {}), reportCard(r.report));
  });
  const cat = state.catalogues.find((c) => c.id === m.catalogue);
  return [head("Encrypt", "The message is encrypted with a standard cipher and tied to the celestial map below."), h("div", { class: "two" },
    card(null, field("Message", "e-text", text), field("Or a file", "e-file", file, "Up to about 64 MiB here. Its name is encrypted too."), s.nodes,
      h("details", {}, h("summary", {}, "Cipher and representation"), field("Cipher", "e-suite", suite), field("Representation before encryption", "e-rep", rep, "The star index only relabels bytes using the public map. It adds no protection.")), h("div", { class: "actions" }, go), err),
    h("div", {}, card("Celestial map in use", pairs([["Catalogue", cat ? cat.name : m.catalogue], ["Epoch", "J" + m.epoch], ["Stars", String(m.count)]]), h("p", {}, h("a", { href: "#map" }, "Change the map"))), out))];
}
async function decryptPage() {
  const file = h("input", { type: "file", accept: ".cosmo" }), s = secretInput("d"), replay = select([["reject", "Refuse a message already opened here"], ["warn", "Open it, but warn"], ["off", "Do not check"]], "reject");
  const go = button("Decrypt", true), err = h("div"), info = h("div"), out = h("div"), loaded = h("p", { class: "hint" });
  async function take(name, data) { state.incoming = { name, data }; loaded.textContent = "Loaded: " + name; out.replaceChildren(); err.replaceChildren(); info.replaceChildren(); try { info.replaceChildren(reportCard(await api("inspect", { file: data }))); } catch (e) { err.replaceChildren(note("bad", "This file cannot be used", e.message)); } }
  file.onchange = async () => { if (file.files[0]) await take(file.files[0].name, await readFile(file.files[0])); };
  go.onclick = act(go, err, async () => {
    out.replaceChildren(); if (!state.incoming) throw new Error("Choose an encrypted file first.");
    const r = await api("decrypt", { file: state.incoming.data, ...s.get(), replay: replay.value }), bytes = fromBase64(r.content), save = button("Save content");
    save.onclick = () => download(bytes, r.filename);
    let body; try { body = h("pre", {}, new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, 100000))); } catch { body = h("p", {}, "This is a binary file. Save it to open it."); }
    out.replaceChildren(r.seen_before ? note("warn", "Opened before", `This message was already opened here at ${r.seen_before}.`) : "", card("Decrypted message", h("p", {}, h("span", { class: "pass" }, "✓ Authentic"), `: the content and metadata are unchanged since encryption. ${r.filename}, ${size(bytes.length)}.`), body, h("div", { class: "actions" }, save)));
  });
  if (state.incoming) take(state.incoming.name, state.incoming.data);
  return [head("Decrypt", "COSMOMINE rebuilds the star map from its own catalogue, then checks and opens the message."), h("div", { class: "two" },
    card(null, field("Encrypted file", "d-file", file), loaded, s.nodes, field("Repeated messages", "d-replay", replay), h("div", { class: "actions" }, go), err), h("div", {}, out, info))];
}

// Experiments, entropy, diagnostics ------------------------------------------------------
async function latest(name) { const x = await api("experiments"); const run = x.runs.find((r) => r.experiment === name && !r.shipped_reference) || x.runs.find((r) => r.experiment === name); return run ? { meta: run, record: await api("experiments/" + run.id) } : null; }
async function runAndWait(name, out) {
  await api("experiments", { name }); const started = Date.now();
  for (;;) {
    out.replaceChildren(note("", "Running", `${Math.round((Date.now() - started) / 1000)} seconds so far.`));
    await new Promise((r) => setTimeout(r, 1000)); const { job } = await api("experiments");
    if (!job.running) { if (job.failed) throw new Error("The experiment stopped with an error. Run it from the command line to see the reason."); return; }
  }
}
function runButton(name, label) { const b = button(label, true), out = h("div"); b.onclick = act(b, out, async () => { await runAndWait(name, out); await render(); }); return h("div", {}, h("div", { class: "actions" }, b), out); }
const origin = (l) => hint(`${l.meta.shipped_reference ? "Reference run shipped with COSMOMINE" : "Your latest run"}: ${l.record.started_utc}, ${l.record.environment.platform}.`);
function bars(rows, max, ref) { // rows: [label, value, tooltip]
  const W = 760, L = 300, R = 60, H = 34, x = (v) => L + (W - L - R) * v / max, g = [];
  for (const t of [0, .25, .5, .75, 1]) g.push(h("line", { class: t ? "grid" : "axis", x1: x(t * max), x2: x(t * max), y1: 6, y2: rows.length * H + 6 }), h("text", { x: x(t * max), y: rows.length * H + 24, "text-anchor": "middle" }, num(t * max)));
  return h("svg", { viewBox: `0 0 ${W} ${rows.length * H + 32}`, role: "img", "aria-label": "Bar chart. The table below has the same numbers." }, g, rows.map(([label, v, t], i) => {
    const y = i * H + 14, w = Math.max(x(v) - L, 1), r = Math.min(4, w);
    return hover(h("g", {}, h("text", { x: L - 10, y: y + 13, "text-anchor": "end" }, label), h("path", { class: "bar", d: `M${L},${y}h${w - r}q${r},0 ${r},${r}v${18 - 2 * r}q0,${r} ${-r},${r}h${r - w}z` }), h("text", { x: x(v) + 6, y: y + 13 }, num(v)), h("rect", { class: "bar-hit", x: 0, y: y - 8, width: W, height: H })), t);
  }));
}
async function entropyPage() {
  const l = await latest("entropy"), top = head("Entropy", "Do the stars add unpredictability? Each source is measured on its own. Looking random and being secret are different things.");
  if (!l) return [top, card(null, h("p", {}, "No result yet."), runButton("entropy", "Run entropy assessment"))];
  const r = l.record.results, short = { os_csprng: "Operating system", catalogue_values: "Gaia values", catalogue_errors: "Gaia errors", map_cells: "Map cells", map_hash_stream: "Hash of public map", tess_low_bits: "TESS measurements", tess_conditioned: "TESS after hashing", combined: "System + TESS" };
  return [top, note("", "Result", r.finding),
    card("How random each source looks", h("p", { class: "hint" }, "Lowest of five NIST SP 800-90B style estimates, in bits per bit. 1 is ideal. This measures statistics only."), h("div", { class: "scroll chart" }, bars(r.sources.map((s) => [short[s.key], s.sp800_90b_per_bit.minimum, `${s.title}: ${num(s.sp800_90b_per_bit.minimum)} per bit`]), 1))),
    card("What each source is worth against an attacker", table(["Source", "Kind", "Rebuilt from public files", "Tests consistent", "#Estimate per bit", "Credited entropy"], r.sources.map((s) => [s.title, s.kind, s.recomputed_from_public_files ? "Yes, exactly" : "No", `${s.sp800_22.consistent} of ${s.sp800_22.applicable}`, num(s.sp800_90b_per_bit.minimum), s.credited_min_entropy]))),
    card("Would a second survey agree on the map?", h("p", {}, "A simulation from Gaia's published uncertainties. Measurement noise large enough to act as entropy also stops two observers from getting the same map."),
      table(["At", "#Cell size (mas)", "#Stars in the same cell", "Chance that the whole map agrees"], r.remeasurement.rows.map((m) => [m.at, num(m.cell_mas), num(100 * m.stars_in_same_cell) + "%", m.log10_chance_whole_map_agrees === null ? "Too small to measure" : m.log10_chance_whole_map_agrees > -2 ? num(100 * 10 ** m.log10_chance_whole_map_agrees) + "%" : `About 1 in 10^${Math.round(-m.log10_chance_whole_map_agrees)}`]))),
    card("Real measurement noise (TESS)", table(["Light curve", "#Samples", "#Noise / stated error", "#Min-entropy per sample"], r.tess_noise.map((t) => [t.id, t.samples.toLocaleString("en"), num(t.noise_over_error), num(t.marginal_min_entropy_per_sample)])), hint(r.tess_noise[0].meaning)),
    card("Limits", h("ul", {}, r.limits.map((x) => h("li", {}, x)))), card(null, origin(l), runButton("entropy", "Run again"))];
}
async function diagnosticsPage() {
  const l = await latest("security"), top = head("Security checks", "Attempts to misuse the system. Every one of them must be refused.");
  if (!l) return [top, card(null, h("p", {}, "The checks have not been run yet."), runButton("security", "Run checks"))];
  const r = l.record.results;
  return [top, note(r.all_passed ? "ok" : "bad", `${r.passed} of ${r.total} checks passed`, "These test the software. They are not a proof of security."), card(null, origin(l), runButton("security", "Run checks now")),
    card("Checks", table(["Area", "Check", "Result", "Detail"], r.checks.map((c) => [c.group, c.check, mark(c.passed), c.detail])))];
}
async function experimentsPage() {
  const x = await api("experiments"), names = select(Object.entries(x.available), "reproducibility"), go = button("Run", true), out = h("div"), view = h("div");
  go.onclick = act(go, out, async () => { await runAndWait(names.value, out); await render(); });
  const show = async (id) => {
    const [record, rep] = await Promise.all([api("experiments/" + id), api(`experiments/${id}/report`)]), j = button("Download data (JSON)"), md = button("Download report (Markdown)");
    j.onclick = () => download(new TextEncoder().encode(JSON.stringify(record, null, 2)), id + ".json", "application/json"); md.onclick = () => download(new TextEncoder().encode(rep.markdown), id + ".md", "text/markdown");
    view.replaceChildren(card(record.title, h("div", { class: "actions" }, j, md), h("h3", {}, "Report"), markdown(rep.markdown))); view.scrollIntoView({ behavior: "smooth" });
  };
  return [head("Experiments", "Every number shown in COSMOMINE comes from one of these runs. Nothing is typed in by hand."),
    card("Run an experiment", field("Experiment", "x-name", names), h("div", { class: "actions" }, go), out),
    card("History", table(["Experiment", "Started (UTC)", "#Seconds", "Origin", ""], x.runs.map((r) => { const b = button("Open"); b.onclick = () => show(r.id).catch((e) => view.replaceChildren(note("bad", "That did not work", e.message))); return [r.title, r.started_utc.replace("T", " ").replace("Z", ""), num(r.seconds), r.shipped_reference ? "Shipped reference" : "This computer", b]; }))), view];
}
function markdown(text) { // the small subset that reports use, built as elements, never as HTML text
  const out = []; let rows = null;
  const flush = () => { if (rows) out.push(table(rows[0], rows.slice(2))); rows = null; };
  for (const line of text.split("\n")) {
    if (line.startsWith("|")) { (rows ||= []).push(line.slice(1, -1).split(/(?<!\\)\|/).map((c) => c.trim().replace(/`/g, "").replace(/\\\|/g, "|"))); continue; }
    flush();
    if (line.startsWith("## ")) continue;
    if (line.startsWith("- ")) out.push(h("li", {}, line.slice(2))); else if (line) out.push(h("p", {}, line));
  }
  flush(); return out;
}

// Navigation -----------------------------------------------------------------------------
const pages = { overview, catalogues: cataloguesPage, map: mapPage, keys: keysPage, encrypt: encryptPage, decrypt: decryptPage, entropy: entropyPage, diagnostics: diagnosticsPage, experiments: experimentsPage };
let turn = 0;
async function render() {
  const name = location.hash.slice(1) in pages ? location.hash.slice(1) : "overview", mine = ++turn;
  tip.hidden = true;
  for (const a of document.querySelectorAll("nav a")) a.hash === "#" + name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  let nodes;
  try { state.status ||= await api("status"); nodes = await pages[name](); } catch (e) { nodes = [note("bad", "This page could not load", e.message)]; }
  if (mine === turn) main.replaceChildren(...[nodes].flat(3).filter(Boolean));
}
addEventListener("hashchange", async () => { await render(); scrollTo(0, 0); main.focus({ preventScroll: true }); });
render();
