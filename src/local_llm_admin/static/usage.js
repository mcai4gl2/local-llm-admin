"use strict";
const $ = (id) => document.getElementById(id);
let range = { days: 30 };
let sessPage = 1;
let lastDaily = null;
let requestGeneration = 0, dailyChecked = null, sessionsChecked = null;

function isoLocal(d) { return OpsTime.day(d); }
function params() {
  if (range.from) return `from=${range.from}&to=${range.to}`;
  const to = new Date(); const from = new Date(to.getTime() - (range.days - 1) * 86400000);
  return `from=${isoLocal(from)}&to=${isoLocal(to)}`;
}

function showError(e) {
  const box = $("usage-error");
  if (!e) { box.hidden = true; return; }
  box.hidden = false;
  box.textContent = e.body?.error === "config" ? "LiteLLM key is not configured on the admin (LITELLM_ADMIN_KEY)."
    : e.body?.error === "auth" ? "LiteLLM rejected the admin key. Check LITELLM_ADMIN_KEY."
    : e.body?.error === "unreachable" ? "The LiteLLM gateway is unreachable." : e.message;
}

async function loadDaily() {
  const gen = requestGeneration, query = params();
  $("daily-state").textContent = "Refreshing · previous values may be stale";
  try {
    const r = await api(`/api/usage/daily?${query}`);
    if (gen !== requestGeneration) return;
    showError(null); lastDaily = r;
    dailyChecked = Date.now() / 1000; $("daily-state").textContent = "Updated " + fmt.time(dailyChecked);
    const t = r.totals;
    $("usage-totals").replaceChildren(
      ...[["Requests", fmt.num(t.api_requests)], ["Prompt tokens", fmt.num(t.prompt_tokens)],
        ["Completion tokens", fmt.num(t.completion_tokens)], ["Failed requests", fmt.num(t.failed_requests)]]
        .map(([k, v]) => el("div", {}, el("div", { class: "label", text: k }), el("div", { class: "hero-value", text: v }))),
      ...(r.truncated ? [el("div", { class: "error", text: "LiteLLM reported more data than it returned; totals may be incomplete." })] : []));
    drawDaily();
    const rows = [];
    for (const d of [...r.days].reverse()) {
      if (!d.api_requests) continue;
      const apps = d.apps.length ? d.apps : [{ app: "—", ...d }];
      apps.forEach((a, i) => rows.push(el("tr", { class: i === 0 ? "group-start" : null },
        el("td", { text: i === 0 ? d.date : "" }), el("td", { text: a.app }),
        el("td", { class: "num", text: fmt.num(a.api_requests) }), el("td", { class: "num", text: fmt.num(a.prompt_tokens) }),
        el("td", { class: "num", text: fmt.num(a.completion_tokens) }),
        el("td", { class: `num ${a.failed_requests ? "bad" : ""}`, text: fmt.num(a.failed_requests) }),
        el("td", {}, i === 0 ? [...d.active_models.map((n) => el("span", { class: "pill", text: n })),
          d.active_models.length > 1 ? el("span", { class: "muted", title: "Several models served this route today; tokens are not split between them.", text: " unallocated" }) : null] : []))));
    }
    $("daily-table").querySelector("tbody").replaceChildren(...(rows.length ? rows :
      [el("tr", {}, el("td", { colspan: 7, class: "muted", text: "No local-model requests in this range." }))]));
  } catch (e) { if (gen !== requestGeneration) return; showError(e); $("daily-state").textContent = `Unavailable: ${e.message} · last success ${fmt.time(dailyChecked)}`; }
}

function drawDaily() {
  if (!lastDaily) return;
    stackedBars($("usage-chart"), lastDaily.days.map((d) => ({
      label: d.date, a: d.prompt_tokens, b: d.completion_tokens,
      lines: [d.date, `Prompt ${fmt.num(d.prompt_tokens)}`, `Completion ${fmt.num(d.completion_tokens)}`, `${fmt.num(d.api_requests)} requests`],
    })));
}

