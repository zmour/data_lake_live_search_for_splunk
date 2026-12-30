/* Data Lake Live Search for Splunk 1.1.0 — Explore, Alerts, Sources and Guide pages, plus the AI assistant.
   Plain DOM, no external library. Every read goes through the app's search commands
   (livesources, livels, livesearch, livequery, liveai); nothing is indexed unless the user asks. */
(function () {
  "use strict";
  var APP = "data_lake_live_search_for_splunk";
  var LOCALE = location.pathname.split("/")[1] || "en-US";
  var STATIC = "/" + LOCALE + "/static/app/" + APP + "/";
  var PROV = {
    aws: { n: "AWS S3", c: "#FF9900", fg: "#141821", lg: "S3", kind: "object", root: "bucket" },
    s3compat: { n: "S3-compatible", c: "#8B95A5", fg: "#141821", lg: "S3c", kind: "object", root: "bucket" },
    azure: { n: "Azure Blob / ADLS Gen2", c: "#0078D4", fg: "#fff", lg: "Az", kind: "object", root: "container" },
    gcs: { n: "Google Cloud Storage", c: "#34A853", fg: "#fff", lg: "GCS", kind: "object", root: "bucket" },
    athena: { n: "AWS Athena", c: "#8C4FFF", fg: "#fff", lg: "Ath", kind: "sql", root: "database" },
    bigquery: { n: "Google BigQuery", c: "#4285F4", fg: "#fff", lg: "BQ", kind: "sql", root: "dataset" },
    snowflake: { n: "Snowflake", c: "#29B5E8", fg: "#fff", lg: "\u2744", kind: "sql", root: "schema" }
  };
  var ORDER = ["aws", "azure", "gcs", "s3compat", "athena", "bigquery", "snowflake"];
  var BAD = /AccessDenied|UnauthorizedOperation|REJECT|BLOCK|Failure|"severity":"ERROR"|"IS_SUCCESS":"NO"|"action":"deny"|50126|DeleteTrail|StopLogging/;
  var BAD_SPL = 'where match(_raw,"AccessDenied|UnauthorizedOperation|REJECT|BLOCK|Failure|\\"severity\\":\\"ERROR\\"|IS_SUCCESS\\":\\"NO|deny|50126|DeleteTrail|StopLogging")';
  var I = {
    explore: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5"/>', alert: '<path d="M18 16v-5a6 6 0 0 0-12 0v5l-2 2h16z"/><path d="M10 21h4"/>',
    plug: '<path d="M9 2v6M15 2v6M6 8h12v4a6 6 0 0 1-12 0z"/><path d="M12 18v4"/>', guide: '<path d="M4 4h12a4 4 0 0 1 4 4v12H8a4 4 0 0 1-4-4z"/><path d="M8 8h8M8 12h8"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-2.7 1.1V21a2 2 0 0 1-4 0v-.1a1.6 1.6 0 0 0-2.7-1.1l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.6 1.6 0 0 0 3 15H3a2 2 0 0 1 0-4h.1a1.6 1.6 0 0 0 1.1-2.7l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.6 1.6 0 0 0 9 4.6V3a2 2 0 0 1 4 0v.1a1.6 1.6 0 0 0 2.7 1.1l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0 1.1 2.7H21a2 2 0 0 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1.3z"/>',
    key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3"/>', box: '<path d="M3 7l9-4 9 4-9 4z"/><path d="M3 7v10l9 4 9-4V7"/>',
    folder: '<path d="M3 7h6l2 2h10v10H3z"/>', file: '<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4"/>', db: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/>',
    table: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 4v16"/>', upload: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
    spark: '<path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9z"/>', plus: '<path d="M12 5v14M5 12h14"/>', clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    bell: '<path d="M18 16v-5a6 6 0 0 0-12 0v5l-2 2h16z"/>', db2: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/>', gauge: '<path d="M4 18a8 8 0 1 1 16 0"/><path d="M12 18l4-6"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>', hook: '<path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
    log: '<path d="M4 6h16M4 12h16M4 18h10"/>', shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>', zap: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>', chat: '<path d="M4 5h16v11H8l-4 4z"/>'
  };
  function ic(n, s) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"' + (s ? ' style="width:' + s + 'px;height:' + s + 'px"' : "") + ">" + (I[n] || "") + "</svg>"; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function q(v) { return '"' + String(v == null ? "" : v).replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"'; }
  function logo(p, s) { var x = PROV[p] || { c: "#666", fg: "#fff", lg: "?" }; return '<span class="logo" style="background:' + x.c + ";color:" + x.fg + (s ? ";width:" + s + "px;height:" + s + "px" : "") + '">' + x.lg + "</span>"; }
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function csrf() {
    var m = document.cookie.split(";").map(function (s) { return s.trim(); }).filter(function (s) { return s.indexOf("splunkweb_csrf_token_") === 0; })[0];
    return m ? decodeURIComponent(m.split("=").slice(1).join("=")) : "";
  }
  function api(method, path, form) {
    var o = { method: method, credentials: "include", headers: { "X-Splunk-Form-Key": csrf(), "X-Requested-With": "XMLHttpRequest" } };
    if (form) { o.body = new URLSearchParams(form); o.headers["Content-Type"] = "application/x-www-form-urlencoded"; }
    return fetch("/" + LOCALE + "/splunkd/__raw" + path + (path.indexOf("?") < 0 ? "?" : "&") + "output_mode=json", o)
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(((j.messages || [])[0] || {}).text || r.statusText); return j; }); });
  }
  /* One search, results and messages in one round trip. */
  function run(spl, et, lt) {
    var body = { search: spl, exec_mode: "oneshot", count: "0" };
    if (et) body.earliest_time = String(et);
    if (lt) body.latest_time = String(lt);
    return api("POST", "/servicesNS/-/" + APP + "/search/jobs", body).then(function (j) {
      var msgs = (j.messages || []).filter(function (m) { return /ERROR|FATAL|WARN/i.test(m.type); });
      var err = msgs.filter(function (m) { return /ERROR|FATAL/i.test(m.type); }).map(function (m) { return m.text.replace(/^Error in '[^']+' command: /, ""); })[0] || null;
      return { rows: j.results || [], err: err, warn: msgs.filter(function (m) { return /WARN/i.test(m.type); }).map(function (m) { return m.text; }) };
    }, function (e) { return { rows: [], err: String(e.message || e), warn: [] }; });
  }
  var cache = {};
  function cached(key, fn) { if (!cache[key]) cache[key] = fn().then(function (r) { if (r.err) delete cache[key]; return r; }); return cache[key]; }
  var USER = "nobody";
  api("GET", "/services/authentication/current-context").then(function (j) { USER = ((j.entry || [])[0] || {}).content.username || USER; }).catch(function () {});
  var SETTINGS = { delay: 5 };
  function loadSettings() {
    return api("GET", "/servicesNS/nobody/" + APP + "/configs/conf-" + APP + "_settings/general").then(function (j) {
      var c = ((j.entry || [])[0] || {}).content || {}; SETTINGS.delay = parseInt(c.delay, 10); if (isNaN(SETTINGS.delay)) SETTINGS.delay = 5; return SETTINGS;
    }).catch(function () { return SETTINGS; });
  }
  function flat(o, pre, out) { for (var k in o) { var v = o[k]; if (v && typeof v === "object") flat(v, pre + k + ".", out); else if (v != null) out[pre + k] = String(v); } return out; }
  function fieldsOf(raw) {
    try { return flat(JSON.parse(raw), "", {}); } catch (e) {
      var o = {}, ip = raw.match(/\b\d+\.\d+\.\d+\.\d+\b/g), a = raw.match(/\b(ACCEPT|REJECT)\b/), st = raw.match(/ (\d{3}) \d{3} /);
      if (ip) { o.src_ip = ip[0]; if (ip[1]) o.dest_ip = ip[1]; } if (a) o.action = a[1]; if (st) o.status = st[1]; return o;
    }
  }
  function tops(vals) { var m = {}; vals.forEach(function (v) { if (v != null && v !== "") m[v] = (m[v] || 0) + 1; }); return Object.keys(m).map(function (k) { return [k, m[k]]; }).sort(function (a, b) { return b[1] - a[1]; }); }
  function iso(t) { return new Date(t * 1000).toISOString().slice(0, 19).replace("T", " "); }
  function epoch(v) { var n = parseFloat(v); return isNaN(n) ? Date.parse(v) / 1000 : n; }

  /* ------------------------------------------------------------ shell */
  var TABS = [["explore", "Explore", "explore"], ["alerts", "Alerts", "alert"], ["sources", "Sources", "plug"], ["guide", "Guide", "guide"]];
  function shell(root, view) {
    root.innerHTML = '<div id="lv-app"><header class="appbar"><span class="brand"><img alt="" src="' + STATIC + 'appIcon_2x.png"><span>Data Lake Live Search<small>S3 · Azure · GCP · Athena · BigQuery · Snowflake · 1.1.0</small></span></span>' +
      '<nav class="tabs">' + TABS.map(function (t) { return '<a href="' + t[0] + '" class="' + (t[0] === view ? "on" : "") + '">' + ic(t[2]) + t[1] + "</a>"; }).join("") +
      '<a href="configuration">' + ic("gear") + "Settings</a></nav>" +
      '<span class="stats" id="lvStats"><span class="chip"><i></i>reading sources…</span></span></header><main class="view" id="lvView"></main></div>';
    loadSettings().then(function () { stats(); });
    return $("#lvView");
  }
  var SOURCES = null;
  function sources() { return cached("sources", function () { return run("| livesources shown=true"); }).then(function (r) { SOURCES = r.rows; return r; }); }
  function stats() {
    sources().then(function (r) {
      var n = new Set(r.rows.map(function (x) { return x.provider; })).size;
      $("#lvStats").innerHTML = '<span class="chip"><i></i>' + n + " source types · " + r.rows.length + ' connections</span><span class="chip"><i></i>0 GB indexed by reading</span><span class="chip y"><i></i>Delivery delay ' + SETTINGS.delay + " min</span>";
    });
  }

  /* ------------------------------------------------------------ Explore */
  var S = { p: null, a: null, r: null, prefix: null, file: null, fileKind: null }, OPEN = {}, KIDS = {}, EV = [], LAST_SPL = "", mode = "kw", errOnly = false;
  var PERIODS = [["Last 15 minutes", "-15m", "now"], ["Last hour", "-60m@m", "now"], ["Last 4 hours", "-4h@m", "now"], ["Last 24 hours", "-24h@h", "now"], ["Last 7 days", "-7d@h", "now"], ["Last 30 days", "-30d@d", "now"], ["Custom (UTC)", "", ""]];
  function range() {
    var i = $("#lvPer").selectedIndex, p = PERIODS[i];
    if (p[1]) return [p[1], p[2]];
    var f = $("#lvFrom").value, t = $("#lvTo").value;
    return [f ? String(Date.parse(f + ":00Z") / 1000) : "", t ? String(Date.parse(t + ":00Z") / 1000) : "now"];
  }
  function explore(v) {
    v.innerHTML = '<section class="card sbox"><div class="srow"><div class="qwrap">' + ic("explore") + '<input id="lvQ" placeholder="Keywords or field=value, e.g. AccessDenied  userIdentity.type=Root  &quot;DeleteTrail&quot;" autocomplete="off"></div>' +
      '<div class="seg" id="lvMode"><button class="on" data-m="kw">Keywords</button><button data-m="spl">SPL</button></div>' +
      '<select id="lvPer" aria-label="Period">' + PERIODS.map(function (p, i) { return "<option" + (i === 3 ? " selected" : "") + ">" + p[0] + "</option>"; }).join("") + "</select>" +
      '<span id="lvCustom" class="custom" hidden><input type="datetime-local" id="lvFrom" aria-label="From (UTC)"><input type="datetime-local" id="lvTo" aria-label="To (UTC)"></span>' +
      '<button class="btn pri big" id="lvRun">Search</button></div><div class="scope" id="lvScope"></div><div class="splline" id="lvSpl"></div></section>' +
      '<div class="xgrid"><section class="card tree"><h3>' + ic("folder") + 'Origins</h3><div class="tf"><input id="lvTq" placeholder="Filter what is loaded in the tree"></div><div class="tlist" id="lvTree"><div class="empty">Reading the connections of the installed add-ons…</div></div></section>' +
      '<section class="card res"><div class="rhead"><span class="meta" id="lvMeta">Pick an origin and search.</span><button class="btn sm" id="lvToAlert">' + ic("bell", 14) + 'Create alert</button><button class="btn sm" id="lvToIdx">' + ic("upload", 14) + 'Send to an index</button><button class="btn sm" id="lvToAi">' + ic("spark", 14) + 'Ask AI</button></div><div class="histo" id="lvHisto"></div><div class="axis" id="lvAxis"></div><div class="evs" id="lvEvs"></div></section>' +
      '<section class="card insp"><div class="seg" id="lvItab"><button class="on" data-i="f">Fields</button><button data-i="o">Origins</button></div><div class="ilist" id="lvIlist"></div></section></div>';
    $("#lvPer").onchange = function () { $("#lvCustom").hidden = $("#lvPer").selectedIndex !== PERIODS.length - 1; KIDS = {}; renderTree(); };
    $("#lvRun").onclick = search; $("#lvQ").onkeydown = function (e) { if (e.key === "Enter") search(); };
    $("#lvMode").onclick = function (e) { var b = e.target.closest("[data-m]"); if (!b) return; mode = b.dataset.m; $$("#lvMode button").forEach(function (x) { x.classList.toggle("on", x === b); }); $("#lvQ").value = mode === "spl" ? spl() : ""; $("#lvQ").classList.toggle("mono", mode === "spl"); scope(); };
    $("#lvScope").onclick = function (e) {
      var x = e.target.closest("[data-clr]"); if (x) { var o = ["p", "a", "r", "prefix", "file"]; o.slice(o.indexOf(x.dataset.clr)).forEach(function (k) { S[k] = null; }); renderTree(); scope(); }
      if (e.target.closest("[data-err]")) { errOnly = !errOnly; scope(); }
    };
    $("#lvTree").onclick = treeClick; $("#lvTq").oninput = renderTree;
    $("#lvEvs").onclick = function (e) { var k = e.target.closest("[data-kv]"); if (k) { addTerm(k.dataset.kv); return; } var ev = e.target.closest(".ev"); if (ev) ev.classList.toggle("open"); };
    $("#lvItab").onclick = function (e) { var b = e.target.closest("[data-i]"); if (!b) return; $$("#lvItab button").forEach(function (x) { x.classList.toggle("on", x === b); }); insp(b.dataset.i); };
    $("#lvIlist").onclick = function (e) { var t = e.target.closest("[data-kv]"); if (t) addTerm(t.dataset.kv); };
    $("#lvToIdx").onclick = indexModal;
    $("#lvToAlert").onclick = function () { try { sessionStorage.setItem(APP + ":alert", JSON.stringify({ spl: baseSpl(), filter: filterSpl(), scope: S })); } catch (e) { /* private mode */ } location.href = "alerts#new"; };
    $("#lvToAi").onclick = function () { openDock(); };
    var h = location.hash.slice(1).split("&").reduce(function (o, kv) { var p = kv.split("="); if (p[0]) o[p[0]] = decodeURIComponent(p[1] || ""); return o; }, {});
    if (h.p) { S.p = h.p; S.a = h.a || null; S.r = h.r || null; }
    sources().then(function (r) {
      if (r.err) { $("#lvTree").innerHTML = '<div class="err">' + esc(r.err) + "</div>"; return; }
      if (!r.rows.length) $("#lvTree").innerHTML = '<div class="empty">No storage found. Configure the Splunk Add-on for AWS, Microsoft Cloud Services, Google Cloud Platform or DB Connect, or add an account in <a href="configuration">Settings</a>.</div>';
      ORDER.forEach(function (p) { if (r.rows.some(function (x) { return x.provider === p; })) OPEN["p|" + p] = OPEN["p|" + p] || p === (S.p || r.rows[0].provider); });
      renderTree(); scope(); if (S.p || r.rows.length) search();
    });
  }
  function kidsKey(parts) { return parts.join("|"); }
  function loadKids(key, spl) {
    if (KIDS[key]) return;
    KIDS[key] = { loading: true, rows: [] };
    var rg = range();
    run(spl, rg[0], rg[1]).then(function (r) { KIDS[key] = { rows: r.rows, err: r.err }; renderTree(); });
  }
  function node(lvl, key, label, icon, extra, sel, open, kids) {
    return '<button class="node' + (sel ? " sel" : "") + '" style="padding-left:' + (8 + lvl * 14) + 'px" data-k="' + esc(key) + '"><span class="car">' + (kids ? (open ? "▾" : "▸") : "") + "</span>" + icon + '<span class="nm" title="' + esc(label) + '">' + esc(label) + "</span>" + (extra || "") + "</button>";
  }
  function renderTree() {
    if (!SOURCES) return;
    var tq = ($("#lvTq").value || "").toLowerCase(), rows = [];
    var hit = function (s) { return !tq || String(s).toLowerCase().indexOf(tq) >= 0; };
    rows.push(node(0, "all", "All sources", ic("box"), '<span class="n">' + SOURCES.length + "</span>", !S.p, true, false));
    ORDER.forEach(function (p) {
      var conns = SOURCES.filter(function (x) { return x.provider === p; }); if (!conns.length) return;
      var pk = "p|" + p; rows.push(node(0, pk, PROV[p].n, logo(p, 18), '<span class="n">' + conns.length + "</span>", S.p === p && !S.a, OPEN[pk], true));
      if (!OPEN[pk]) return;
      conns.forEach(function (c) {
        var ak = kidsKey(["a", p, c.account]); if (!hit(c.account) && !OPEN[ak]) return;
        rows.push(node(1, ak, c.account, ic("key"), '<span class="n" title="' + esc(c.detected_from) + '">' + esc(short(c.detected_from)) + "</span>", S.p === p && S.a === c.account && !S.r, OPEN[ak], true));
        if (!OPEN[ak]) return;
        var kr = KIDS[ak]; if (!kr) return;
        if (kr.loading) { rows.push('<div class="ld" style="padding-left:50px">loading ' + PROV[p].root + "s…</div>"); return; }
        if (kr.err) { rows.push('<div class="err sm" style="padding-left:50px">' + esc(kr.err) + "</div>"); return; }
        kr.rows.forEach(function (rr) {
          var rk = kidsKey(["r", p, c.account, rr.key]); if (!hit(rr.key) && !OPEN[rk]) return;
          rows.push(node(2, rk, rr.key, ic(PROV[p].kind === "sql" ? "db" : "box"), '<span class="n">' + PROV[p].root + "</span>", S.p === p && S.a === c.account && S.r === rr.key && !S.prefix && !S.file, OPEN[rk], true));
          if (OPEN[rk]) level(rows, 3, p, c.account, rr.key, "", hit);
        });
      });
    });
    $("#lvTree").innerHTML = rows.join("");
  }
  function short(s) { return String(s || "").replace("Splunk Add-on for ", "").replace("Microsoft Cloud Services", "MSCS").replace("Google Cloud Platform", "GCP").replace("Data Lake Live Search Settings", "this app"); }
  function level(rows, lvl, p, a, r, prefix, hit) {
    var k = kidsKey(["l", p, a, r, prefix]), kr = KIDS[k];
    if (!kr) return;
    if (kr.loading) { rows.push('<div class="ld" style="padding-left:' + (8 + lvl * 14) + 'px">loading…</div>'); return; }
    if (kr.err) { rows.push('<div class="err sm" style="padding-left:' + (8 + lvl * 14) + 'px">' + esc(kr.err) + "</div>"); return; }
    if (!kr.rows.length) rows.push('<div class="ld" style="padding-left:' + (8 + lvl * 14) + 'px">nothing in this period</div>');
    kr.rows.slice(0, 400).forEach(function (x) {
      if (x.type === "folder") {
        var fk = kidsKey(["f", p, a, r, x.key]); if (!hit(x.key) && !OPEN[fk]) return;
        rows.push(node(lvl, fk, x.name, ic("folder"), "", S.r === r && S.prefix === x.key && !S.file, OPEN[fk], true));
        if (OPEN[fk]) level(rows, lvl + 1, p, a, r, x.key, hit);
      } else {
        if (!hit(x.key)) return;
        var xk = kidsKey(["x", p, a, r, x.key, x.type]);
        rows.push(node(lvl, xk, x.name, ic(x.type === "table" ? "table" : "file"), (x.indexed === "yes" ? '<span class="ixd">indexed</span>' : "") + '<span class="n">' + esc(x.type === "table" ? (x.rows ? x.rows + " rows" : x.kind || "") : (x.size_kb + " KB")) + "</span>", S.file === x.key && S.r === r, false, false));
      }
    });
    if (kr.rows.length > 400) rows.push('<div class="ld" style="padding-left:' + (8 + lvl * 14) + 'px">' + (kr.rows.length - 400) + " more — type in the filter or pick a folder</div>");
  }
  function treeClick(e) {
    var b = e.target.closest(".node"); if (!b) return;
    var k = b.dataset.k, parts = k.split("|"), t = parts[0], was = b.classList.contains("sel");
    if (k === "all") { S = { p: null, a: null, r: null, prefix: null, file: null }; renderTree(); scope(); search(); return; }
    if (t === "p") { S = { p: parts[1], a: null, r: null, prefix: null, file: null }; OPEN[k] = !(OPEN[k] && was); }
    if (t === "a") { S = { p: parts[1], a: parts[2], r: null, prefix: null, file: null }; OPEN[k] = !(OPEN[k] && was); if (OPEN[k]) loadKids(k, "| livels provider=" + q(parts[1]) + " account=" + q(parts[2])); }
    if (t === "r") {
      S = { p: parts[1], a: parts[2], r: parts.slice(3).join("|"), prefix: null, file: null }; OPEN[k] = !(OPEN[k] && was);
      if (OPEN[k]) loadKids(kidsKey(["l", S.p, S.a, S.r, ""]), "| livels provider=" + q(S.p) + " account=" + q(S.a) + " root=" + q(S.r));
    }
    if (t === "f") {
      S = { p: parts[1], a: parts[2], r: parts[3], prefix: parts.slice(4).join("|"), file: null }; OPEN[k] = !(OPEN[k] && was);
      if (OPEN[k]) loadKids(kidsKey(["l", S.p, S.a, S.r, S.prefix]), "| livels provider=" + q(S.p) + " account=" + q(S.a) + " root=" + q(S.r) + " prefix=" + q(S.prefix));
    }
    if (t === "x") { S = { p: parts[1], a: parts[2], r: parts[3], prefix: null, file: parts.slice(4, -1).join("|"), fileKind: parts[parts.length - 1] }; }
    renderTree(); scope();
    if (t === "x" || t === "f" || (t === "r" && PROV[S.p].kind === "object")) search();
  }
  function baseSpl() {
    var p = S.p ? PROV[S.p] : null;
    if (p && p.kind === "sql") return S.file ? "| livequery provider=" + S.p + " account=" + q(S.a) + " table=" + q(S.file) + " limit=1000" : null;
    var s = "| livesearch";
    if (S.p) s += " provider=" + S.p;
    if (S.a) s += " account=" + q(S.a);
    if (S.r) s += " root=" + q(S.r);
    if (S.prefix) s += " prefix=" + q(S.prefix);
    if (S.file) s += " prefix=" + q(S.file.indexOf("/") >= 0 ? S.file.slice(0, S.file.lastIndexOf("/") + 1) : "") + " file=" + q(S.file.split("/").pop());
    return s;
  }
  function terms() { return (($("#lvQ") || {}).value || "").match(/"[^"]+"|\S+/g) || []; }
  function filterSpl() {
    var parts = [];
    if (errOnly) parts.push(BAD_SPL);
    var kw = mode === "kw" ? ($("#lvQ").value || "").trim() : "";
    if (kw) parts.push("search " + kw);
    return parts.join(" | ");
  }
  function spl() { var b = baseSpl(); if (!b) return ""; var f = filterSpl(); return b + (f ? " | " + f : ""); }
  function scope() {
    var p = S.p ? PROV[S.p] : null;
    function c(lbl, v, key) { return '<span class="crumb' + (v ? "" : " any") + '"><em>' + lbl + "</em>" + (v ? esc(v) : "any") + (v ? '<button data-clr="' + key + '" aria-label="Clear ' + lbl + '">×</button>' : "") + "</span>"; }
    $("#lvScope").innerHTML = '<span class="lbl">Origin</span>' + c("source", p && p.n, "p") + '<span class="sep">›</span>' + c("account", S.a, "a") + '<span class="sep">›</span>' + c(p ? p.root : "root", S.r, "r") + '<span class="sep">›</span>' + c("folder", S.prefix, "prefix") + '<span class="sep">›</span>' + c(p && p.kind === "sql" ? "table" : "file", S.file && S.file.split("/").pop(), "file") +
      '<span class="grow"></span><button class="qf' + (errOnly ? " on" : "") + '" data-err>Failures only</button><span class="qf" title="Alerts end their window this many minutes ago">Delay ' + SETTINGS.delay + " min</span>";
    var s = mode === "spl" ? $("#lvQ").value : spl();
    $("#lvSpl").innerHTML = "<b>SPL </b>" + esc(s || (p && p.kind === "sql" ? "Pick a table in the tree." : ""));
  }
  function addTerm(t) {
    if (mode === "spl") { mode = "kw"; $$("#lvMode button").forEach(function (x) { x.classList.toggle("on", x.dataset.m === "kw"); }); $("#lvQ").value = ""; $("#lvQ").classList.remove("mono"); }
    var eq = t.indexOf("="), v = eq > 0 ? t.slice(0, eq) + "=" + q(t.slice(eq + 1)) : q(t);
    $("#lvQ").value = ($("#lvQ").value + " " + v).trim(); search();
  }
  var seq = 0;
  function search() {
    var s = mode === "spl" ? $("#lvQ").value.trim() : spl();
    scope();
    if (!s) { $("#lvMeta").textContent = "Pick a table in the tree to read it."; return; }
    var my = ++seq, t0 = Date.now(), rg = range();
    LAST_SPL = s;
    $("#lvMeta").innerHTML = '<span class="spin"></span> Reading live…'; $("#lvEvs").innerHTML = ""; $("#lvHisto").innerHTML = ""; $("#lvAxis").innerHTML = "";
    run(s, rg[0], rg[1]).then(function (r) {
      if (my !== seq) return;
      EV = r.rows.map(function (x) { return { t: epoch(x._time), raw: x._raw || JSON.stringify(x), p: x.live_provider || S.p || "aws", a: x.live_account || "", r: x.live_root || x.host || "", k: x.live_key || "", st: x.sourcetype || "", src: x.source || "" }; });
      var files = new Set(EV.map(function (e) { return e.src; })).size, srcs = new Set(EV.map(function (e) { return e.p; })).size;
      $("#lvMeta").innerHTML = (r.err ? '<span class="errt">' + esc(r.err) + "</span> · " : "") + "<b>" + EV.length + " events</b> · " + files + " file" + (files === 1 ? "" : "s") + " · " + srcs + " source" + (srcs === 1 ? "" : "s") + " · " + ((Date.now() - t0) / 1000).toFixed(1) + " s · read live, 0 bytes indexed" + (r.warn.length ? ' · <span class="warnt" title="' + esc(r.warn.join("\n")) + '">' + r.warn.length + " note" + (r.warn.length > 1 ? "s" : "") + "</span>" : "");
      histo(); events(); insp(($("#lvItab .on") || {}).dataset ? $("#lvItab .on").dataset.i : "f"); dockCtx();
    });
  }
  function histo() {
    if (!EV.length) return;
    var t1 = Math.max.apply(null, EV.map(function (e) { return e.t; })), t0 = Math.min.apply(null, EV.map(function (e) { return e.t; })), N = 40, w = (t1 - t0) / N || 1, B = [];
    for (var i = 0; i < N; i++) B.push({});
    EV.forEach(function (e) { var i = Math.min(N - 1, Math.floor((e.t - t0) / w)); B[i][e.p] = (B[i][e.p] || 0) + 1; });
    var mx = Math.max.apply(null, B.map(function (b) { var s = 0; for (var k in b) s += b[k]; return s; })) || 1;
    $("#lvHisto").innerHTML = B.map(function (b) { return '<div title="' + Object.keys(b).map(function (k) { return (PROV[k] || {}).n + ": " + b[k]; }).join(", ") + '">' + Object.keys(b).map(function (k) { return '<span style="height:' + (b[k] / mx * 100) + "%;background:" + ((PROV[k] || {}).c || "#888") + '"></span>'; }).join("") + "</div>"; }).join("");
    $("#lvAxis").innerHTML = "<span>" + iso(t0) + " UTC</span><span>" + iso(t0 + (t1 - t0) / 2) + "</span><span>" + iso(t1) + "</span>";
  }
  function hl(s) {
    var o = s.replace(/(AccessDenied|UnauthorizedOperation|REJECT|BLOCK|Failure|INCORRECT_USERNAME_PASSWORD|DeleteTrail|StopLogging|50126)/g, '<span class="hl">$1</span>');
    terms().filter(function (t) { return t.indexOf("=") < 0 && t.length > 2; }).forEach(function (t) { t = t.replace(/^"|"$/g, ""); o = o.replace(new RegExp("(" + t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig"), '<span class="hk">$1</span>'); });
    return o;
  }
  function events() {
    if (!EV.length) { $("#lvEvs").innerHTML = '<div class="empty">No event in this period. Widen the period or the origin.</div>'; return; }
    $("#lvEvs").innerHTML = EV.slice(0, 300).map(function (e, i) {
      return '<div class="ev"><div class="l1">' + logo(e.p, 16) + "<span>" + iso(e.t) + '</span><span class="pth">' + esc((e.a ? e.a + " › " : "") + (e.src || e.r)) + '</span><span class="badge b-off">' + esc(e.st) + '</span></div><div class="raw">' + hl(esc(e.raw)) + '</div><div class="kv">' +
        Object.keys(fieldsOf(e.raw)).slice(0, 16).map(function (k) { var v = fieldsOf(e.raw)[k]; return '<button data-kv="' + esc(k + "=" + v) + '">' + esc(k) + "=<b>" + esc(v.length > 40 ? v.slice(0, 40) + "…" : v) + "</b></button>"; }).join("") + "</div></div>";
    }).join("") + (EV.length > 300 ? '<div class="empty">' + (EV.length - 300) + " more events — open the SPL in Search to see them all.</div>" : "");
  }
  function insp(tab) {
    var n = EV.length || 1, h = "";
    if (tab === "o") {
      var blk = function (title, vals) { return '<div class="fld"><h5>' + title + "</h5>" + tops(vals).slice(0, 6).map(function (x) { return '<div class="tv"><span class="bar"><i style="width:' + (x[1] / n * 100) + '%"></i><s>' + esc(x[0]) + "</s></span><b>" + x[1] + "</b></div>"; }).join("") + "</div>"; };
      h = blk("Source", EV.map(function (e) { return (PROV[e.p] || {}).n; })) + blk("Account", EV.map(function (e) { return e.a; })) + blk("Root", EV.map(function (e) { return e.r; })) + blk("Folder", EV.map(function (e) { return e.k.indexOf("/") > 0 ? e.k.slice(0, e.k.lastIndexOf("/")).split("/").slice(-2).join("/") : ""; })) + blk("File", EV.map(function (e) { return e.k.split("/").pop(); })) + blk("Sourcetype", EV.map(function (e) { return e.st; }));
    } else {
      var F = {}; EV.slice(0, 2000).forEach(function (e) { var o = fieldsOf(e.raw); for (var k in o) (F[k] = F[k] || []).push(o[k]); });
      h = Object.keys(F).filter(function (k) { return !/time|timestamp/i.test(k) && (tops(F[k]).length < EV.length || EV.length < 4); }).sort(function (a, b) { return F[b].length - F[a].length; }).slice(0, 10).map(function (k) {
        return '<div class="fld"><h5>' + esc(k) + "<span>" + tops(F[k]).length + " values</span></h5>" + tops(F[k]).slice(0, 4).map(function (x) { return '<div class="tv" data-kv="' + esc(k + "=" + x[0]) + '"><span class="bar"><i style="width:' + (x[1] / n * 100) + '%"></i><s>' + esc(x[0]) + "</s></span><b>" + x[1] + "</b></div>"; }).join("") + "</div>";
      }).join("") || '<div class="empty">No fields yet.</div>';
    }
    $("#lvIlist").innerHTML = h;
  }
  function indexModal() {
    var base = baseSpl(); if (!base) return;
    var full = spl(), files = Array.from(new Set(EV.map(function (e) { return e.src; })));
    var st = (EV[0] || {}).st || "_json";
    var m = modal("Send to an index", '<p class="mut">' + files.length + ' file(s) behind the events shown. Files already indexed by this app are listed in the <span class="mono">s3_indexed_files</span> lookup.</p><div class="f3"><label class="inp">Index<input id="ixI" value="main"></label><label class="inp">Sourcetype<input id="ixS" value="' + esc(st) + '"></label><label class="inp">Mode<select id="ixM"><option>Dry run</option><option>Index now</option></select></label></div><p class="warnt">Indexed data counts toward your ingest license. Reading does not.</p>');
    m.run = function (out) {
      var idx = $("#ixI").value.trim(), stt = $("#ixS").value.trim(), dry = $("#ixM").selectedIndex === 0, rg = range();
      if (!/^[\w-]+$/.test(idx)) { out.textContent = "Enter an index name."; return; }
      var s = dry ? full + " | stats count as events by source" : full + " | collect index=" + idx + " sourcetype=" + q(stt) + ' source="s3live" | stats count as events by source | eval index=' + q(idx) + ", sourcetype=" + q(stt) + ", indexed_at=now(), user=" + q(USER) + " | outputlookup append=true s3_indexed_files_lookup";
      out.textContent = "Running…";
      run(s, rg[0], rg[1]).then(function (r) {
        var n = r.rows.reduce(function (a, x) { return a + (parseInt(x.events, 10) || 0); }, 0);
        out.textContent = r.err ? r.err : (dry ? "Dry run: " + n + " events from " + r.rows.length + " file(s) would go to index=" + idx + ". Nothing written." : "✓ " + n + " events from " + r.rows.length + " file(s) sent to index=" + idx + ".");
      });
    };
  }
  function modal(title, body) {
    var m = document.createElement("div"); m.className = "lv-modal";
    m.innerHTML = '<div class="card mbox"><h3>' + ic("upload", 18) + esc(title) + "</h3>" + body + '<div class="btns"><button class="btn" data-x>Close</button><button class="btn pri" data-r>Run</button></div><div class="mono out" data-o></div></div>';
    $("#lv-app").appendChild(m);
    var esc_ = function (e) { if (e.key === "Escape") close(); }, close = function () { m.remove(); document.removeEventListener("keydown", esc_); };
    document.addEventListener("keydown", esc_);
    var o = {}; m.addEventListener("click", function (e) { if (e.target === m || e.target.closest("[data-x]")) close(); if (e.target.closest("[data-r]") && o.run) o.run(m.querySelector("[data-o]")); });
    m.querySelector("[data-r]").focus();
    return o;
  }

  /* ------------------------------------------------------------ AI dock */
  function dock(root) {
    var d = document.createElement("div"); d.className = "dock"; d.id = "lvDock";
    d.innerHTML = '<div class="dbar" id="lvDbar"><span class="dot">' + ic("spark") + '</span><b>Ask AI about these logs</b><span class="ctx" id="lvDctx"></span><span class="mut sm" id="lvModel">Splunk AI Toolkit or your model</span><span id="lvDarr">▲</span></div>' +
      '<div class="dbody"><div class="chat"><div class="msgs" id="lvMsgs"></div><form class="ask" id="lvAsk"><input id="lvAskI" placeholder="e.g. Who failed and from which IPs?" autocomplete="off"><button class="btn pri">Send</button></form></div>' +
      '<div class="sugg"><h4>Try</h4>' + ["Summarize these logs", "Find anomalies", "Who failed and from which IPs?", "Write an alert for this", "Explain the first event", "Compare the origins"].map(function (x) { return '<button data-q="' + x + '">' + x + "</button>"; }).join("") + "</div></div>";
    root.querySelector("#lv-app").appendChild(d);
    $("#lvDbar").onclick = function () { d.classList.toggle("open"); $("#lvDarr").textContent = d.classList.contains("open") ? "▼" : "▲"; if (d.classList.contains("open") && !$("#lvMsgs").children.length) say("a", "Ask about the " + EV.length + " events in view. The question and the events (IPs, e-mails and account IDs masked) go to the default LLM of the Splunk AI Toolkit, or to the model set in Settings › AI assistant."); };
    $("#lvAsk").onsubmit = function (e) { e.preventDefault(); ask($("#lvAskI").value.trim()); $("#lvAskI").value = ""; };
    d.querySelector(".sugg").onclick = function (e) { var b = e.target.closest("[data-q]"); if (b) ask(b.dataset.q); };
    dockCtx();
  }
  function openDock() { var d = $("#lvDock"); if (d && !d.classList.contains("open")) $("#lvDbar").click(); var i = $("#lvAskI"); if (i) i.focus(); }
  function dockCtx() { var c = $("#lvDctx"); if (c) c.textContent = EV.length ? "Context: " + EV.length + " events · " + (S.file || S.r || S.a || (S.p ? PROV[S.p].n : "all sources")) : "No events yet"; }
  function say(who, text) { var m = document.createElement("div"); m.className = "msg " + who; m.textContent = text; $("#lvMsgs").appendChild(m); $("#lvMsgs").scrollTop = 1e9; return m; }
  function b64(s) { return btoa(unescape(encodeURIComponent(s))); }
  function ask(qn) {
    if (!qn) return; say("u", qn); var w = say("a", "Thinking…"); w.classList.add("wait");
    var ctx = "", lim = 18000;
    for (var i = 0; i < EV.length && ctx.length < lim; i++) ctx += iso(EV[i].t) + " " + (PROV[EV[i].p] || {}).n + " " + EV[i].src + " " + EV[i].raw.slice(0, 600) + "\n";
    run("| liveai question=" + q(qn) + " read=" + q(LAST_SPL) + ' context_b64="' + b64(ctx) + '"').then(function (r) {
      w.classList.remove("wait");
      if (r.err || !r.rows.length) { w.textContent = r.err || "No answer."; w.classList.add("bad"); return; }
      w.textContent = r.rows[0].answer; $("#lvModel").textContent = r.rows[0].model + " · " + r.rows[0].seconds + " s";
    });
  }

  /* ------------------------------------------------------------ Alerts */
  var STEP = 0, ACTIONS = [], TEMPLATES = {
    aws: [["Root account used", 'spath | search userIdentity.type="Root" eventType!="AwsServiceEvent"', "Critical"], ["Console login without MFA", 'spath | search eventName="ConsoleLogin" additionalEventData.MFAUsed="No"', "High"], ["Logging stopped or trail deleted", 'spath | search eventName IN ("StopLogging","DeleteTrail","UpdateTrail","PutEventSelectors")', "Critical"], ["AccessDenied burst", 'spath | search errorCode="AccessDenied" OR errorCode="UnauthorizedOperation" | stats count by userIdentity.arn sourceIPAddress | where count>20', "High"], ["Access key created", 'spath | search eventName="CreateAccessKey"', "Medium"], ["VPC REJECT to SSH or RDP", 'rex "^\\S+ \\S+ \\S+ (?<src>\\S+) (?<dst>\\S+) \\S+ (?<dport>\\d+) .* (?<action>ACCEPT|REJECT)" | search action=REJECT dport IN (22,3389) | stats count by src dst | where count>10', "High"], ["WAF BLOCK spike", 'spath | search action="BLOCK" | stats count by httpRequest.clientIp | where count>50', "Medium"]],
    azure: [["Role assignment written", 'spath | search operationName="MICROSOFT.AUTHORIZATION/ROLEASSIGNMENTS/WRITE"', "High"], ["Storage keys listed", 'spath | search operationName="MICROSOFT.STORAGE/STORAGEACCOUNTS/LISTKEYS/ACTION"', "Medium"], ["Failed sign-ins per user", 'spath | search properties.status.errorCode!=0 | stats count by properties.userPrincipalName | where count>10', "High"]],
    gcs: [["SetIamPolicy on a project", 'spath | search protoPayload.methodName="SetIamPolicy"', "High"], ["Service account key created", 'spath | search protoPayload.methodName="google.iam.admin.v1.CreateServiceAccountKey"', "High"]],
    s3compat: [["Deny burst", 'spath | search action="deny" | stats count by src | where count>100', "Medium"]],
    snowflake: [["Failed logins > 5 per user", 'spath | search IS_SUCCESS="NO" | stats count by USER_NAME CLIENT_IP | where count>5', "High"]],
    bigquery: [["Rows of interest", "spath | search severity=ERROR", "Medium"]], athena: [["Rows of interest", "spath | search action=deny", "Medium"]],
    "*": [["Failures on any source", BAD_SPL + " | stats count by source | where count>50", "High"], ["Root or admin activity on any cloud", 'search "Root" OR "ACCOUNTADMIN" OR "admin@"', "Critical"]]
  };
  function alerts(v) {
    v.innerHTML = '<div class="kpis" id="aKpi"></div><section class="card"><h3>' + ic("bell") + 'Alerts on live storage <span class="badge b-info">run by the search head on a cron · nothing indexed</span></h3><div class="scroll"><table id="aTbl"><tr><td class="empty">Loading…</td></tr></table></div></section>' +
      '<section class="card" id="wizard"><h3>' + ic("plus") + 'Create an alert <span class="grow"></span><span class="mut sm" id="wFrom"></span></h3><div class="wiz"><div class="steps" id="steps"></div><div id="panes"></div></div>' +
      '<div class="wfoot"><span class="out" id="wOut"></span><label class="chk"><input type="checkbox" id="wDis" checked> Save disabled</label><button class="btn" id="wPrev">Back</button><button class="btn" id="wTest">Test now (dry run)</button><button class="btn pri" id="wNext">Next</button></div></section>';
    var STEPS = ["Origin", "Detection", "Schedule", "Trigger", "Actions", "Review"];
    $("#steps").innerHTML = STEPS.map(function (s, i) { return '<button data-s="' + i + '"><b>' + (i + 1) + "</b>" + s + "</button>"; }).join("");
    $("#panes").innerHTML =
      '<div class="pane" data-p="0"><h4>1 · Origin of the logs</h4><div class="f3"><label class="inp">Source<select id="wProv"></select></label><label class="inp">Account<select id="wAcc"></select></label><label class="inp">Root (bucket, container, dataset…)<input id="wRoot" placeholder="* for every root"></label></div><div class="f3"><label class="inp">Folder / prefix<input id="wPre" placeholder="e.g. AWSLogs/"></label><label class="inp">File name contains<input id="wFile" placeholder="optional"></label><label class="inp">Table (SQL sources)<input id="wTable" placeholder="db.schema.table"></label></div><div class="f3"><label class="inp">Max files per run<input id="wMf" type="number" value="500"></label><label class="inp">Max events per run<input id="wMe" type="number" value="200000"></label><label class="inp">Max MB per file<input id="wMb" type="number" value="50"></label></div></div>' +
      '<div class="pane" data-p="1"><h4>2 · What to detect</h4><div class="tpls" id="tpls"></div><label class="inp">Search after the read command<textarea id="wSpl" rows="4" class="mono" spellcheck="false"></textarea></label><label class="inp" style="margin-top:10px">Alert name<input id="wName" placeholder="Live S3 · my alert"></label></div>' +
      '<div class="pane" data-p="2"><h4>3 · Schedule and time window</h4><div class="f3"><label class="inp">Run every<select id="wCron"><option value="*/5 * * * *">5 minutes</option><option value="*/15 * * * *" selected>15 minutes</option><option value="0 * * * *">hour</option><option value="0 */4 * * *">4 hours</option><option value="0 6 * * *">day at 06:00</option><option value="custom">custom cron</option></select></label><label class="inp">Cron<input id="wCronX" class="mono" value="*/15 * * * *"></label><label class="inp">Schedule window<select id="wSw"><option value="auto">Auto</option><option value="0">None</option><option value="5">5 minutes</option></select></label></div><div class="f3"><label class="inp">Look back<select id="wLook"><option value="5">5 min</option><option value="15" selected>15 min</option><option value="60">1 hour</option><option value="240">4 hours</option><option value="1440">24 hours</option></select></label><label class="inp">Delivery delay (logs land in storage after)<select id="wDelay"><option value="0">0 min</option><option value="2">2 min</option><option value="5">5 min</option><option value="10">10 min</option><option value="15">15 min</option><option value="30">30 min</option></select></label><label class="inp">Priority<select id="wPrio"><option value="0">Default</option><option value="1">Higher</option><option value="2">Highest</option></select></label></div><div class="win" id="win"></div><div class="mut sm" id="winTxt"></div></div>' +
      '<div class="pane" data-p="3"><h4>4 · Trigger</h4><div class="f3"><label class="inp">Trigger when<select id="wTrig"><option value="number of events">Number of results</option><option value="number of hosts">Number of hosts</option><option value="number of sources">Number of sources</option><option value="custom">Custom condition</option></select></label><label class="inp">Is<select id="wRel"><option>greater than</option><option>less than</option><option>equal to</option><option>not equal to</option><option>drops by</option><option>rises by</option></select></label><label class="inp">Value<input id="wQty" type="number" value="0"></label></div><div class="f3"><label class="inp">Trigger<select id="wOnce"><option value="1">Once per run</option><option value="0">For each result</option></select></label><label class="inp">Throttle<select id="wThr"><option value="0">Off</option><option value="1" selected>On</option></select></label><label class="inp">Suppress for<select id="wThrP"><option>15m</option><option selected>1h</option><option>4h</option><option>24h</option></select></label></div><div class="f3"><label class="inp">Suppress results with the same<input class="mono" id="wThrF" value="source"></label><label class="inp">Severity<select id="wSev"><option value="2">Info</option><option value="3">Low</option><option value="4">Medium</option><option value="5" selected>High</option><option value="6">Critical</option></select></label><label class="inp">Custom condition<input class="mono" id="wCond" placeholder="search count > 10"></label></div></div>' +
      '<div class="pane" data-p="4"><h4>5 · Actions <span class="mut sm">— every alert action installed on this stack</span></h4><div class="acts2" id="acts"><div class="empty">Loading the alert actions…</div></div></div>' +
      '<div class="pane" data-p="5"><h4>6 · Review</h4><div class="sum" id="sum"></div></div>';
    $("#wDelay").value = String([0, 2, 5, 10, 15, 30].indexOf(SETTINGS.delay) >= 0 ? SETTINGS.delay : 5);
    $("#steps").onclick = function (e) { var b = e.target.closest("[data-s]"); if (b) step(+b.dataset.s); };
    $("#wPrev").onclick = function () { step(STEP - 1); };
    $("#wNext").onclick = function () { if (STEP < 5) step(STEP + 1); else save(); };
    $("#wTest").onclick = test;
    $("#wCron").onchange = function () { if (this.value !== "custom") $("#wCronX").value = this.value; };
    ["#wDelay", "#wLook"].forEach(function (s) { $(s).onchange = win; });
    $("#wProv").onchange = function () { accs(); tpls(); };
    $("#tpls").onclick = function (e) { var b = e.target.closest(".tpl"); if (b) tpl(+b.dataset.t); };
    $("#acts").onclick = function (e) { var s = e.target.closest(".sw"); if (!s || s.disabled) return; s.classList.toggle("on"); s.closest(".ac").classList.toggle("on", s.classList.contains("on")); };
    sources().then(function (r) {
      var ps = ORDER.filter(function (p) { return r.rows.some(function (x) { return x.provider === p; }); });
      $("#wProv").innerHTML = '<option value="*">All object storage</option>' + ps.map(function (p) { return '<option value="' + p + '">' + PROV[p].n + "</option>"; }).join("");
      var pre = null; try { pre = JSON.parse(sessionStorage.getItem(APP + ":alert") || "null"); sessionStorage.removeItem(APP + ":alert"); } catch (e) { pre = null; }
      if (pre && pre.scope) {
        $("#wProv").value = pre.scope.p || "*"; accs(); if (pre.scope.a) $("#wAcc").value = pre.scope.a; $("#wRoot").value = pre.scope.r || ""; $("#wPre").value = pre.scope.prefix || "";
        if (pre.scope.file) { if (PROV[pre.scope.p] && PROV[pre.scope.p].kind === "sql") $("#wTable").value = pre.scope.file; else $("#wFile").value = pre.scope.file.split("/").pop(); }
        tpls(); if (pre.filter) { $("#wSpl").value = pre.filter; $$(".tpl").forEach(function (b) { b.classList.toggle("on", b.dataset.t === "-1"); }); }
        $("#wFrom").textContent = "Filled from your Explore search"; setTimeout(function () { $("#wizard").scrollIntoView({ behavior: "smooth" }); }, 80);
      } else { accs(); tpls(); }
      win(); step(0);
    });
    api("GET", "/servicesNS/-/-/alerts/alert_actions?count=0").then(function (j) { ACTIONS = j.entry || []; acts(); }).catch(function () { ACTIONS = []; acts(); });
    list();
  }
  function accs() {
    var p = $("#wProv").value;
    var names = (SOURCES || []).filter(function (x) { return p === "*" ? PROV[x.provider].kind === "object" : x.provider === p; }).map(function (x) { return x.account; });
    $("#wAcc").innerHTML = '<option value="*">All accounts</option>' + Array.from(new Set(names)).map(function (n) { return "<option>" + esc(n) + "</option>"; }).join("");
  }
  function tpls() {
    var p = $("#wProv").value, L = TEMPLATES[p] || [];
    $("#tpls").innerHTML = L.map(function (t, i) { return '<button class="tpl' + (i === 0 ? " on" : "") + '" data-t="' + i + '"><b>' + esc(t[0]) + "</b><small>" + t[2] + " · " + (p === "*" ? "all sources" : PROV[p].n) + "</small></button>"; }).join("") + '<button class="tpl' + (L.length ? "" : " on") + '" data-t="-1"><b>Write my own</b><small>Start from an empty search</small></button>';
    tpl(L.length ? 0 : -1);
  }
  function tpl(i) {
    var p = $("#wProv").value, t = (TEMPLATES[p] || [])[i];
    $$(".tpl").forEach(function (b) { b.classList.toggle("on", +b.dataset.t === i); });
    $("#wSpl").value = t ? t[1] : ""; if (t) { $("#wSev").value = { Info: "2", Low: "3", Medium: "4", High: "5", Critical: "6" }[t[2]]; $("#wName").value = "Live · " + (p === "*" ? "all" : PROV[p].n) + " · " + t[0]; }
  }
  function win() {
    var d = +$("#wDelay").value, l = +$("#wLook").value, e = "-" + (d + l) + "m@m", la = d ? "-" + d + "m@m" : "now";
    $("#win").innerHTML = '<div class="a">previous runs</div><div class="b">this run reads<br><span class="mono">' + e + " → " + la + '</span></div><div class="c">' + (d ? "last " + d + " min: files not in storage yet" : "no delay") + "</div>";
    $("#winTxt").innerHTML = 'dispatch.earliest_time = <span class="mono">' + e + '</span> · dispatch.latest_time = <span class="mono">' + la + "</span> · consecutive windows have no gap and no overlap, so each event is checked once.";
  }
  function step(i) {
    STEP = Math.max(0, Math.min(5, i));
    $$("#steps button").forEach(function (b, k) { b.classList.toggle("on", k === STEP); });
    $$("#panes .pane").forEach(function (p) { p.classList.toggle("on", +p.dataset.p === STEP); });
    $("#wNext").textContent = STEP === 5 ? "Save alert" : "Next";
    if (STEP === 5) $("#sum").textContent = Object.entries(params()).map(function (kv) { return kv[0] + " = " + kv[1]; }).join("\n");
  }
  var KNOWN = {
    email: ["mail", '<input data-p="action.email.to" placeholder="soc@example.com"><input data-p="action.email.subject" value="[$alert.severity$] $name$ – $job.resultCount$ results">', { "action.email.sendresults": "1", "action.email.inline": "1", "action.email.format": "table" }],
    webhook: ["hook", '<input data-p="action.webhook.param.url" placeholder="https://hooks.example.com/splunk">', {}],
    logevent: ["log", '<input data-p="action.logevent.param.index" value="main"><input data-p="action.logevent.param.event" value="$name$ fired with $job.resultCount$ results">', { "action.logevent.param.sourcetype": "s3live:alert" }],
    lookup: ["table", '<input data-p="action.lookup.filename" value="s3live_findings.csv">', { "action.lookup.append": "1" }],
    notable: ["shield", '<input data-p="action.notable.param.rule_title" value="$name$">', {}], risk: ["gauge", "", {}], sendtophantom: ["zap", "", {}]
  };
  function acts() {
    var list = ACTIONS.filter(function (a) { return a.content && a.content.is_custom !== undefined || KNOWN[a.name] || a.name; }).filter(function (a) { return a.name !== "script" && a.name !== "rss" && a.name !== "populate_lookup" && a.name !== "summary_index"; });
    var html = '<div class="ac on" data-a="track"><div class="h">' + ic("bell") + '<b>Add to Triggered Alerts</b><button class="sw on" aria-label="Turn Add to Triggered Alerts on or off"></button></div><small>Shows in Activity › Triggered Alerts</small></div>';
    html += list.map(function (a) {
      var k = KNOWN[a.name] || ["zap", "", {}], c = a.content || {};
      return '<div class="ac' + (a.name === "email" ? " on" : "") + '" data-a="' + esc(a.name) + '"><div class="h">' + ic(k[0]) + "<b>" + esc(c.label || a.name) + '</b><button class="sw' + (a.name === "email" ? " on" : "") + '" aria-label="Turn ' + esc(c.label || a.name) + ' on or off"></button></div><small>' + esc((c.description || "").slice(0, 110) || "Set its parameters after saving, in Splunk's alert editor") + '</small><div class="cfg inp">' + k[1] + "</div></div>";
    }).join("");
    $("#acts").innerHTML = html;
  }
  function readSpl() {
    var p = $("#wProv").value, a = $("#wAcc").value, isSql = PROV[p] && PROV[p].kind === "sql";
    if (isSql) return "| livequery provider=" + p + " account=" + q(a) + " table=" + q($("#wTable").value) + " limit=" + (+$("#wMe").value || 10000);
    var s = "| livesearch" + (p !== "*" ? " provider=" + p : "") + (a !== "*" ? " account=" + q(a) : "") + ($("#wRoot").value && $("#wRoot").value !== "*" ? " root=" + q($("#wRoot").value) : "") +
      ($("#wPre").value ? " prefix=" + q($("#wPre").value) : "") + ($("#wFile").value ? " file=" + q($("#wFile").value) : "");
    return s + " max_files=" + (+$("#wMf").value || 500) + " max_events=" + (+$("#wMe").value || 200000) + " max_mb=" + (+$("#wMb").value || 50);
  }
  function params() {
    var d = +$("#wDelay").value, l = +$("#wLook").value, f = $("#wSpl").value.trim().replace(/^\|\s*/, "");
    var o = { name: $("#wName").value.trim() || "Live alert", search: readSpl() + (f ? " | " + f : ""), is_scheduled: "1", cron_schedule: $("#wCronX").value.trim(),
      "dispatch.earliest_time": "-" + (d + l) + "m@m", "dispatch.latest_time": d ? "-" + d + "m@m" : "now", schedule_priority: ["default", "higher", "highest"][+$("#wPrio").value],
      "alert.digest_mode": $("#wOnce").value, "alert.severity": $("#wSev").value, "alert.suppress": $("#wThr").value, "alert.expires": "24h",
      description: "Created by Data Lake Live Search for Splunk: reads cloud storage at search time, nothing is indexed." };
    if ($("#wSw").value !== "auto") o.schedule_window = $("#wSw").value; else o.schedule_window = "auto";
    if ($("#wThr").value === "1") { o["alert.suppress.fields"] = $("#wThrF").value; o["alert.suppress.period"] = $("#wThrP").value; }
    if ($("#wTrig").value === "custom") { o.alert_type = "custom"; o.alert_condition = $("#wCond").value || "search count > 0"; } else { o.alert_type = $("#wTrig").value; o.alert_comparator = $("#wRel").value; o.alert_threshold = $("#wQty").value; }
    var acts = [];
    $$("#acts .ac.on").forEach(function (ac) {
      var n = ac.dataset.a; if (n === "track") { o["alert.track"] = "1"; return; }
      acts.push(n); o["action." + n] = "1";
      $$("[data-p]", ac).forEach(function (i) { if (i.value) o[i.dataset.p] = i.value; });
      var k = KNOWN[n]; if (k) for (var x in k[2]) o[x] = k[2][x];
    });
    if (!o["alert.track"]) o["alert.track"] = "0";
    o.actions = acts.join(",");
    o.disabled = $("#wDis").checked ? "1" : "0";
    return o;
  }
  function save() {
    var o = params(); $("#wOut").textContent = "Saving…";
    api("POST", "/servicesNS/" + encodeURIComponent(USER) + "/" + APP + "/saved/searches", o).then(function () { $("#wOut").textContent = "✓ Saved \"" + o.name + "\" " + (o.disabled === "1" ? "disabled" : "enabled") + "."; list(); }, function (e) { $("#wOut").textContent = "Not saved: " + e.message; });
  }
  function test() {
    var o = params(); $("#wOut").textContent = "Dry run…"; var t0 = Date.now();
    run(o.search, o["dispatch.earliest_time"], o["dispatch.latest_time"]).then(function (r) {
      var n = r.rows.length, thr = +$("#wQty").value, rel = $("#wRel").value;
      var fire = o.alert_type === "custom" ? "see condition" : (rel === "greater than" ? n > thr : rel === "less than" ? n < thr : rel === "equal to" ? n === thr : rel === "not equal to" ? n !== thr : "depends on the previous run");
      $("#wOut").textContent = r.err ? "Error: " + r.err : "Dry run · window " + o["dispatch.earliest_time"] + " → " + o["dispatch.latest_time"] + " · " + n + " results in " + ((Date.now() - t0) / 1000).toFixed(1) + " s · would trigger: " + fire + " · no action sent";
    });
  }
  function list() {
    Promise.all([api("GET", "/servicesNS/-/" + APP + "/saved/searches?count=0&search=" + encodeURIComponent("livesearch OR livequery OR s3cat")).catch(function () { return { entry: [] }; }),
      run("| rest splunk_server=local /servicesNS/-/" + APP + "/alerts/fired_alerts | stats sum(triggered_alert_count) as n by title")]).then(function (res) {
      var rows = (res[0].entry || []).filter(function (e) { return /\|\s*(livesearch|livequery|s3cat)\b/.test(e.content.search || ""); });
      var fired = {}; res[1].rows.forEach(function (x) { fired[x.title] = +x.n || 0; });
      var on = rows.filter(function (e) { return !e.content.disabled && e.content.is_scheduled; }).length, tot = Object.values(fired).reduce(function (a, b) { return a + b; }, 0);
      $("#aKpi").innerHTML = [["bell", rows.length, "Alerts", on + " enabled"], ["alert", tot, "Triggered", "kept by Splunk"], ["plug", (SOURCES || []).length, "Connections", "from installed add-ons"], ["clock", SETTINGS.delay + " min", "Delivery delay", "default for new alerts"], ["db2", "0 GB", "Ingested by alerts", "reading is free"], ["gauge", "cron", "Runs on", "the search head"]].map(function (k) { return '<div class="card kpi"><i>' + ic(k[0]) + "</i><div><b>" + k[1] + "</b><span>" + k[2] + "</span><br><em>" + k[3] + "</em></div></div>"; }).join("");
      $("#aTbl").innerHTML = "<tr><th>Alert</th><th>Read command</th><th>Cron</th><th>Window</th><th>Next run</th><th>Status</th><th>Triggered</th><th>Actions</th><th></th></tr>" + (rows.length ? rows.map(function (e) {
        var c = e.content, m = (c.search || "").match(/provider=(\w+)/);
        return "<tr><td><b>" + esc(e.name) + "</b></td><td>" + (m ? logo(m[1], 18) : logo("aws", 18)) + ' <span class="mono sm">' + esc((c.search || "").split("|")[1] || "").slice(0, 70) + '</span></td><td class="mono">' + esc(c.cron_schedule) + '</td><td class="mono">' + esc(c["dispatch.earliest_time"]) + " → " + esc(c["dispatch.latest_time"]) + "</td><td>" + esc((c.next_scheduled_time || "—").replace(/ [A-Z]{3,4}$/, "")) + '</td><td><span class="badge ' + (c.disabled ? 'b-off">disabled' : 'b-ok">enabled') + "</span></td><td>" + (fired[e.name] ? '<span class="badge b-high">' + fired[e.name] + "</span>" : "0") + '</td><td class="sm">' + esc(c.actions || "—") + '</td><td><a class="btn sm" href="/' + LOCALE + "/manager/" + APP + "/saved/searches?search=" + encodeURIComponent(e.name) + '">Edit</a> <button class="btn sm" data-tog="' + esc(e.name) + '" data-on="' + (c.disabled ? 0 : 1) + '">' + (c.disabled ? "Enable" : "Disable") + "</button></td></tr>";
      }).join("") : '<tr><td colspan="9" class="empty">No alert on live storage yet. Create one below, or from Explore with “Create alert”.</td></tr>');
      $("#aTbl").onclick = function (ev) {
        var b = ev.target.closest("[data-tog]"); if (!b) return; var e = rows.filter(function (x) { return x.name === b.dataset.tog; })[0];
        api("POST", e.links.alternate.replace(/^\/servicesNS/, "/servicesNS") + "/" + (b.dataset.on === "1" ? "disable" : "enable"), {}).then(list, function (er) { alert(er.message); });
      };
    });
  }

  /* ------------------------------------------------------------ Sources */
  /* Auth methods per source. Fields: [name, label, type, hint]; type "secret" is posted once and stored encrypted, never read back. */
  var REG = { t: "select", o: "", n: "region", l: "Region", h: "e.g. eu-west-1" };
  var AUTH = {
    aws: [
      ["access_key", "Access key", "IAM user access key. Add a session token for temporary credentials (AWS SSO, STS).", [["key_id", "Access key ID"], ["secret", "Secret access key", "secret"], ["session_token", "Session token (optional)", "secret"]]],
      ["assume_role", "Assume IAM role", "STS AssumeRole from a base credential: an access key saved here, an add-on account, or the instance profile. External ID supported.", [["base", "Base credential", "base"], ["role_arn", "Role ARN", "", "arn:aws:iam::111122223333:role/LogReader"], ["external_id", "External ID (optional)"], ["session_name", "Session name (optional)", "", "splunk-live-search"]]],
      ["instance_profile", "Instance profile (EC2 / ECS role)", "Splunk Enterprise running on AWS: credentials come from the instance metadata service (IMDSv2). Not available on Splunk Cloud.", []],
      ["web_identity", "Web identity (EKS IRSA)", "Splunk running on EKS with IAM roles for service accounts: the pod's web identity token is exchanged for the role.", [["role_arn", "Role ARN"], ["token_file", "Token file (optional)", "", "$AWS_WEB_IDENTITY_TOKEN_FILE"]]]
    ],
    s3compat: [["access_key", "Access key", "Access key and secret of the storage service.", [["key_id", "Access key ID"], ["secret", "Secret key", "secret"]]]],
    azure: [
      ["account_key", "Storage account key", "Shared key of one storage account.", [["account_name", "Storage account"], ["account_key", "Account key", "secret"]]],
      ["sas", "SAS token", "Shared access signature with read and list permissions on the containers.", [["account_name", "Storage account"], ["sas_token", "SAS token", "secret", "sv=2022-11-02&ss=b&srt=co&sp=rl&…"]]],
      ["sp_secret", "Service principal (client secret)", "Microsoft Entra ID app registration with the Storage Blob Data Reader role. Leave the account empty to list every storage account it can see.", [["tenant_id", "Tenant ID"], ["client_id", "Client ID"], ["client_secret", "Client secret", "secret"], ["account_name", "Storage account (optional)"]]],
      ["sp_cert", "Service principal (certificate)", "Same as above, authenticated with a certificate instead of a secret.", [["tenant_id", "Tenant ID"], ["client_id", "Client ID"], ["certificate", "Certificate and private key (PEM)", "secretarea"], ["account_name", "Storage account (optional)"]]],
      ["managed_identity", "Managed identity", "Splunk Enterprise running on an Azure VM or AKS: no secret stored. Give a client ID for a user-assigned identity.", [["client_id", "Client ID (optional)"], ["account_name", "Storage account (optional)"]]],
      ["connection_string", "Connection string", "The storage account connection string from the Azure portal.", [["connection_string", "Connection string", "secret"]]]
    ],
    gcs: [
      ["service_account", "Service account key (JSON)", "Key file of a service account with roles/storage.objectViewer.", [["service_account_json", "Service account JSON", "secretarea"]]],
      ["hmac", "HMAC keys", "Cloud Storage interoperability keys, read through the S3-compatible API.", [["access_id", "Access ID"], ["secret", "Secret", "secret"]]],
      ["metadata", "Attached service account (GCE / GKE)", "Splunk Enterprise running on Google Cloud: credentials come from the metadata server or Workload Identity.", []]
    ],
    athena: [["aws_connection", "Use an AWS connection", "Reuses an AWS connection (key, role or instance profile). Needs athena:StartQueryExecution, GetQueryExecution, GetQueryResults and glue:Get*.", [["base", "AWS connection", "base"], ["workgroup", "Work group", "", "primary"], ["output", "Query results location (optional)", "", "s3://my-athena-results/"]]]],
    bigquery: [
      ["service_account", "Service account key (JSON)", "Key file of a service account with roles/bigquery.dataViewer and roles/bigquery.jobUser.", [["service_account_json", "Service account JSON", "secretarea"], ["location", "Location (optional)", "", "EU"]]],
      ["gcp_connection", "Use a Google Cloud connection", "Reuses a Google Cloud connection (service account or metadata server).", [["base", "Google Cloud connection", "base"], ["location", "Location (optional)", "", "EU"]]],
      ["metadata", "Attached service account (GCE / GKE)", "Splunk Enterprise running on Google Cloud.", [["location", "Location (optional)", "", "EU"]]]
    ],
    snowflake: [
      ["dbconnect", "Splunk DB Connect connection", "Runs read-only queries through an existing DB Connect connection (dbxquery).", [["connection", "DB Connect connection", "dbx"]]],
      ["keypair", "Key pair (JWT)", "Snowflake SQL API with key-pair authentication, the recommended method for service users. (User and password: use a DB Connect connection.)", [["account", "Account identifier", "", "myorg-myaccount"], ["user", "User"], ["private_key", "Unencrypted private key, PKCS#8 (PEM)", "secretarea"]]],
      ["oauth", "OAuth token", "An OAuth access token issued by Snowflake or your identity provider.", [["account", "Account identifier"], ["token", "OAuth token", "secret"]]]
    ]
  };
  var COMMON = {
    aws: [["region", "Default region", "", "us-east-1"], ["endpoint", "Custom endpoint (optional)", "", "https://bucket.vpce-…amazonaws.com"], ["roots", "Buckets to show (optional)", "", "*cloudtrail*, org-logs"]],
    s3compat: [["preset", "Service", "preset"], ["endpoint", "Endpoint URL", "", "https://s3.eu-central-1.wasabisys.com"], ["region", "Region", "", "us-east-1"], ["path_style", "Path-style addressing", "check"], ["roots", "Buckets to show (optional)"]],
    azure: [["cloud", "Cloud", "cloud"], ["roots", "Containers to show (optional)", "", "insights-*"]],
    gcs: [["project", "Project ID"], ["roots", "Buckets to show (optional)"]],
    athena: [["region", "Region", "", "eu-west-1"], ["roots", "Databases to show (optional)"]],
    bigquery: [["project", "Project ID"], ["roots", "Datasets to show (optional)"]],
    snowflake: [["warehouse", "Warehouse (optional)"], ["role", "Role (optional)"], ["roots", "Schemas to show (optional)", "", "SNOWFLAKE.ACCOUNT_USAGE, SECURITY.*"]]
  };
  var PRESETS = [["minio", "MinIO", "https://minio.example.com:9000", 1], ["wasabi", "Wasabi", "https://s3.{region}.wasabisys.com", 0], ["r2", "Cloudflare R2", "https://{account_id}.r2.cloudflarestorage.com", 1], ["oci", "Oracle OCI Object Storage", "https://{namespace}.compat.objectstorage.{region}.oraclecloud.com", 1], ["b2", "Backblaze B2", "https://s3.{region}.backblazeb2.com", 0], ["ibm", "IBM Cloud Object Storage", "https://s3.{region}.cloud-object-storage.appdomain.cloud", 0], ["oss", "Alibaba Cloud OSS", "https://oss-{region}.aliyuncs.com", 0], ["do", "DigitalOcean Spaces", "https://{region}.digitaloceanspaces.com", 0], ["ceph", "Ceph / other", "https://", 1]];
  var CONN_EP = "/servicesNS/nobody/" + APP + "/" + APP + "_connection";
  var SEL_EP = "/servicesNS/nobody/" + APP + "/configs/conf-" + APP + "_settings/sources";
  function connKey(x) { return x.provider + ":" + x.account; }

  function sourcesPage(v) {
    var ROWS = [], SEL = { off: [], hidden: [] }, SAVED = {};
    v.innerHTML =
      '<section class="card"><h3>' + ic("plug") + 'Add-ons found on this search head <span class="grow"></span><button class="btn sm" id="sScan">Re-scan</button></h3><div class="scroll"><table id="sAdd"><tr><td class="empty">Reading the installed add-ons…</td></tr></table></div></section>' +
      '<section class="card"><h3>' + ic("explore") + 'Sources shown in Explore <span class="badge b-info">tick what the search tree should show</span><span class="grow"></span><span class="mut sm" id="sSaved"></span><button class="btn sm" id="sTest">Test all</button></h3><div class="pcards" id="pcards"><div class="empty">Reading the connections…</div></div></section>' +
      '<section class="card"><h3>' + ic("key") + 'Authentication methods</h3><div class="scroll"><table><tr><th>Source</th><th>Reused from an add-on</th><th>Configure here</th></tr>' +
      ORDER.map(function (p) { return "<tr><td>" + logo(p, 20) + " " + PROV[p].n + "</td><td>" + esc({ aws: "Splunk Add-on for AWS: access keys, IAM roles", azure: "Microsoft Cloud Services: storage key, SAS, Azure app account", gcs: "Google Cloud Platform: service account", s3compat: "—", athena: "Splunk Add-on for AWS", bigquery: "Google Cloud Platform", snowflake: "DB Connect: Snowflake connections" }[p]) + "</td><td>" + AUTH[p].map(function (a) { return esc(a[1]); }).join(" · ") + "</td></tr>"; }).join("") + "</table></div></section>";

    function addons() {
      run("| livesources addons=true").then(function (r) {
        $("#sAdd").innerHTML = "<tr><th>Add-on</th><th>State</th><th>Connections found</th><th>Readable</th><th>What it means</th></tr>" + (r.rows.length ? r.rows.map(function (a) {
          var st = a.state === "enabled" ? '<span class="badge b-ok">installed · enabled</span>' : a.state === "disabled" ? '<span class="badge b-high">installed · disabled</span>' : '<span class="badge b-off">not installed</span>';
          var rd = a.state !== "enabled" ? "—" : +a.unreadable ? '<span class="badge b-crit">' + (a.found - a.unreadable) + " / " + a.found + "</span>" : '<span class="badge b-ok">' + a.found + " / " + a.found + "</span>";
          return "<tr><td><b>" + esc(a.label) + '</b><br><span class="mut sm mono">' + esc(a.app) + (a.version ? " " + esc(a.version) : "") + "</span></td><td>" + st + "</td><td>" + esc(a.found || 0) + "</td><td>" + rd + '</td><td class="sm">' + esc(a.note || "") + "</td></tr>";
        }).join("") : '<tr><td class="err">' + esc(r.err || "Nothing found") + "</td></tr>");
      });
    }
    function draw() {
      $("#pcards").innerHTML = ORDER.map(function (p) {
        var rr = ROWS.filter(function (x) { return x.provider === p; }), on = SEL.off.indexOf(p) < 0;
        return '<div class="pc' + (on ? "" : " off") + '" style="--c:' + PROV[p].c + '"><div class="h">' + logo(p, 38) + "<div><b>" + PROV[p].n + "</b><small>" + rr.length + " connection" + (rr.length === 1 ? "" : "s") + '</small></div><span class="grow"></span><label class="chk" title="Show this source in the Explore tree"><button class="sw' + (on ? " on" : "") + '" data-prov="' + p + '" aria-label="Show ' + esc(PROV[p].n) + ' in Explore"></button></label></div><ul>' +
          (rr.length ? rr.map(function (x) {
            var st = x.status || "", ok = /^ok/.test(st), bad = /error|HTTP|denied|fail/i.test(st), vis = SEL.hidden.indexOf(connKey(x)) < 0;
            return '<li class="' + (vis ? "" : "dim") + '"><input type="checkbox" data-conn="' + esc(connKey(x)) + '"' + (vis ? " checked" : "") + (on ? "" : " disabled") + ' aria-label="Show ' + esc(x.account) + ' in Explore">' +
              '<b class="mono nm" title="' + esc(x.account) + '">' + esc(x.account) + "</b>" +
              '<span class="badge ' + (ok ? "b-ok" : bad ? "b-crit" : "b-off") + '">' + (ok ? esc(st.replace(/^ok · /, "")) : bad ? "error" : "not tested") + "</span>" +
              '<button class="btn sm" data-test="' + esc(connKey(x)) + '">Test</button>' + (x.origin === "app" ? '<button class="btn sm" data-edit="' + esc(connKey(x)) + '">Edit</button>' : "") +
              '<div class="meta">' + esc(x.origin === "app" ? "Configured here" : short(x.detected_from)) + (x.auth ? " · " + esc(x.auth) : "") + (bad ? '<span class="errl">' + esc(st) + "</span>" + (x.hint ? '<span class="hintl">' + esc(x.hint) + "</span>" : "") : "") + "</div></li>";
          }).join("") : '<li class="mut sm">Nothing detected. Add a connection below.</li>') +
          '</ul><button class="btn sm pri" data-add="' + p + '">' + ic("plus", 14) + " Add connection</button></div>";
      }).join("");
    }
    function load() {
      return Promise.all([run("| livesources"), api("GET", SEL_EP).catch(function () { return { entry: [{ content: {} }] }; }), api("GET", CONN_EP + "?count=0").catch(function () { return { entry: [] }; })]).then(function (r) {
        ROWS = r[0].rows; var c = (r[1].entry[0] || {}).content || {};
        SEL = { off: (c.providers_off || "").split(",").filter(Boolean), hidden: (c.hidden || "").split(",").filter(Boolean) };
        SAVED = {}; (r[2].entry || []).forEach(function (e) { SAVED[e.content.provider + ":" + e.name] = e; });
        if (r[0].err) $("#pcards").innerHTML = '<div class="err">' + esc(r[0].err) + "</div>"; else draw();
      });
    }
    function saveSel() {
      $("#sSaved").textContent = "Saving…";
      api("POST", SEL_EP, { providers_off: SEL.off.join(","), hidden: SEL.hidden.join(",") }).then(function () { $("#sSaved").textContent = "✓ Saved — Explore shows only the ticked sources"; delete cache.sources; }, function (e) { $("#sSaved").textContent = "Not saved: " + e.message; });
    }
    function test(key) {
      var x = ROWS.filter(function (r) { return connKey(r) === key; })[0]; if (!x) return Promise.resolve();
      x.status = "testing…"; draw();
      return run("| livesources test=true provider=" + x.provider + " account=" + q(x.account)).then(function (r) { x.status = r.err || ((r.rows[0] || {}).status) || "error: no answer"; x.hint = (r.rows[0] || {}).hint || ""; draw(); });
    }
    $("#pcards").onclick = function (e) {
      var t = e.target.closest("[data-prov],[data-test],[data-edit],[data-add]"); if (!t) return;
      if (t.dataset.prov) { var p = t.dataset.prov, i = SEL.off.indexOf(p); if (i < 0) SEL.off.push(p); else SEL.off.splice(i, 1); draw(); saveSel(); }
      else if (t.dataset.test) test(t.dataset.test);
      else if (t.dataset.add) connModal(t.dataset.add, null);
      else if (t.dataset.edit) { var k = t.dataset.edit; connModal(k.split(":")[0], SAVED[k] || { name: k.split(":").slice(1).join(":"), content: {} }); }
    };
    $("#pcards").onchange = function (e) {
      var t = e.target.closest("[data-conn]"); if (!t) return; var k = t.dataset.conn, i = SEL.hidden.indexOf(k);
      if (t.checked && i >= 0) SEL.hidden.splice(i, 1); else if (!t.checked && i < 0) SEL.hidden.push(k);
      draw(); saveSel();
    };
    $("#sTest").onclick = function () { $("#sTest").textContent = "Testing…"; ROWS.reduce(function (pr, x) { return pr.then(function () { return test(connKey(x)); }); }, Promise.resolve()).then(function () { $("#sTest").textContent = "Test all"; }); };
    $("#sScan").onclick = function () { addons(); load(); };

    /* Add / edit one connection: method cards, the method's fields, common fields, save, then test. */
    function connModal(p, ex) {
      var meths = AUTH[p], cur = ex ? (ex.content.auth_type || meths[0][0]) : meths[0][0], c = ex ? ex.content : {};
      var m = document.createElement("div"); m.className = "lv-modal";
      m.innerHTML = '<div class="card mbox wide" role="dialog" aria-modal="true" aria-label="Connection"><h3>' + logo(p, 26) + " " + (ex ? "Edit" : "Add") + " a connection · " + PROV[p].n + '<span class="grow"></span><button class="btn sm" data-x aria-label="Close">✕</button></h3>' +
        '<label class="inp">Connection name<input id="cName" value="' + esc(ex ? ex.name : "") + '" ' + (ex ? "disabled" : "") + ' placeholder="e.g. prod-logging" pattern="[A-Za-z0-9_.-]+"></label>' +
        '<div class="mlab">Authentication method</div><div class="meths" id="cMeth">' + meths.map(function (a) { return '<button class="meth' + (a[0] === cur ? " on" : "") + '" data-m="' + a[0] + '"><b>' + esc(a[1]) + "</b><small>" + esc(a[2]) + "</small></button>"; }).join("") + "</div>" +
        '<div class="mf" id="cF"></div><div class="mlab">Options</div><div class="mf" id="cC"></div>' +
        '<p class="mut sm">' + ic("shield", 14) + " Secrets are stored encrypted in Splunk (storage/passwords) and never shown again. The app proxy (Settings) is used for every call.</p>" +
        '<div class="mono out" id="cOut"></div><div class="btns"><button class="btn" data-x>Cancel</button>' + (ex ? '<button class="btn" id="cDel">Delete</button>' : "") + '<button class="btn pri" id="cSave">Save and test</button></div></div>';
      $("#lv-app").appendChild(m);
      function field(f, val) {
        var n = f[0], l = f[1], t = f[2] || "", ph = f[3] || "";
        if (t === "check") return '<label class="chk"><input type="checkbox" data-f="' + n + '"' + (val === "1" ? " checked" : "") + "> " + esc(l) + "</label>";
        if (t === "cloud") return '<label class="inp">' + esc(l) + '<select data-f="' + n + '">' + [["public", "Azure (public)"], ["usgov", "Azure Government"], ["china", "Azure China (21Vianet)"]].map(function (o) { return '<option value="' + o[0] + '"' + (val === o[0] ? " selected" : "") + ">" + o[1] + "</option>"; }).join("") + "</select></label>";
        if (t === "preset") return '<label class="inp">' + esc(l) + '<select data-f="' + n + '" id="cPre">' + PRESETS.map(function (o) { return '<option value="' + o[0] + '"' + (val === o[0] ? " selected" : "") + ">" + o[1] + "</option>"; }).join("") + "</select></label>";
        if (t === "base" || t === "dbx") {
          var opts = t === "dbx" ? ROWS.filter(function (x) { return x.provider === "snowflake" && x.origin !== "app"; }).map(function (x) { return x.account; }) :
            ROWS.filter(function (x) { return x.provider === (p === "bigquery" ? "gcs" : "aws"); }).map(function (x) { return x.account; }).concat(p === "aws" ? ["instance profile"] : []);
          return '<label class="inp">' + esc(l) + '<select data-f="' + n + '">' + (opts.length ? opts.map(function (o) { return '<option' + (val === o ? " selected" : "") + ">" + esc(o) + "</option>"; }).join("") : "<option value=\"\">none found — add one first</option>") + "</select></label>";
        }
        if (t === "secretarea") return '<label class="inp">' + esc(l) + '<textarea data-f="' + n + '" data-secret rows="4" class="mono" spellcheck="false" placeholder="' + (ex ? "•••••• saved — paste to replace" : esc(ph || "-----BEGIN …")) + '"></textarea></label>';
        return '<label class="inp">' + esc(l) + '<input data-f="' + n + '"' + (t === "secret" ? ' type="password" data-secret autocomplete="new-password" placeholder="' + (ex ? "•••••• saved — type to replace" : esc(ph)) + '"' : ' value="' + esc(val || "") + '" placeholder="' + esc(ph) + '"') + "></label>";
      }
      function fill() {
        var a = meths.filter(function (x) { return x[0] === cur; })[0];
        $("#cF").innerHTML = a[3].length ? a[3].map(function (f) { return field(f, c[f[0]]); }).join("") : '<p class="mut sm">Nothing to enter: the credentials come from where Splunk runs.</p>';
        $("#cC").innerHTML = COMMON[p].map(function (f) { return field(f, c[f[0]]); }).join("");
        var pre = $("#cPre"); if (pre) pre.onchange = function () { var o = PRESETS.filter(function (x) { return x[0] === pre.value; })[0]; var ep = m.querySelector('[data-f="endpoint"]'), ps = m.querySelector('[data-f="path_style"]'); ep.value = o[2]; ps.checked = !!o[3]; };
      }
      fill();
      function close() { m.remove(); document.removeEventListener("keydown", kd); }
      function kd(e) { if (e.key === "Escape") close(); }
      document.addEventListener("keydown", kd);
      m.querySelector("#cMeth").onclick = function (e) { var b = e.target.closest("[data-m]"); if (!b) return; cur = b.dataset.m; m.querySelectorAll(".meth").forEach(function (x) { x.classList.toggle("on", x === b); }); fill(); };
      m.addEventListener("click", function (e) { if (e.target === m || e.target.closest("[data-x]")) close(); });
      if (ex) m.querySelector("#cDel").onclick = function () { api("DELETE", CONN_EP + "/" + encodeURIComponent(ex.name)).then(function () { close(); delete cache.sources; load(); }, function (er) { $("#cOut").textContent = "Not deleted: " + er.message; }); };
      m.querySelector("#cSave").onclick = function () {
        var name = (ex ? ex.name : $("#cName").value.trim()), out = $("#cOut");
        if (!/^[A-Za-z0-9_.-]{1,64}$/.test(name)) { out.textContent = "Give the connection a name: letters, digits, . _ - only."; return; }
        var body = { provider: p, auth_type: cur };
        m.querySelectorAll("[data-f]").forEach(function (f) { var v = f.type === "checkbox" ? (f.checked ? "1" : "0") : f.value.trim(); if (f.hasAttribute("data-secret") && !v) return; body[f.dataset.f] = v; });
        if (!ex) body.name = name;
        out.textContent = "Saving…";
        api("POST", ex ? CONN_EP + "/" + encodeURIComponent(name) : CONN_EP, body).then(function () {
          out.textContent = "Saved. Testing…"; delete cache.sources;
          return run("| livesources test=true provider=" + p + " account=" + q(name)).then(function (r) {
            var st = r.err || ((r.rows[0] || {}).status) || "no answer";
            out.innerHTML = (/^ok/.test(st) ? '<span class="good">✓ ' : '<span class="errl">✕ ') + esc(st) + "</span>" + ((r.rows[0] || {}).hint ? "<br>" + esc(r.rows[0].hint) : "");
            load();
          });
        }, function (er) { out.textContent = "Not saved: " + er.message; });
      };
    }
    addons(); load();
  }

  /* ------------------------------------------------------------ Guide */
  function guide(v) {
    v.innerHTML = '<div class="gcols"><div class="card gs"><b>1</b><h4>Detect</h4><p>The app lists the accounts already saved in the Splunk Add-on for AWS, Microsoft Cloud Services, Google Cloud Platform and Splunk DB Connect. Nothing to set up when they are there.</p></div><div class="card gs"><b>2</b><h4>Search and browse</h4><p>Pick any origin — source, account, root, folder or file — and search it. The files of the period are read on the search head, in parallel, and shown as events. They live in the search job only.</p></div><div class="card gs"><b>3</b><h4>Alert and act</h4><p>Schedule the same search as an alert with any installed alert action, ask the AI assistant, or send chosen files to an index. Only what you index counts toward your license.</p></div></div>' +
      '<section class="card"><h3>' + ic("plug") + 'Data flow</h3><img class="flow" alt="Data flow: cloud storage, connections, search head commands, Explore, Alerts, AI assistant, index on request" src="' + STATIC + 'docs/live_search_dataflow.svg"></section>' +
      '<section class="card"><h3>' + ic("clock") + 'Why alerts wait for the delivery delay</h3><p class="pad">Clouds write log files to storage a few minutes after the events happen — about 5 minutes is common, CloudTrail can take up to 15. An alert that read “the last 15 minutes” would look before the files exist. Each alert therefore reads <code>[now − delay − look back, now − delay)</code>, for example <code>-20m@m</code> to <code>-5m@m</code>. Consecutive windows have no gap and no overlap, so each event is checked once. The default delay is 5 minutes and can be changed in Settings › General.</p></section>' +
      '<section class="card"><h3>' + ic("explore") + 'Search commands</h3><div class="scroll"><table><tr><th>Command</th><th>What it does</th><th>Example</th></tr>' +
      [["livesources", "Connections detected from the installed add-ons (test=true checks them)", "| livesources test=true"], ["livels", "Roots, folders, files or tables of a connection", '| livels provider=gcs account="org-logging"'], ["livesearch", "Reads the files of the period from every matching object store, in parallel", '| livesearch provider=aws account="*" root="*cloudtrail*" | spath | search errorCode=AccessDenied'], ["livequery", "Reads a Snowflake, BigQuery or Athena table, or runs read-only SQL", '| livequery provider=snowflake account="prod" table="SNOWFLAKE.ACCOUNT_USAGE.LOGIN_HISTORY"'], ["liveai", "Asks the AI assistant (AI Toolkit or your model)", '| liveai question="Summarize the failures"'], ["s3accounts · s3buckets · s3ls · s3cat", "Version 1.0 commands, unchanged", '| s3cat account="prod" bucket="logs" key="file.json.gz"']].map(function (r) { return '<tr><td class="mono">| ' + r[0] + "</td><td>" + r[1] + '</td><td class="mono sm">' + esc(r[2]) + "</td></tr>"; }).join("") + "</table></div></section>" +
      '<section class="card"><h3>' + ic("gauge") + 'Fast by design</h3><p class="pad">Date folders and dated file names (2026/12/17/, dt=2026-12-17, year=/month=, …T2305Z…) are used to skip everything outside the period without listing it. Sources, accounts and files are read in parallel (8 at a time by default, up to 32). Tree levels are loaded only when you open them and cached for the page. Limits per read (files, events, MB) stop large reads early.</p></section>';
  }

  /* ------------------------------------------------------------ start */
  function start() {
    var root = document.getElementById("lv-root");
    if (!root) { setTimeout(start, 100); return; }
    if (root.firstChild) return;
    var view = root.getAttribute("data-view") || "explore", v = shell(root, view);
    ({ explore: explore, alerts: alerts, sources: sourcesPage, guide: guide }[view] || explore)(v);
    dock(root);
  }
  if (typeof require === "function") require(["splunkjs/mvc/simplexml/ready!"], start, start); else start();
})();
