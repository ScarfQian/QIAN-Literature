"use strict";
// Keep automatic observations separate from user notes. A launch is never a login signal.
const accessCenter = (() => {
  const groups = {
    all: "全部",
    school: "学校",
    publisher: "出版平台",
    database: "数据库",
    author: "投稿",
    custom: "我的网站",
  };
  const fields = {
    account: { "": "未确认", in: "已登录", login: "需登录" },
    rights: { "": "未确认", allowed: "可访问", denied: "无权限" },
  };
  const logos = {
    school: "building",
    publisher: "book",
    database: "search",
    author: "send",
    custom: "globe",
  };
  const call = (data = {}, retry = true) => api("access", data, retry);
  let state,
    group = "all",
    expanded = false,
    generation = 0,
    pending = false;

  function observe(revision) {
    if (revision > networkRevision) {
      networkRevision = revision;
      invalidate();
      if ($("check-record") && $("modal").open) {
        $("check-record").disabled = true;
        $("check-message").textContent = "网络已经变化。请关闭后重新核对。";
      }
    }
  }

  function accept(data) {
    if (data.revision < networkRevision) return;
    observe(data.revision);
    state = data;
    if (tab === "access") render();
  }

  async function reload(data = {}, background = false) {
    const request = ++generation;
    if (!state) $("matrix").innerHTML = '<p class="empty loading">正在检测本机浏览器…</p>';
    try {
      const result = await call(data, !background);
      if (request === generation) accept(result);
      return true;
    } catch (e) {
      if (request === generation) {
        if (state) render();
        else $("matrix").innerHTML = '<p class="empty">检测未完成，请点“重新检测”。</p>';
        if (!background && !data.op) toast(e.message);
      }
      if (data.op) throw e;
      return false;
    }
  }

  function active() {
    return state.browsers.filter((x) => x.enabled);
  }
  function browserChip(b) {
    const disabled = b.installed ? "" : "disabled";
    return `<label class="browser-item ${b.enabled ? "enabled" : ""} ${disabled}">
      <input type="checkbox" data-browser="${b.id}" aria-label="${esc(b.name)}" ${b.enabled ? "checked" : ""} ${disabled}>
      ${esc(b.name)}${disabled ? `<small>${state.warning ? "未检测到" : "未安装"}</small>` : ""}</label>`;
  }

  function render() {
    const total = state.browsers.filter((x) => x.installed).length;
    $("available").textContent = `已启用 ${active().length} / ${total}`;
    const base = state.browsers.filter((b, i) => i < 5 || b.installed),
      other = state.browsers.filter((b) => !base.includes(b));
    $("browsers").innerHTML =
      base.map(browserChip).join("") +
      (expanded ? other.map(browserChip).join("") : "") +
      (other.length
        ? `<button class="plain" id="more-browsers" aria-expanded="${expanded}">${expanded ? "收起" : "其他 " + other.length + " 项"}</button>`
        : "");
    $("browser-warning").hidden = !state.warning;
    $("browser-warning").textContent = state.warning;
    const available = Object.keys(groups).filter(
      (k) => k === "all" || state.sites.some((x) => x.group === k),
    );
    if (!available.includes(group)) group = "all";
    $("site-groups").innerHTML = available
      .map(
        (k) =>
          `<button data-group="${k}" aria-pressed="${k === group}" class="${k === group ? "on" : ""}">${groups[k]}</button>`,
      )
      .join("");
    table();
  }

  function stale(record) {
    if (!record) return "";
    if (record.rights && (pending || state.revision !== networkRevision)) return "network";
    return record.rights ? record.stale : "";
  }

  const stamp = (seconds) =>
    new Date(seconds * 1000).toLocaleString("zh-CN", {
      month: "numeric",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  function status(record) {
    if (!record) return "未确认";
    return [
      record.account && fields.account[record.account],
      record.rights && "机构" + fields.rights[record.rights],
    ]
      .filter(Boolean)
      .join(" · ");
  }
  function pilotFor(site, browser) {
    return site.id === "sciencedirect" && browser.id === "chrome" && state.pilot?.enabled
      ? state.pilot
      : null;
  }

  function signal(item, kind) {
    const labels = {
      account: { in: "已登录", login: "显示登录入口" },
      institution: {
        target: "已识别目标机构",
        target_prompt: "有访问入口，授权待核实",
        other: "显示其他机构",
        recognized: "已识别机构",
        prompt: "显示机构登录入口",
      },
      article: {
        full: "已显示全文权限和正文章节",
        body: "可见正文章节",
        restricted: "仅预览或需授权",
        link: "仅见全文入口",
      },
    };
    const text = labels[kind][item?.value] || "暂无法判断";
    if (!item) return text;
    if ((kind !== "account" && (pending || item.stale === "network")) || item.stale === "uncertain") {
      return item.stale === "uncertain" && !pending ? "上次 · " + text : "切网前 · " + text;
    }
    return text;
  }

  function description(p) {
    if (!p.seen) return "尚未收到页面信息。加载本地扩展后，用 Chrome 打开或刷新 ScienceDirect。";
    if (pending || p.revision !== networkRevision || p.page?.stale === "network")
      return "网络已变化。下次打开或刷新页面时更新机构识别。";
    if (p.page?.value === "verification") return "等待网站验证，历史结果仅供参考。";
    if (p.page?.value === "unrecognized") return "页面没有可识别的页眉，历史结果仅供参考。";
    return "仅代表最近一次页面显示。全文按单篇判断。";
  }

  function summary(p) {
    const institution = ["target", "target_prompt"].includes(p.institution?.value)
      ? settings.institution || "目标机构"
      : "机构识别";
    const labels = [
      ["account", "个人账号"],
      ["institution", institution],
    ];
    return labels
      .map(([kind, name]) => {
        const item = p[kind];
        const good =
          item &&
          !item.stale &&
          ["target", "in", "recognized"].includes(item.value) &&
          (!pending || kind === "account");
        const when = item && item.checked !== p.seen ? " · " + stamp(item.checked) : "";
        return `<div><small>${esc(name + when)}</small><strong class="${good ? "positive" : ""}">${esc(signal(item, kind))}</strong></div>`;
      })
      .join("");
  }

  function pilotPanel() {
    const box = $("pilot"),
      p = state.pilot;
    box.hidden = !p?.enabled || !active().some((b) => b.id === "chrome");
    if (box.hidden) {
      box.replaceChildren();
      return;
    }
    box.innerHTML = `<div class="pilot-row">
      <div class="pilot-head"><b>ScienceDirect</b><small>Chrome · 自动识别${p.seen ? " · " + stamp(p.seen) : ""}</small></div>
      ${summary(p)}
      <button id="pilot-open">用 Chrome 打开 ${icon("arrow")}</button>
      </div><div class="pilot-info"><span>${esc(description(p))}</span>
      ${p.seen ? '<button class="plain" id="pilot-clear">清除自动记录</button>' : ""}</div>`;
    $("pilot-open").onclick = (e) => open(e.currentTarget, "chrome", { kind: "site", site: "sciencedirect" });
    if ($("pilot-clear"))
      $("pilot-clear").onclick = async () => {
        if (!confirm("清除本机这次自动检测及对应的单篇记录？保留手动记录。")) return;
        try {
          await reload({ op: "clear-signal" });
          paper = null;
          refreshAccess();
          toast("已清除自动记录");
        } catch (e) {
          toast(e.message);
        }
      };
  }

  let paper = null,
    lookup = 0;
  function paperStatus(w, manual) {
    if (
      !paper ||
      !w?.doi ||
      paper.doi !== w.doi.toLowerCase() ||
      pending ||
      paper.revision !== networkRevision ||
      (manual && manual.at >= paper.checked * 1000)
    )
      return "";
    return (
      "Chrome · " +
      signal(paper, "article") +
      (paper.open_access ? " · 开放获取" : "") +
      " · " +
      stamp(paper.checked)
    );
  }

  async function lookupPaper(w) {
    const request = ++lookup;
    if (!/^10\.1016\//i.test(w?.doi || "")) {
      paper = null;
      return;
    }
    try {
      const data = await call({ op: "status", doi: w.doi }, false);
      if (request !== lookup || chosen !== w || data.revision < networkRevision) return;
      observe(data.revision);
      paper = data.article ? { ...data.article, revision: data.revision } : null;
      refreshAccess();
    } catch {
      if (request === lookup) {
        paper = null;
        refreshAccess();
      }
    }
  }

  function cell(site, browser) {
    const record = state.checks[site.id]?.[browser.id];
    const p = pilotFor(site, browser);
    const auto = p?.seen && p.seen >= (record?.checked || 0);
    const old = stale(record);
    const label = auto
      ? p.page?.stale === "network" || pending
        ? "自动 · 已切网"
        : p.page?.value === "verification"
          ? "等待网站验证"
          : "自动 · " + signal(p.account, "account")
      : old
        ? (record.account ? fields.account[record.account] + " · " : "") + "机构需复核"
        : record
          ? status(record)
          : p
            ? "等待检测"
            : "未确认";
    const tone = auto
      ? p.account?.value === "in" && !p.account.stale && !p.page?.stale
        ? "verified"
        : ""
      : old
        ? "review"
        : !record
          ? ""
          : record.account === "login" || record.rights === "denied"
            ? "notice"
            : "verified";
    const pair = esc(site.name + " · " + browser.name);
    const note = auto
      ? stamp(p.seen) + " · " + signal(p.institution, "institution") + " · 可补充手动记录"
      : record
        ? "手动 · " + stamp(record.checked) + " " + status(record)
        : "可选填登录与访问情况";
    return `<td><div class="cross">
      <button class="check-state ${tone}" data-check="${browser.id}" title="${esc(note)}" aria-label="${pair} · ${label}">
        <span class="compact-name">${esc(browser.name)}</span>
        <span class="check-text"><span class="status-dot"></span>${esc(label)}</span></button>
      <button class="visit" data-visit="${browser.id}" title="用 ${esc(browser.name)} 打开 ${esc(site.name)}" aria-label="用 ${esc(browser.name)} 打开 ${esc(site.name)}">${icon("arrow")}</button>
      </div></td>`;
  }

  function table() {
    if (!state) return;
    pilotPanel();
    const q = $("site-search").value.trim().toLowerCase();
    const rows = state.sites.filter(
      (x) =>
        (group === "all" || x.group === group) && [x.name, x.url, x.id].join(" ").toLowerCase().includes(q),
    );
    const browsers = active();
    $("access-hint").textContent = browsers.length
      ? "点网站名用当前浏览器打开，点 ↗ 指定浏览器。各格均可选填，记录保存在本机。"
      : "没有启用的浏览器。仍可点网站名，在当前浏览器打开。";
    const head = browsers
      .map(
        (b) =>
          `<th scope="col"><button class="plain launch-desk" data-desk="${b.id}" title="用 ${esc(b.name)} 打开本工作台">${esc(b.name)}${icon("arrow")}</button></th>`,
      )
      .join("");
    const body = rows
      .map(
        (site) => `<tr data-site="${site.id}">
        <th scope="row"><div class="platform-name">
          <span class="group-icon ${site.group}" aria-label="${groups[site.group]}">${icon(logos[site.group])}</span>
          <a href="${esc(site.url)}" title="在当前浏览器打开 · ${esc(site.url)}" target="_blank" rel="noopener noreferrer">${esc(site.name)}</a>
          ${site.group === "custom" ? `<button class="plain" data-edit="${site.id}" aria-label="编辑 ${esc(site.name)}">${icon("edit")}</button>` : ""}
        </div></th>${browsers.map((b) => cell(site, b)).join("")}</tr>`,
      )
      .join("");
    $("matrix").innerHTML = rows.length
      ? `<table aria-label="网站在各浏览器中的访问状态"><thead><tr><th scope="col">网站 <small>${rows.length}</small></th>${head}</tr></thead><tbody>${body}</tbody></table>`
      : '<p class="empty">没有匹配的网站，试试其他关键词。</p>';
  }

  async function open(button, browser, target, message = null) {
    button.disabled = true;
    try {
      await call({ op: "open", browser, ...target });
      const label = state?.browsers.find((x) => x.id === browser)?.name || "浏览器";
      const text =
        browser === "chrome" && target.site === "sciencedirect"
          ? "已请求 Chrome 打开。页面加载后返回这里查看检测结果。"
          : `已请求 ${label} 打开。请在浏览器中核对。`;
      if (message) message.textContent = text;
      else toast(text);
    } catch (e) {
      if (message) message.textContent = e.message;
      else toast(e.message);
    } finally {
      button.disabled = false;
    }
  }

  function checksDialog(site, browser) {
    const record = state.checks[site.id]?.[browser.id],
      reason = stale(record);
    const p = pilotFor(site, browser);
    const previous = record ? `手动记录 · ${stamp(record.checked)} · ${status(record)}` : "尚无手动记录。";
    const revision = state.revision;
    const choices = (key, title) => `<fieldset class="check-group"><legend>${title}</legend>
      <div>${Object.entries(fields[key])
        .map(
          ([code, name]) =>
            `<label><input type="radio" name="${key}" value="${code}" ${code === (reason && key === "rights" ? "" : record?.[key] || "") ? "checked" : ""}><span>${name}</span></label>`,
        )
        .join("")}</div></fieldset>`;
    dialog(
      site.name,
      `<div class="visit-box"><div><b>${esc(browser.name)}</b><p class="caption">${esc(new URL(site.url).hostname)}</p></div>
      <button class="primary" id="visit-now">打开官网 ${icon("arrow")}</button></div>
      ${p ? `<div class="pilot-row compact-pilot">${summary(p)}</div><small>${esc(description(p))}</small>` : ""}
      <p class="check-guide">${site.id === "elsevier-author" ? "根据出版社指引进入本刊投稿系统，单刊网址可在投稿进度中绑定。" : p ? "可在下方补充实际看到的结果，手动记录与自动检测分开保留。" : "可在网站登录后，回到这里记录实际看到的结果。"}</p>
      <p class="caption">${esc(previous)}${reason ? " · 已切网，机构需复核" : ""}</p>
      ${choices("account", "个人账号")}
      ${site.group !== "author" ? choices("rights", "机构访问") : ""}
      <small class="check-tip">记录只适用于所选网站与浏览器。具体论文能否阅读全文需单独核对。</small>
      <div id="check-message" class="feedback" role="status"></div>
      <div class="actions check-actions">${record ? '<button class="plain" id="clear-record">清除记录</button>' : ""}
      <button class="primary" id="check-record">保存本次确认</button></div>`,
    );
    const message = $("check-message");
    if (pending || revision !== networkRevision) {
      message.textContent = "网络已变化，请刷新确认后再记录。";
      $("check-record").disabled = true;
      if ($("clear-record")) $("clear-record").disabled = true;
    }
    $("visit-now").onclick = (e) =>
      open(e.currentTarget, browser.id, { kind: "site", site: site.id }, message);
    const save = async (clear) => {
      const account = clear ? "" : document.querySelector('input[name="account"]:checked').value;
      const rights = clear ? "" : document.querySelector('input[name="rights"]:checked')?.value || "";
      if (!clear && !account && !rights) {
        message.textContent = "请至少确认一项，暂时未知的可以留空。";
        return;
      }
      const button = $("check-record");
      button.disabled = true;
      try {
        await reload({
          op: "confirm",
          browser: browser.id,
          site: site.id,
          url: site.url,
          account,
          rights,
          revision,
        });
        if (message.isConnected) $("modal").close();
        toast(clear ? "已清除这一项记录" : "已记录本次确认");
      } catch (e) {
        message.textContent = e.message;
      } finally {
        button.disabled = pending || revision !== networkRevision;
      }
    };
    $("check-record").onclick = () => save(false);
    if ($("clear-record")) $("clear-record").onclick = () => save(true);
  }

  function siteDialog(site) {
    dialog(
      site ? "编辑网站" : "添加网站",
      `
      <p>只填写官网或期刊公开的 HTTPS 入口，不粘贴带身份信息、临时参数或私密跟踪码的链接。</p>
      <label class="site-field">网站名称<input id="site-name" autocomplete="off" maxlength="48" value="${esc(site?.name || "")}" placeholder="期刊或数据库名称"></label>
      <label class="site-field">公开网址<input id="site-url" type="url" autocomplete="off" maxlength="500" value="${esc(site?.url || "")}" placeholder="https://…"></label>
      <div class="feedback" id="site-message" role="status"></div>
      <div class="actions">${site ? '<button class="danger" id="drop-site">移除网站</button>' : ""}<button id="store-site" class="primary">保存网站</button></div>`,
    );
    const message = $("site-message");
    const submit = async (op, button) => {
      if (op === "remove" && !confirm("移除这个网站和对应的本机确认记录？")) return;
      button.disabled = true;
      try {
        await reload({ op, site: site?.id || "", name: $("site-name").value, url: $("site-url").value });
        if (message.isConnected) $("modal").close();
        if (op === "site") {
          group = "custom";
          $("site-search").value = "";
          render();
        }
        toast(op === "site" ? "已保存网站" : "已移除网站");
      } catch (e) {
        message.textContent = e.message;
      } finally {
        button.disabled = false;
      }
    };
    $("store-site").onclick = (e) => submit("site", e.currentTarget);
    if (site) $("drop-site").onclick = (e) => submit("remove", e.currentTarget);
  }

  async function picker(target) {
    const container = $("browser-picker");
    const menu = document.createElement("div");
    container.replaceChildren(menu);
    try {
      const data = await call();
      if (!menu.isConnected) return;
      accept(data);
      const browsers = active();
      const destinations = [];
      if (target)
        destinations.push({ label: target.kind === "doi" ? "出版页（DOI）" : "期刊投稿入口", target });
      if (target?.kind !== "journal")
        for (const s of data.sites.filter((x) => x.group === "school")) {
          destinations.push({ label: s.name, target: { kind: "site", site: s.id } });
        }
      if (!destinations.length) return;
      if (!browsers.length) {
        menu.innerHTML = '<p class="caption">没有已启用的浏览器，仍可使用上面的链接。</p>';
        return;
      }
      menu.innerHTML = `<h3>用其他浏览器打开</h3>
        <div class="pick-controls"><select id="open-destination" aria-label="选择入口">${destinations.map((x, i) => `<option value="${i}">${esc(x.label)}</option>`).join("")}</select>
        <select id="open-browser" aria-label="选择浏览器"><option value="" selected>选择浏览器</option>${browsers.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("")}</select>
        <button id="open-once" disabled>打开 ${icon("arrow")}</button></div>
        <div class="feedback" id="pick-message" role="status"></div>`;
      $("open-browser").onchange = () => {
        $("open-once").disabled = !$("open-browser").value;
      };
      $("open-once").onclick = (e) =>
        open(
          e.currentTarget,
          $("open-browser").value,
          destinations[+$("open-destination").value].target,
          $("pick-message"),
        );
    } catch (e) {
      menu.textContent = e.message;
    }
  }

  async function reset() {
    // Browser notifications are hints. A revision change invalidates all prior manual observations.
    pending = true;
    invalidate();
    if (state) table();
    if ($("check-record") && $("modal").open) {
      $("check-record").disabled = true;
      $("check-message").textContent = "请关闭后重新核对。";
    }
    try {
      const result = await call({ op: "reset" });
      observe(result.revision);
      pending = false;
      if (state) table();
      if (tab === "access") await reload();
      toast("旧记录需复核。工作台没有退出任何账号。");
    } catch (e) {
      toast("已清除本页确认。恢复连接后请再点一次“我已切网”。");
    }
  }

  async function sync() {
    refreshAccess();
    if (document.hidden) return;
    if (pending) return;
    if (tab === "access" && !$("modal").open) return reload({}, true);
    if (!["board", "access"].includes(tab) && /^10\.1016\//i.test(chosen?.doi || ""))
      return lookupPaper(chosen);
    if (!sessionStorage.getItem(originKey) && !$("modal").open) return;
    try {
      observe((await call({ op: "revision" }, false)).revision);
    } catch {
      /* Ordinary background focus should not wake an idle service. */
    }
  }

  function init() {
    $("rescan").onclick = async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      if (await reload()) toast(state.warning || "已更新本机浏览器列表");
      button.disabled = false;
    };
    $("network").onclick = reset;
    $("add-site").onclick = () => siteDialog();
    $("site-search").oninput = table;
    $("browsers").onchange = async (event) => {
      const box = event.target;
      if (!box.dataset.browser) return;
      box.disabled = true;
      try {
        await reload({ op: "enable", browser: box.dataset.browser, enabled: box.checked });
      } catch (e) {
        toast(e.message);
      }
    };
    $("accounts").addEventListener("click", (e) => {
      const el = e.target.closest("button");
      if (!el || el.disabled || !state) return;
      const d = el.dataset;
      if (el.id === "more-browsers") {
        expanded = !expanded;
        render();
        return;
      }
      if (d.group) {
        group = d.group;
        render();
        return;
      }
      if (d.desk) return open(el, d.desk, { kind: "desk" });
      const site = state.sites.find((x) => x.id === el.closest("tr")?.dataset.site);
      if (!site) return;
      if (d.edit) return siteDialog(site);
      if (d.check)
        return checksDialog(
          site,
          active().find((b) => b.id === d.check),
        );
      if (d.visit) return open(el, d.visit, { kind: "site", site: site.id });
    });
    let timer;
    const onResume = () => {
      clearTimeout(timer);
      timer = setTimeout(sync, 100);
    };
    document.addEventListener("visibilitychange", onResume);
    window.addEventListener("focus", onResume);
    window.addEventListener("online", reset);
    window.addEventListener("offline", reset);
    // Changes in latency, throughput or effectiveType alone do not identify a network switch.
    const connection = navigator.connection;
    let type = connection?.type;
    connection?.addEventListener("change", () => {
      const before = type;
      type = connection.type;
      if (before && type && type !== before) reset();
    });
  }
  return { init, reload, reset, picker, lookupPaper, paperStatus };
})();