async function loadSessions() {
  const gen = requestGeneration, page = sessPage, query = params();
  $("sessions-state").textContent = "Refreshing · previous values may be stale";
  try {
    const r = await api(`/api/usage/sessions?${query}&page=${page}`);
    if (gen !== requestGeneration || page !== sessPage) return;
    sessionsChecked = Date.now() / 1000; $("sessions-state").textContent = "Updated " + fmt.time(sessionsChecked);
    $("sessions-table").querySelector("tbody").replaceChildren(...r.sessions.map((s) => el("tr", {},
      el("td", { text: s.app }), el("td", {}, el("code", { text: s.session_id })),
      el("td", { class: "num", text: fmt.num(s.requests) }), el("td", { class: "num", text: fmt.num(s.prompt_tokens) }),
      el("td", { class: "num", text: fmt.num(s.completion_tokens) }),
      el("td", { text: fmt.time(OpsTime.epoch(s.first_ts)) }),
      el("td", { text: fmt.time(OpsTime.epoch(s.last_ts)) }),
      el("td", {}, el("span", { class: "ok", text: `${s.success} ok` }), s.failure ? el("span", { class: "bad", text: ` · ${s.failure} failed` }) : null))));
    $("page-info").textContent = `Page ${r.page} of ${r.total_pages} · ${r.total_sessions} sessions${r.truncated ? " (truncated)" : ""}`;
    $("prev").disabled = r.page <= 1; $("next").disabled = r.page >= r.total_pages;
  } catch (e) { if (gen !== requestGeneration || page !== sessPage) return; showError(e); $("sessions-state").textContent = `Unavailable: ${e.message} · last success ${fmt.time(sessionsChecked)}`; }
}

document.querySelectorAll("[role=tab]").forEach((t) => t.addEventListener("click", () => {
  document.querySelectorAll("[role=tab]").forEach(o => { o.setAttribute("aria-selected", String(o === t)); o.tabIndex = o === t ? 0 : -1; });
  document.querySelectorAll("[data-panel]").forEach((p) => (p.hidden = p.dataset.panel !== t.dataset.tab));
  if (t.dataset.tab === "sessions") loadSessions();
}));
document.querySelector('[role="tablist"]').addEventListener("keydown", ev => {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  let index = tabs.indexOf(document.activeElement);
  if (ev.key === "ArrowRight") index = (index + 1) % tabs.length;
  else if (ev.key === "ArrowLeft") index = (index - 1 + tabs.length) % tabs.length;
  else if (ev.key === "Home") index = 0;
  else if (ev.key === "End") index = tabs.length - 1;
  else return;
  ev.preventDefault(); tabs[index].focus(); tabs[index].click();
});
$("prev").addEventListener("click", () => { sessPage--; loadSessions(); });
$("next").addEventListener("click", () => { sessPage++; loadSessions(); });
window.addEventListener("resize", drawDaily);

const sourceNames = { gateway: "Shared gateway", chat: "Admin Chat", benchmark: "Benchmark",
  eval: "Evaluation", compatibility: "Compatibility", judge: "Local judge" };
const filters = { backend: "", origin: "", model: "" };
let local = null;

function loadProxy() {
  if (!$("proxy-report").open) return;
  const gen = requestGeneration;
  api("/api/usage/health").then(h => {
    if (gen !== requestGeneration) return;
    $("gw-health").textContent = !h.reachable ? "Gateway unreachable" : h.key_ok ? "Gateway OK" : "Gateway key unavailable";
  }).catch(() => { if (gen === requestGeneration) $("gw-health").textContent = "Gateway status unavailable"; });
  loadDaily();
  if (!$("panel-sessions").hidden) loadSessions();
}
$("proxy-report").addEventListener("toggle", loadProxy);

function metric(label, value, note) {
  return el("div", {class:"tile"}, el("div", {class:"label", text:label}),
    el("div", {class:"value", text:value}), el("div", {class:"sub", text:note}));
}

function known(row, field) {
  if (row.requests && (row[field+"_measured"] === 0 || row.requests === row.running)) return null;
  return row[field+"_tokens"];
}

