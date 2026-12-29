"use strict";
const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const paths = {
  search: "M17 17l5 5 M19 10.5a8.5 8.5 0 1 1-17 0 8.5 8.5 0 1 1 17 0",
  bookmark: "M6 3h12v18l-6-4-6 4z",
  send: "M3 10 21 3 14 21l-3-8-8-3ZM11 13 21 3",
  building: "M3 9h18L12 3 3 9Zm2 3v6m5-6v6m4-6v6m5-6v6M2 21h20",
  enter: "M20 5v10H4m5-5-5 5 5 5",
  filter: "M4 7h5m4 0h7M4 17h10m4 0h2M9 4v6m6 4v6",
  import: "M12 3v12M7 10l5 5 5-5m-14 5v5h18v-5",
  export: "M12 15V3M7 8l5-5 5 5M3 15v5h18v-5",
  copy: "M8 8h12v13H8zM4 16V3h11",
  info: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.5",
  close: "m6 6 12 12M18 6 6 18",
  book: "M12 6Q6 3 2 5v14q4-2 10 1 6-3 10-1V5q-4-2-10 1v14",
  file: "M5 3h9l5 5v13H5ZM14 3v6h5M8 13h8m-8 4h6",
  arrow: "M7 17 18 6M8 6h10v10",
  back: "M20 12H4l6-6m-6 6 6 6",
  check: "m4 13 5 5 11-12",
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2",
  refresh: "M20 10a8 8 0 0 0-14-4L3 9m0-6v6h6m-5 5a8 8 0 0 0 14 4l3-3m0 6v-6h-6",
  wifi: "M2 8a16 16 0 0 1 20 0M5 12a11 11 0 0 1 14 0M8.5 16a5.7 5.7 0 0 1 7 0M12 20h.1",
  plus: "M5 12h14M12 5v14",
  globe: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM3 12h18M12 3c-5 5-5 13 0 18 5-5 5-13 0-18Z",
  edit: "m15 5 4 4M4 20l4-1L21 6l-3-3L5 16z",
};
const svg = (name) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const icon = (name) => `<i>${svg(name)}</i>`;
document.querySelectorAll("[data-icon]").forEach((el) => (el.innerHTML = svg(el.dataset.icon)));
const sourceNames = {
  snapshot: "Zotero 备份",
  zotero: "Zotero",
  crossref: "Crossref",
  openalex: "OpenAlex",
  europepmc: "Europe PMC",
  scholar: "Google Scholar 导入",
  cnki: "知网导入",
  wanfang: "万方导入",
  import: "题录导入",
  citations: "施引文献",
  references: "参考文献",
};
const statusNames = {
  ok: "成功",
  partial: "部分有效",
  rate_limited: "请求限流",
  unavailable: "暂不可用",
  empty: "无结果",
  access_denied: "需核实权限",
  timeout: "超时",
  network_error: "连接失败",
  no_coverage: "无覆盖",
  not_found: "未找到",
  no_usable_records: "无有效记录",
  worker_error: "查询失败",
  bad_response: "响应异常",
  missing_dependency: "缺少组件",
};
const flagNames = {
  check_preprint: "核对预印本",
  check_versions: "同名版本",
  author_name_match: "作者同名",
  check_dates: "年份不一",
  check_title_conflict: "核对题名",
  no_doi: "缺 DOI",
  check_metadata_match: "核对元数据",
};
const stageNames = { all: "全部", later: "待读", reading: "在读", done: "已读" };
const boardStages = {
  全部: "全部",
  "Pending Submit": "待投稿",
  Submit: "已投稿",
  "Under Review": "审稿中",
  Revise: "修回",
};
const isSmall = () => window.matchMedia("(max-width:780px)").matches;
const oldId = (w) => w.doi || [w.title, w.authors?.[0], w.years?.[0]].join("|");
const badge = (s, c = "") => `<span class="badge ${c}">${esc(s)}</span>`;
const btn = (act, s, cls = "") => `<button data-act="${act}" class="${cls}">${s}</button>`;
const safeURL = (url) => {
  try {
    const a = new URL(url);
    return ["http:", "https:"].includes(a.protocol) && !a.username && !a.password ? a.href : "";
  } catch {
    return "";
  }
};
const link = (url, label, cls = "button") =>
  safeURL(url)
    ? `<a class="${cls}" target="_blank" rel="noopener noreferrer" href="${esc(safeURL(url))}">${esc(label)}</a>`
    : "";
const pdf = (w) => w?.sources.find((x) => x.attachment);
const zr = (w) => w?.sources.find((x) => x.source === "snapshot");
const years = (w) => w.years?.join(" / ") || "";
const venue = (w) => [w.journal, years(w)].filter(Boolean).join(" · ");
let tab = "find",
  sheet = "all",
  progress = "全部",
  saved = [],
  boardData,
  report = null,
  records = [],
  chosen = null,
  detail = "summary",
  page = 1,
  request = 0,
  draft = null;