function drawLocal() {
  if (!local) return;
  const values = local.series.map(d => {
    const before = d.start < local.coverage_start;
    const n = d.requests - (d.running || 0);
    const gap = (local.gaps || []).some(g => g.ended >= d.start && g.started < d.start + (local.hourly ? 3600 : 86400));
    const unavailable = (!d.requests && (before || gap || d.start > local.as_of)) || (n > 0 && d.missing === n);
    return {label:d.label, a:unavailable ? null : known(d,"input"), b:unavailable ? null : known(d,"output"),
      lines:[d.label, fmt.num(d.requests) + " tracked requests",
        "Known input " + fmt.num(unavailable ? null : known(d,"input")),
        "Known output " + fmt.num(unavailable ? null : known(d,"output")),
        fmt.num(d.measured) + " of " + fmt.num(n) + " terminal calls measured",
        gap ? "Capture uncertain" : d.start > local.as_of ? "Future interval" : before ? "Earlier history may be incomplete" : d.requests ? "Local accounting" : "No tracked requests"]};
  });
  stackedBars($("local-chart"), values);
}

function renderGroups(groups) {
  $("usage-groups").replaceChildren(...Object.entries({model:"By model",origin:"By source",backend:"By engine",client:"By client"})
    .map(([key,title]) => {
      const rows = groups[key] || [];
      const peak = Math.max(1,...rows.map(r => r.requests));
      const card = el("section",{class:"card"},el("h2",{text:title}));
      if (!rows.length) card.append(el("p",{class:"muted",text:"No tracked requests."}));
      for (const r of rows) {
        const name = key === "origin" ? sourceNames[r.name] : r.name;
        card.append(el("div", {class:"usage-row"},
          el("div",{class:"card-head"},el("strong",{text:name || r.name}),el("span",{text:fmt.num(r.requests)+" requests"})),
          el("div",{class:"meter"},el("span",{style:"width:"+100*r.requests/peak+"%"})),
          el("div",{class:"muted",text:fmt.num(r.input_measured===0 && r.output_measured===0 ? null : r.input_tokens+r.output_tokens)+" known tokens · "+fmt.num(r.measured)+" measured"})));
      }
      if (key === "client") card.append(el("small",{class:"muted",text:"A shared key cannot identify individual apps. Shared client includes direct gateway and proxy traffic."}));
      return card;
    }));
}

function drawHeatmap(matrix) {
  const max = Math.max(1,...matrix.flat());
  const headings = Array.from({length:24},(_,i)=>el("th",{scope:"col",text:String(i).padStart(2,"0")}));
  const rows = matrix.map((hours,index) => el("tr",{},el("th",{scope:"row",text:["Mon","Tue","Wed","Thu","Fri","Sat","Sun"][index]}),
    ...hours.map(n=>el("td",{text:fmt.num(n),style:"--intensity:"+Math.round(40*n/max)+"%"}))));
  $("usage-heatmap").replaceChildren(el("thead",{},el("tr",{},el("th",{text:"Day"}),...headings)),el("tbody",{},...rows));
}

function renderLocal(data) {
  local = data;
  const t = data.totals, n = t.requests - (t.running || 0);
  const unknown = (n > 0 && t.missing === n) || (!t.requests && data.series.every(d => d.start < data.coverage_start));
  const cacheRate = t.cache_input ? fmt.pct(100*t.cached_tokens/t.cache_input) : "—";
  $("local-totals").replaceChildren(
    metric("Requests",fmt.num(t.requests),fmt.num(t.running || 0)+" in flight"),
    metric("Known input",fmt.num(unknown ? null : known(t,"input")),"Reported tokens"),
    metric("Known output",fmt.num(unknown ? null : known(t,"output")),"Reported tokens"),
    metric("Cached input",t.cache_measured ? fmt.num(t.cached_tokens) : "—",cacheRate+" · "+fmt.num(t.cache_measured || 0)+" measured"));
  const notes = [t.requests ? fmt.num(t.measured)+" of "+fmt.num(n)+" terminal requests reported both counts." : "No tracked requests in this range."];
  if (t.partial || t.missing) notes.push((t.partial || 0)+" partial, "+(t.missing || 0)+" missing. Totals include known fields only.");
  if (data.gaps?.length) {
    const g = data.gaps[0];
    notes.push("Capture uncertain in "+data.gaps.length+" interval(s). Latest from "+fmt.time(g.started)+" to "+fmt.time(g.ended)+".");
  }
  if (t.invalid) notes.push(t.invalid+" requests had conflicting or invalid usage.");
  if (data.calendar_changed) notes.push("Includes earlier operations offsets. Original calendar buckets retained.");
  if (data.series.some(d=>d.start<data.coverage_start)) notes.push("Before "+fmt.time(data.coverage_start)+", only retained gateway history may be available.");
  $("local-coverage").textContent = notes.join(" ");
  $("local-state").textContent = "Updated "+fmt.time(data.as_of);
  $("local-state").className = "muted";
  $("trend-title").textContent = data.hourly ? "Tokens per hour" : "Tokens per day";
  $("usage-outcomes").textContent = Object.entries({completed:"Completed",upstream_error:"Failed",timeout:"Timeout",cancelled:"Cancelled",disconnected:"Disconnected",interrupted:"Interrupted",rejected:"Refused before dispatch",pending:"Awaiting dispatch",unknown_dispatch:"Dispatch unknown"})
    .map(([key,label])=>label+" "+fmt.num(t[key] || 0)).join(" · ");
  drawLocal();
  renderGroups(data.groups);
  drawHeatmap(data.heatmap);
}

function renderHealth(h) {
  const warnings = [];
  if (!h.available) warnings.push("Accounting store unavailable.");
  if (h.gateway_enabled===false) warnings.push("Shared listener disabled.");
  if (h.heartbeat && Date.now()/1000-h.heartbeat > 45) warnings.push("Collector heartbeat is stale.");
  if (h.losses || h.failed_writes || h.dropped_writes) warnings.push("Some writes were lost. Latest gap "+fmt.time(h.last_loss)+".");
  if (h.cursor < h.cutover) warnings.push("History import in progress.");
  if (h.unresolved) warnings.push(h.unresolved+" unresolved attempts.");
  if (h.previous_stop && h.restarted - h.previous_stop > 1) warnings.push("Capture uncertain between "+fmt.time(h.previous_stop)+" and "+fmt.time(h.restarted)+".");
  $("usage-health").className = warnings.length ? "warn-note" : "muted";
  $("usage-health").textContent = warnings.join(" ")+" Last write "+fmt.time(h.last_write)+" · "+fmt.num(h.pending_writes)+" queued. Direct engine calls may be missing.";
}

function renderServices(data) {
  const names = {decision:"Decision",tts:"Speech",embeddings:"Embeddings",ocr:"OCR",images:"Image jobs"};
  $("usage-services").className="charts";
  $("usage-services").replaceChildren(...Object.entries(data.services).map(([key,row])=>{
    const facts=el("dl",{class:"facts"});
    for (const [field,value] of Object.entries(row)) {
      if (field==="first_event") continue;
      const label=({elapsed_s:"Observed elapsed seconds",queue_s:"Queue seconds",execution_s:"Execution seconds"})[field] ||
        (field==="requests" && key==="ocr" ? "Documents" : field.replaceAll("_"," "));
      facts.append(el("div",{},el("dt",{text:label}),el("dd",{text:fmt.num(value)})));
    }
    return el("div",{class:"tile"},el("h3",{text:names[key]+(data.enabled?.[key]===false ? " · disabled" : "")}),facts,
      el("small",{class:"muted",text:row.first_event ? "First in range "+fmt.time(row.first_event) : "No retained records"}));
  }));
  $("service-window").textContent = "Retention up to "+data.retention_days+" days for services and "+data.image_retention_days+" days for image jobs. Image elapsed time includes queue and observation delay. Queue and execution sums require engine timestamps.";
}