let pulse,
  displayId = 0;
function toast(msg) {
  $("toast").textContent = msg;
  $("toast").hidden = false;
  clearTimeout(pulse);
  pulse = setTimeout(() => ($("toast").hidden = true), 3800);
}
function dialog(title, html) {
  $("topic").textContent = title;
  $("dialog-body").innerHTML = html;
  if (!$("modal").open) $("modal").showModal();
}
let settings = {};
function hostEvent(type) {
  if (settings.parent && window.parent !== window) window.parent.postMessage({ type }, settings.parent);
}
function wakeHost() {
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    const done = (ok) => {
      clearTimeout(timer);
      channel.port1.close();
      resolve(ok);
    };
    const timer = setTimeout(() => done(false), 6000);
    channel.port1.onmessage = (event) => done(event.data === true);
    window.parent.postMessage({ type: "literature-wake" }, settings.parent, [channel.port2]);
  });
}
async function api(action, data = {}, retry = true) {
  let r;
  try {
    r = await fetch("/api/" + action, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch {
    if (retry && settings.parent && window.parent !== window && (await wakeHost())) {
      if (action === "access" && data.op && !["list", "revision"].includes(data.op))
        throw Error("服务已恢复，请核对并重新操作。");
      if (action === "journal" || (action === "shelf" && data.op && data.op !== "list"))
        throw Error("服务已恢复，请检查并再次确认保存或移除。");
      return api(action, data, false);
    }
    throw Error("工作台已休眠或连接中断，请重新打开本机启动器。");
  }
  const payload = await r.json();
  if (!r.ok) throw Error(payload.error || "请求未完成");
  return payload;
}
const copy = async (text) => {
  if (text) {
    await navigator.clipboard.writeText(text);
    toast("已复制");
  } else toast("请先输入检索词");
};
const savedFor = (w) => saved.find((x) => oldId(x.work) === oldId(w));
function links() {
  const q = encodeURIComponent($("q").value.trim());
  $("scholar").href = "https://scholar.google.com/scholar?hl=zh-CN&q=" + q;
  $("cnki").href = "https://kns.cnki.net/kns8s/search";
  $("wanfang").href = "https://s.wanfangdata.com.cn/paper?q=" + q;
  $("providers").disabled = $("epmc").disabled = $("mode").value === "local";
  $("notice").hidden = $("providers").disabled;
}
function showReport() {
  const rows = Object.entries(report?.sources || {})
    .map(
      ([k, s]) =>
        `<div class="source-row"><div class="row"><b>${esc(sourceNames[k])}</b>${badge(statusNames[s.status] || "异常", s.status === "ok" ? "green" : "warn")}</div><p>${s.count} 条 ${s.seconds !== undefined ? " · " + s.seconds.toFixed(2) + " 秒" : ""} ${s.as_of ? " · 备份 " + esc(s.as_of) : ""}</p><p>${esc(s.query || report.query)}${s.retrieved_utc ? " · " + esc(new Date(s.retrieved_utc).toLocaleString()) : ""}</p></div>`,
    )
    .join("");
  dialog(
    "检索来源",
    `<p>列表更新时间　${esc(new Date(report.retrieved_utc).toLocaleString())}</p>${rows}<p>本机语义匹配仅用于筛选。在官网打开的结果需导入后才会计入列表。</p>`,
  );
}
function searchResults(r) {
  report = r;
  chosen = null;
  detail = "summary";
  draft = null;
  $("scope").innerHTML =
    `<option value="">全部来源</option><option value="pdf">有本机 PDF</option>` +
    Object.keys(r.sources)
      .map((k) => `<option value="${k}">${esc(sourceNames[k])}</option>`)
      .join("");
  paintList();
}
async function runSearch(ev) {
  ev.preventDefault();
  const q = $("q").value.trim();
  if (!q) return;
  if (!canLeave()) return;
  const mode = $("mode").value;
  const sources = mode === "online" ? [] : ["snapshot"];
  if (mode !== "local") {
    const remote = [...document.querySelectorAll('input[name="source"]:checked')].map((el) => el.value);
    if (!remote.length) {
      toast("请选择一个公开数据库");
      return;
    }
    sources.push(...remote);
  }
  const id = ++request;
  $("search").disabled = true;
  $("search").textContent = "检索中";
  $("results").innerHTML =
    `<div class="empty loading">正在查询 ${sources.map((s) => sourceNames[s]).join("、")}…</div>`;
  $("stats").textContent = "";
  $("view").hidden = true;
  $("view").classList.remove("show");
  try {
    const r = await api("search", { q, sources, limit: +$("limit").value, epmc: $("epmc").value });
    if (id === request) searchResults(r);
  } catch (e) {
    if (id === request) {
      toast(e.message);
      paintList();
    }
  } finally {
    if (id === request) {
      $("search").disabled = false;
      $("search").innerHTML = "检索 " + icon("enter");
    }
  }
}
function paintList() {
  $("count").textContent = saved.length || "";
  if (tab === "board") return;
  const isFind = tab === "find",
    filter = $("scope").value;
  $("scope").hidden = $("report").hidden = !isFind || !report;
  if (isFind) {
    records = (report?.results || []).filter((w) =>
      filter === "pdf" ? pdf(w) : !filter || w.sources.some((x) => x.source === filter),
    );
    $("stats").innerHTML = Object.entries(report?.sources || {})
      .map(([key, x]) => {
        const ok = x.status === "ok" || x.status === "partial";
        const method =
          { tfidf_lsa: " · 语义匹配", tfidf: " · 词频匹配", keywords: " · 关键词", doi: " · DOI" }[
            x.method
          ] || "";
        return `<span class="${ok ? "" : "warn"}">${esc(sourceNames[key])} ${ok ? x.count : ""}${x.status === "ok" ? "" : " " + esc(statusNames[x.status] || "异常")}${method}</span>`;
      })
      .join("");
  } else {
    $("stages").innerHTML = Object.entries(stageNames)
      .map(
        ([k, v]) =>
          `<button data-stage="${k}" class="${k === sheet ? "on" : ""}">${v} ${saved.filter((x) => k === "all" || x.status === k).length}</button>`,
      )
      .join("");
    const q = $("filter").value.trim().toLowerCase();
    records = saved
      .filter(
        (x) =>
          (sheet === "all" || x.status === sheet) &&
          [x.work.title, ...x.work.authors, x.note, x.work.doi].join(" ").toLowerCase().includes(q),
      )
      .map((x) => x.work);
    $("stats").textContent = "保存在这台电脑上，多个浏览器共用。";
  }
  $("heading").innerHTML = `${isFind ? "检索结果" : stageNames[sheet]}<small>${records.length} 篇</small>`;
  chosen = records.find((x) => chosen && oldId(x) === oldId(chosen)) || records[0] || null;
  $("view").hidden = !chosen;
  listRows();
  drawView(false);
}
function listRows() {
  if (tab === "find" && !report) {
    $("heading").textContent = "开始检索";
    $("results").innerHTML = `<div class="examples">
      <button data-sample="urban green space and health">${icon("search")}<b>主题检索</b><span>urban green space and health</span></button>
      <button data-sample="10.1073/pnas.0906974107">${icon("book")}<b>核对 DOI</b><span>10.1073/pnas.0906974107</span></button>
      <button data-act="import">${icon("import")}<b>导入题录</b><span>粘贴或选择 RIS、BibTeX 文件</span></button>
    </div><p class="example-help">点选示例可填入检索框。确认检索范围后，点击「检索」。</p>`;
    return;
  }
  $("results").innerHTML =
    records
      .map((w, i) => {
        const kept = savedFor(w),
          a = w.authors.slice(0, 3).join(", ") + (w.author_count > 3 ? " et al." : "");
        const badges = [...new Set(w.sources.map((x) => sourceNames[x.source]))]
          .map((x) => badge(x))
          .join("");
        return `<article class="entry ${chosen === w ? "active" : ""}"><span class="num">${String(i + 1).padStart(2, "0")}</span>
      <div class="pick"><button data-pick="${i}">${esc(w.title)}</button>
      <div class="meta"><span class="authors">${esc(a)}</span><span>${esc(venue(w))}</span></div>
      <div class="badges">${kept ? badge(stageNames[kept.status], "blue") : ""}${pdf(w) ? badge("本机 PDF", "green") : ""}${badges}
      ${w.flags
        .filter((f) => f !== "no_doi")
        .map((f) => badge(flagNames[f], "warn"))
        .join("")}</div></div>
      <button class="plain ${kept ? "marked" : ""}" data-star="${i}" title="${kept ? "查看收藏笔记" : "加入待读"}" aria-label="${kept ? "查看收藏笔记" : "加入待读"}">${icon("bookmark")}</button></article>`;
      })
      .join("") ||
    `<div class="empty"><b>${tab === "find" ? "当前范围没有匹配记录" : "暂时没有匹配的收藏"}</b>${tab === "find" ? "检查上方来源状态，尝试缩短检索词或切换到联合检索。" : "在检索结果中点书签，收进你的阅读列表。"}</div>`;
}

function canLeave() {
  if (!draft || !$("note") || ($("note").value === draft.note && $("stage").value === draft.status))
    return true;
  return confirm("笔记尚未保存，确定放弃修改？");
}
function localLink(w) {
  const ref = pdf(w) || zr(w);
  if (!ref) return "";
  const key = ref.attachment || ref.record_id;
  if (!/^[A-Z0-9]{8}$/.test(key)) return "";
  return `<a class="button" href="zotero://${ref.attachment ? "open-pdf" : "select"}/library/items/${key}">Zotero ↗</a>`;
}
function drawView(mobile) {
  const w = chosen,
    box = $("view"),
    id = ++displayId;
  accessCenter.lookupPaper(w);
  refreshAccess();
  if (!w) {
    box.classList.remove("show");
    box.innerHTML = "";
    return;
  }
  if (mobile) box.classList.add("show");
  if (isSmall() && !box.classList.contains("show")) return;
  const savedRow = savedFor(w);
  box.innerHTML = `<div class="row"><button data-act="back" class="mobile plain">${icon("back")}返回列表</button>
    <small>文献详情　${records.indexOf(w) + 1} / ${records.length}</small>
    <button class="plain ${savedRow ? "marked" : ""}" data-act="keep">${icon("bookmark")}${savedRow ? "已收藏" : "收藏"}</button></div>
    <h2>${esc(w.title)}</h2><p class="caption">${esc(w.authors.join(", "))}</p>
    <p class="caption venue">${esc(venue(w))}</p><div class="doi">${w.doi ? link(w.url, w.doi, "") + `<button title="复制 DOI" class="plain" data-act="copydoi">${icon("copy")}</button>` : "缺少 DOI，引用前请核实"}</div>
    <div class="actions">${pdf(w) ? btn("read", icon("book") + " 读原文", "primary") : link(w.url, "出版页 ↗", "button primary") || btn("access", "查找原文", "primary")}
      ${pdf(w) ? localLink(w) : link(w.oa_url, "开放链接 ↗")}
      ${btn("access", icon("building") + " 访问")}</div>
    <div class="tabs">${[
      ["summary", "概览"],
      ["read", "原文"],
      ["graph", "引文"],
      ["note", "笔记"],
    ]
      .map(([k, v]) => `<button data-panel="${k}" class="${detail === k ? "on" : ""}">${v}</button>`)
      .join("")}</div>
    <div class="detail" id="detail"></div>`;
  box.scrollTop = 0;
  const d = $("detail");
  draft = null;
  if (detail === "note") {
    draft = { note: savedRow?.note || "", status: savedRow?.status || "later" };
    d.innerHTML = `<label class="note">阅读进度<select id="stage">${Object.entries(stageNames)
      .filter(([k]) => k !== "all")
      .map(([k, v]) => `<option value="${k}" ${draft.status === k ? "selected" : ""}>${v}</option>`)
      .join("")}</select></label>
        <label class="note">我的笔记<textarea id="note" maxlength="10000" placeholder="记录研究对象、可借鉴的方法和原文页码…">${esc(draft.note)}</textarea></label>
        <div class="actions">${btn("save", "保存到阅读收藏", "primary")}${savedRow ? btn("remove", "移除收藏", "danger") : ""}</div>
        <small>仅在本机保存。移除收藏不会删除 Zotero 中的条目。</small>`;
  } else if (detail === "graph") {
    d.innerHTML = w.doi
      ? `<p>基于 DOI 查询公开引文图谱，每个方向最多显示 12 条。核对引用含义需要阅读正文。</p>
      <div class="actions">${btn("citations", "谁引用了它") + btn("references", "它引用了谁")}</div><div id="graph"></div>`
      : `<p>这条题录没有 DOI。请先在出版页核对标识符。</p>`;
  } else if (detail === "read") {
    const a = accessState(w);
    d.innerHTML = `<div class="actions">${link(w.url, "出版页 ↗")}${link(w.oa_url, "开放链接 ↗")}${!pdf(w) ? localLink(w) : ""}${btn("access", "机构访问")}</div><p id="read-status">${esc(a)}</p>`;
    if (!pdf(w)) {
      d.innerHTML += "<p>未定位到本机 PDF。可从出版页或学校入口核实全文权限。</p>";
      return;
    }
    d.innerHTML += `<div id="pagebox"></div>`;
    readPage(id);
  } else {
    const abs = zr(w) ? `<div id="abstract" class="abstract"><p>正在读取本机题录…</p></div>` : "";
    d.innerHTML =
      abs +
      `<h3>题录来源</h3>${w.sources
        .map(
          (
            x,
          ) => `<div class="source-row"><div class="row"><span>${esc(sourceNames[x.source])} · 第 ${x.rank} 位</span>
       <small>${esc([x.year, x.kind, x.missing_doi ? "缺 DOI" : ""].filter(Boolean).join(" · "))}</small></div>
       ${x.title ? `<p>${esc(x.title)}</p>` : ""}</div>`,
        )
        .join("")}
       <div class="badges">${w.flags.map((k) => badge(flagNames[k], "warn")).join("")}</div>
       <h3>全文与核验</h3><p>${pdf(w) ? "已找到本机附件，可按 PDF 页序读取。" : "当前只取得题录，正文可读性待核实。"}</p>
       <div class="actions">${btn("prompt", "复制 Codex 核验指令")}</div>`;
    if (zr(w))
      api("detail", { key: zr(w).record_id })
        .then((row) => {
          if (id !== displayId) return;
          $("abstract").innerHTML = row.abstract ? `<h3>馆藏摘要</h3><p>${esc(row.abstract)}</p>` : "";
        })
        .catch(() => {
          if (id === displayId) $("abstract").textContent = "备份中未读到该条目。";
        });
  }
}
async function readPage(id) {
  const wrap = $("pagebox"),
    w = chosen,
    seq = page;
  if (!wrap || !pdf(w)) return;
  wrap.innerHTML = '<div class="empty loading">正在提取 PDF 文本…</div>';
  try {
    const r = await api("page", { key: pdf(w).record_id, page: seq });
    if (id !== displayId || page !== seq) return;
    wrap.innerHTML = `<div class="actions"><button data-act="prev" ${r.page <= 1 ? "disabled" : ""}>上一页</button>
      <label>PDF <input id="page" type="number" value="${r.page}" min="1" max="${r.total}" aria-label="PDF 页序"> / ${r.total}</label>
      <button data-act="next" ${r.page >= r.total ? "disabled" : ""}>下一页</button></div>
      <div class="reader">${esc(r.text.trim() || "本页没有可提取的文字，请用 Zotero 查看原版。")}</div>
      <small>按附件页序显示文本层，${r.truncated ? "已截短。" : ""}图表、公式与排版请核对原件。</small>`;
  } catch (e) {
    wrap.textContent = e.message;
  }
}
async function graph(action) {
  const area = $("graph"),
    w = chosen;
  area.innerHTML = '<p class="loading">正在查询公开引文图谱…</p>';
  const num = ++displayId;
  try {
    let r = await api(action, { q: w.doi, limit: 12 });
    if (num !== displayId) return;
    let s = r.sources[action];
    const heading =
      s.available == null
        ? statusNames[s.status] || "未取得结果"
        : `共 ${s.available} 条 · 显示 ${r.total} 条`;
    area.innerHTML =
      `<h3>${sourceNames[action]}</h3><p>${esc(s.database || "公开图谱")} · ${esc(heading)} · ${esc(r.retrieved_utc.slice(0, 10))}</p>
      <p>${esc(s.previous || "")}</p>` +
      r.results
        .map(
          (x) => `<div class="citation">${link(x.url, x.title, "") || `<b>${esc(x.title)}</b>`}
        <small>${esc([x.authors.slice(0, 2).join(", "), venue(x)].filter(Boolean).join(" · "))}</small></div>`,
        )
        .join("");
  } catch (e) {
    area.textContent = e.message;
  }
}
async function saveEntry(work, status = "later", note = "") {
  saved = await api("shelf", { op: "save", work, status, note });
  $("count").textContent = saved.length;
  if (tab === "saved") paintList();
  else {
    listRows();
    if (chosen === work) drawView(false);
  }
  toast("已保存到本机");
}
const originKey = "qian-literature-access";
let networkFlag = false,
  networkRevision = 0;
function refreshAccess() {
  const w = tab === "board" ? null : chosen;
  const message = accessState(w);
  $("net").textContent = !w ? "" : message.startsWith("本人确认") ? "已记录" : message.startsWith("Chrome") ? "最近检测" : "查访问";
  for (const id of ["read-status", "access-status"]) if ($(id)) $(id).textContent = message;
}
function invalidate() {
  sessionStorage.removeItem(originKey);
  networkFlag = true;
  refreshAccess();
}
function accessState(w) {
  if (!navigator.onLine) return "浏览器离线，本机附件仍可使用。";
  if (!w) return "请先选择一篇论文。";
  const e = JSON.parse(sessionStorage.getItem(originKey) || "{}")[oldId(w)];
  if (e && e.revision !== networkRevision) return "网络发生变化，请重新核对这篇论文。";
  const auto = accessCenter.paperStatus(w,e);
  if (auto) return auto;
  if (!e) return networkFlag ? "网络发生变化，请重新核对这篇论文。" : "本浏览器尚无有效的全文确认。";
  return "本人确认 · " + e.value + " · " + new Date(e.at).toLocaleString("zh-CN");
}
function access() {
  const w = tab === "board" ? null : chosen;
  dialog(
    "机构访问",
    `<h3>${esc(settings.institution || "图书馆与出版商")}</h3><p>使用当前浏览器的正常登录状态。需要校外认证时，可从学校入口进入数据库，再按 DOI 或题名查找。</p>
    <div class="actions">${link(settings.campus, "校外访问 ↗", "button primary")}${link(settings.vpn, "WebVPN ↗")}${link(settings.library, "图书馆 ↗")}</div>
    ${
      w
        ? `<h3>${esc(w.title)}</h3><div class="actions">${link(w.url, "出版页 ↗")}${link(w.oa_url, "开放链接 ↗")}${btn("copydoi", w.doi ? "复制 DOI" : "复制题名")}</div>
    <p id="access-status">${esc(accessState(w))}</p><div class="actions">${["可读全文", "要求登录", "无权限"].map((x) => `<button data-confirm="${x}">${x}</button>`).join("")}</div>`
        : ""
    }
    <div id="browser-picker"></div>
    <p>手动记录仅保留在本标签页。Chrome 自动检测仅匹配同一 DOI，开放获取不能证明订阅权限。同类网络切换后可点“我已切网”。</p>
    <div class="actions">${btn("manage", "账号与访问")}${btn("reset", "我已切网，重新核实")}</div>`,
  );
  accessCenter.lookupPaper(w);
  accessCenter.picker(w?.doi ? { kind: "doi", doi: w.doi } : null);
}

function showImport() {
  dialog(
    "导入官网题录",
    `<p>在 Google Scholar 使用“引用 → BibTeX”，或从知网、万方、Zotero 导出 RIS 或 BibTeX。文件只在本机解析，不会自动收藏或改写 Zotero。</p>
   <label>题录来源<select id="origine"><option value="import">其他 / Zotero</option><option value="scholar">Google Scholar</option><option value="cnki">中国知网</option><option value="wanfang">万方</option></select></label>
   <label>选择文件<input type="file" id="file" accept=".ris,.bib,.bibtex,.txt"></label>
   <label class="note">或直接粘贴题录<textarea id="pasted" placeholder="@article{…} 或 TY  - JOUR"></textarea></label>
   <label><input type="checkbox" id="join" ${report?.results.length ? "checked" : "disabled"}>与当前结果合并，保留各来源</label>
   <p id="import-error">单次最多 200 条，建议使用 UTF-8。</p>
   <div class="actions">${btn("parse", "查看导入结果", "primary")}</div>`,
  );
}
async function parseFile() {
  try {
    const f = $("file").files[0];
    if (f?.size > 1900000) throw Error("请将文件分成小于 1.9 MB 的批次。");
    const content = (f ? await f.text() : $("pasted").value).trim();
    const batches = $("join").checked ? report?.batches : null;
    const r = await api("import", {
      content,
      format: content.startsWith("@") ? "bib" : "ris",
      source: $("origine").value,
      batches,
    });
    request++;
    $("search").disabled = false;
    $("search").innerHTML = "检索 " + icon("enter");
    $("modal").close();
    searchResults(r);
  } catch (e) {
    $("import-error").textContent = e.message;
  }
}
async function showBoard() {
  const root = $("board");
  root.innerHTML = '<div class="empty loading">正在读取投稿进度…</div>';
  try {
    boardData = await api("board");
    progress = "全部";
    root.innerHTML = `<div class="row"><h1>投稿进度</h1><div class="tools">${btn("refresh", "刷新") + link(boardData.url, "在研究看板更新 ↗")}</div></div>
      <div class="caption">来自${boardData.url ? " QIAN 研究进度看板" : "本机投稿清单"} · 只读　${esc(new Date().toLocaleTimeString())} 读取</div>
      <div class="row toolbar"><div id="bstages"></div><input type="search" aria-label="筛选投稿" placeholder="筛选题名或期刊" id="bq"></div>
      <div id="papers"></div>`;
    if (boardData.status === "offline") {
      $("papers").innerHTML = '<div class="empty">正式看板未运行，请打开 QIAN 看板后刷新。</div>';
      return;
    }
    $("bq").oninput = boardRows;
    boardRows();
  } catch (e) {
    root.innerHTML = `<div class="empty">${esc(e.message)}</div>${btn("refresh", "重新核对")}`;
  }
}
function boardRows() {
  const all = boardData.items,
    q = $("bq").value.trim().toLowerCase();
  $("bstages").innerHTML = Object.entries(boardStages)
    .map(
      ([key, label]) =>
        `<button class="${key === progress ? "on" : ""}" data-status="${key}">${label} ${all.filter((r) => key === "全部" || r.status === key).length}</button>`,
    )
    .join("");
  const rows = all.filter(
    (x) =>
      (progress === "全部" || x.status === progress) &&
      [x.title, x.chineseTitle, x.venue].join(" ").toLowerCase().includes(q),
  );
  $("papers").innerHTML =
    rows
      .map((r) => {
        const url = r.journal_url;
        return `<div class="board-row"><div>${badge(boardStages[r.status], r.status === "Under Review" ? "green" : r.status === "Pending Submit" ? "" : "blue")}</div>
      <div><b>${esc(r.title || r.chineseTitle)}</b><p class="caption">${esc([r.venue, r.day ? "待投稿确认 " + r.day : "", r.dueDate ? "目标日期 " + r.dueDate : ""].filter(Boolean).join(" · "))}</p></div>
      <div>${link(url, "期刊入口 ↗")}${url ? `<button data-journal-browser="${all.indexOf(r)}">选浏览器</button>` : ""}<button data-bind="${all.indexOf(r)}">${url ? "更改入口" : "绑定期刊"}</button>${link(r.link, "看板 ↗")}</div></div>`;
      })
      .join("") || '<div class="empty">当前筛选没有记录。</div>';
}
function bindJournal(i) {
  const r = boardData.items[i];
  dialog(
    "绑定期刊投稿入口",
    `<p>${esc(r.title || r.chineseTitle)}</p>
    <p>只保存官方公开入口，避免粘贴带临时参数的个人跟踪链接。同一台电脑上的浏览器共用，原稿件记录保持不变。</p>
    <div class="actions">${link("https://authors.wiley.com/", "Wiley Authors ↗")}${link("https://www.elsevier.com/en-gb/researcher/author/login-to-editorial-manager", "Editorial Manager ↗")}</div>
    <label>公开网址<input type="url" id="journal" placeholder="https://…" value="${esc(r.journal_url || "")}"></label>
    <p id="journal-error"></p><div class="actions"><button class="primary" data-attach="${i}">保存入口</button><button data-detach="${i}">解除绑定</button></div>`,
  );
}
let lastPaper = {};
function switchTab(name) {
  if (!canLeave()) return;
  if (tab === "find" || tab === "saved") lastPaper[tab] = chosen;
  tab = name;
  request++;
  displayId++;
  draft = null;
  $("search").disabled = false;
  $("search").innerHTML = "检索 " + icon("enter");
  document.querySelectorAll("[data-tab]").forEach((el) => el.classList.toggle("on", el.dataset.tab === tab));
  $("find").hidden = tab !== "find";
  $("work").hidden = tab === "board" || tab === "access";
  $("accounts").hidden = tab !== "access";
  if (tab === "access" || location.hash === "#access")
    history.replaceState(null, "", tab === "access" ? "#access" : location.pathname);
  $("shelf").hidden = tab !== "saved";
  $("board").hidden = tab !== "board";
  $("view").classList.remove("show");
  detail = "summary";
  chosen = lastPaper[tab] || null;
  if (tab === "access") {
    refreshAccess();
    accessCenter.reload();
  } else if (tab === "board") {
    refreshAccess();
    showBoard();
  } else paintList();
}
async function click(el) {
  const data = el.dataset,
    act = data.act;
  if (data.sample) {
    $("q").value = data.sample;
    links();
    $("q").focus();
    return;
  }
  if (data.tab) return switchTab(data.tab);
  if (data.stage && canLeave()) {
    sheet = data.stage;
    paintList();
    return;
  }
  if (data.status) {
    progress = data.status;
    boardRows();
    return;
  }
  if (data.journalBrowser != null) {
    const row = boardData.items[+data.journalBrowser];
    dialog(
      "打开投稿入口",
      `<p>${esc(row.venue || row.title)}</p><div class="actions">${link(row.journal_url, "当前浏览器 ↗")}</div><div id="browser-picker"></div>`,
    );
    return accessCenter.picker({ kind: "journal", journal: String(row.id) });
  }
  if (data.bind != null) return bindJournal(+data.bind);
  if (data.attach != null || data.detach != null) {
    const r = boardData.items[+(data.attach ?? data.detach)];
    if (data.attach != null) {
      const url = safeURL($("journal").value.trim());
      if (!url.startsWith("https://") || /[?#]/.test(url) || !new URL(url).hostname.includes(".")) {
        $("journal-error").textContent = "请用不含查询参数和片段的 HTTPS 公开入口。";
        return;
      }
      try {
        r.journal_url = (await api("journal", { id: String(r.id), url })).journal_url;
      } catch (e) {
        $("journal-error").textContent = e.message;
        return;
      }
    } else r.journal_url = (await api("journal", { id: String(r.id), url: "" })).journal_url;
    $("modal").close();
    boardRows();
    return;
  }
  if (data.confirm) {
    const state = JSON.parse(sessionStorage.getItem(originKey) || "{}");
    state[oldId(chosen)] = { at: Date.now(), value: data.confirm, revision: networkRevision };
    sessionStorage.setItem(originKey, JSON.stringify(state));
    networkFlag = false;
    refreshAccess();
    return;
  }
  if (data.pick != null || data.star != null || data.panel || act === "keep" || act === "read") {
    if (!canLeave()) return;
    const row = records[+(data.pick ?? data.star)] || chosen;
    if (!row) return;
    const starred = data.star != null || act === "keep";
    if (starred && !savedFor(row)) {
      await saveEntry(row);
      return;
    }
    chosen = row;
    page = 1;
    detail = starred ? "note" : data.panel || (act === "read" ? "read" : "summary");
    listRows();
    drawView(true);
    return;
  }
  switch (act) {
    case "options":
      $("options").hidden = !$("options").hidden;
      el.setAttribute("aria-expanded", String(!$("options").hidden));
      break;
    case "copyq":
      await copy($("q").value);
      break;
    case "copydoi":
      await copy(chosen.doi || chosen.title);
      if ($("modal").open) $("access-status").textContent = "已复制";
      break;
    case "back":
      if (canLeave()) {
        $("view").classList.remove("show");
        draft = null;
        detail = "summary";
        $("view").innerHTML = "";
      }
      break;
    case "report":
      showReport();
      break;
    case "access":
      access();
      break;
    case "dismiss":
      $("modal").close();
      break;
    case "manage":
      $("modal").close();
      if (tab !== "access") switchTab("access");
      break;
    case "reset":
      $("modal").close();
      await accessCenter.reset();
      break;
    case "import":
      if (canLeave()) showImport();
      break;
    case "parse":
      await parseFile();
      break;
    case "prompt":
      await copy(
        "$qian-literature 请核对《" +
          chosen.title +
          "》" +
          (chosen.doi ? "（" + chosen.doi + "）" : "") +
          "，先查我的 Zotero，核读原文并给出章节或 PDF 页序，区分研究方法和实际结论。",
      );
      break;
    case "prev":
    case "next":
      page += act === "next" ? 1 : -1;
      await readPage(displayId);
      break;
    case "citations":
    case "references":
      await graph(act);
      break;
    case "save":
      await saveEntry(chosen, $("stage").value, $("note").value);
      break;
    case "remove": {
      if (!confirm("从阅读收藏移除本文及笔记？Zotero 将保持原状。")) return;
      saved = await api("shelf", { op: "remove", id: savedFor(chosen).id });
      draft = null;
      detail = "summary";
      paintList();
      break;
    }
    case "refresh":
      await showBoard();
      break;
    case "export": {
      if (!saved.length) {
        toast("还没有收藏");
        return;
      }
      const x = await api("export"),
        url = URL.createObjectURL(new Blob([x.ris], { type: "application/x-research-info-systems" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "QIAN-reading.ris";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      break;
    }
    case "help":
      dialog(
        "文献工作台",
        `<p>输入主题或 DOI。有本机 Zotero 备份时可离线检索。切换“联合检索”可继续查公开数据库。官网导出的题录可以并入当前结果或单独查看，收藏后可以跨次阅读。</p><p>点击书签加入待读，在“笔记”中更新进度。引文关系需要联网，原文阅读优先使用本机附件。题名同名、预印本和年份差异均需复核。</p><p>在“账号与访问”中选择平台和浏览器。装好本地扩展后，Chrome 访问 ScienceDirect 时会自动更新。其他平台可以手动补充。切网后刷新出版页，个人登录、机构识别和单篇访问分别判断。</p><p>在 Codex 里可使用 $qian-literature 补查实时馆藏与验证引用。工作台空闲 30 分钟后休眠，重新打开启动器即可恢复。</p>`,
      );
      break;
  }
}
$("form").onsubmit = runSearch;
$("q").oninput = links;
$("mode").onchange = links;
$("scope").onchange = () => {
  if (canLeave()) paintList();
};
$("filter").oninput = () => {
  if (canLeave()) paintList();
};
window.matchMedia("(max-width:780px)").addEventListener("change", (e) => {
  if (!e.matches && tab !== "board" && tab !== "access" && !draft) drawView(false);
});
document.addEventListener("click", (ev) => {
  const el = ev.target.closest("button");
  if (el && !el.disabled) click(el).catch((e) => toast(e.message));
});
document.addEventListener("change", (ev) => {
  if (ev.target.id === "page" && ev.target.value && ev.target.checkValidity()) {
    page = Number(ev.target.value);
    readPage(displayId);
  }
});
accessCenter.init();
window.addEventListener("beforeunload", (e) => {
  if (draft && $("note") && ($("note").value !== draft.note || $("stage").value !== draft.status)) {
    e.preventDefault();
    e.returnValue = "";
  }
});
async function init() {
  links();
  try {
    const about = await api("about");
    settings = about.settings;
    networkRevision = Math.max(about.revision, networkRevision);
    document.querySelector('[data-tab="board"]').hidden = !about.board;
    if (!about.snapshot) {
      $("mode").value = "online";
      links();
    }
    hostEvent("literature-ready");
    const rows = await api("shelf");
    saved = rows;
    $("date").textContent = about.snapshot
      ? "Zotero 备份 · " + about.snapshot.replace("T", " ")
      : "未找到 Zotero 备份，可选公开检索";
    if (about.snapshot && settings.example) $("q").value = settings.example;
    if (location.hash === "#access") {
      $("count").textContent = saved.length;
      links();
      switchTab("access");
    } else if (about.snapshot && settings.example) {
      links();
      $("form").requestSubmit();
    } else {
      paintList();
    }
  } catch (e) {
    toast(e.message);
  }
}
init();