function renderNative(rows) {
  const root = $("native-usage");
  root.replaceChildren();
  for (const [engine,r] of Object.entries(rows)) {
    if (engine==="splash") {
      root.append(el("p",{text:"Splash · "+(r.stale ? "no recent sample" : "last poll "+fmt.time(r.last_poll))+
        " · "+fmt.num(r.gap_count)+" recorded gaps · final epoch capture unavailable"}));
      continue;
    }
    const counts = row => row?.requests ? fmt.num(row.requests)+" requests · "+
      fmt.num(row.input_tokens+row.output_tokens)+" known tokens" : "No records";
    root.append(el("h3",{text:engine.toUpperCase()}),
      el("p",{text:"Tracked "+counts(r.tracked)+" / Native "+counts(r.execution)}),
      el("p",{class:"muted",text:r.last_ingest ? "Latest native ingest "+fmt.time(r.last_ingest) : "Native ingest unavailable"}));
    if (r.truncated) root.append(el("p",{class:"muted",text:"Up to 20 models shown per source. Totals include all models."}));
    const tracked = new Map(r.tracked_models.filter(m=>!m.other).map(m=>[m.name,m]));
    const native = new Map(r.models.map(m=>[m.model,m]));
    for (const model of new Set([...tracked.keys(),...native.keys()])) {
      root.append(el("div",{class:"usage-row"},el("strong",{text:model || "Unknown"}),
        el("div",{text:"Tracked · "+counts(tracked.get(model))}),
        el("div",{text:"Native · "+counts(native.get(model))})));
    }
  }
}

function reload() {
  const gen=++requestGeneration;
  sessPage=1;
  const dates=params(), query=new URLSearchParams(dates);
  const start=query.get("from"), end=query.get("to");
  $("from").value=start; $("to").value=end;
  for (const [key,value] of Object.entries(filters)) if (value) query.set(key,value);
  query.set("include_quality",String($("include-quality").checked));
  $("usage-scope").textContent = [start+" – "+end, OpsTime.label,filters.backend,sourceNames[filters.origin],filters.model].filter(Boolean).join(" · ");
  $("local-state").textContent="Refreshing · previous values may be stale";
  function panel(path,id,render) {
    api("/api/usage/local/"+path).then(data=>{ if (gen===requestGeneration) { $(id).classList.remove("error"); render(data); } })
      .catch(e=>{
        if (gen!==requestGeneration) return;
        if (id==="usage-services") $("service-window").textContent="";
        $(id).classList.add("error");
        $(id).textContent="Unavailable: "+e.message+(id==="local-state" && local ? " · stale since "+fmt.time(local.as_of) : "");
      });
  }
  panel("summary?"+query,"local-state",renderLocal);
  panel("services?"+dates,"usage-services",renderServices);
  panel("native?"+dates,"native-usage",renderNative);
  panel("health","usage-health",renderHealth);
  loadProxy();
}

document.querySelectorAll("[data-days]").forEach(b=>b.addEventListener("click",()=>{
  range={days:Number(b.dataset.days)};
  document.querySelectorAll("[data-days]").forEach(o=>o.setAttribute("aria-pressed",String(o===b)));
  reload();
}));
$("custom-range").addEventListener("submit",e=>{
  e.preventDefault();
  range={from:$("from").value,to:$("to").value};
  filters.backend=$("usage-backend").value;
  filters.origin=$("usage-origin").value;
  filters.model=$("usage-model").value.trim();
  document.querySelectorAll("[data-days]").forEach(o=>o.setAttribute("aria-pressed","false"));
  reload();
});
$("local-refresh").addEventListener("click",reload);
$("include-quality").addEventListener("change",reload);
$("clear-usage").addEventListener("click",()=>{
  $("custom-range").reset();
  filters.backend=filters.origin=filters.model="";
  $("include-quality").checked=true;
  document.querySelector('[data-days="30"]').click();
});
window.addEventListener("resize",drawLocal);
reload();
