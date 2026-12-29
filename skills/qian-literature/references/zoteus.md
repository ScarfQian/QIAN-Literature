# 在 Codex 中联合调用

日期：2026-12-29  
创建人：**ScarfQian**

如已在 Codex 中连接 Zoteus，可按以下流程查询实时馆藏。用当前会话的工具清单核对名字和参数。先查 `zotero_whoami`。默认查当前库，指定集合时以 `zotero_search_items` 的 `collectionKey` 限定，并按要求覆盖子集合。以下示例用于未限定集合的主题查询，适用于提供 `functions.exec` 和相应工具的环境。将示例关键词换成用户的检索词。其他环境直接按相同步骤调用本机 MCP，不需要启动第二个服务。

```js
async function holdings(q, limit = 5) {
  const z = async (op, args) => {
    try {
      const r = await tools["mcp__zoteus__zotero_" + op](args)
      return r.isError ? null : r.structuredContent
    } catch { return null }
  }
  const out = {status: "unavailable", items: []}
  if (!await z("whoami", {})) return out
  const idx = await z("semantic_search", {q, mode: "auto", limit})
  let keys = idx?.hits?.map(h => h.itemKey)
  if (!keys?.length) {
    const live = await z("search_items", {q, qmode:"titleCreatorYear",
      response_format:"detailed", top:true, limit})
    if (!live?.items) return out
    keys = live.items.map(h => h.key || h.itemKey)
  }
  out.status = keys.length ? "ok" : "empty"
  for (const key of new Set(keys)) {
    const item = key && (await z("get_item", {item_key:key}))?.item
    if (item?.key !== key || !item?.data?.title) { out.status = "partial"; continue }
    const {title, DOI, date, creators, publicationTitle, itemType} = item.data
    out.items.push({key, rank:keys.indexOf(key)+1, title, DOI, date, creators, publicationTitle, itemType})
  }
  return out
}

const local = await holdings("urban green space")
store("joint-library", local)
text([local.status, local.items.map(r => r.title)])
```

读过命中项后，选取能回答问题的公开术语。索引可能只做关键词匹配。索引结果明显偏离时，用较短题名、作者、DOI 或中文关键词补查实时库，取 `zotero_get_item` 返回的父条目。只将示例里的书目信息送到本机，勿拼接未经转义的内容。下例适用于 macOS，在同一会话中读取上一步的结果。Windows 上使用 SKILL.md 所示的 PowerShell 路径与调用方式，通过本机标准输入将 UTF-8 编码的 JSON 传给 `search.py` 并加 `--zotero-stdin`。不要把题录拼入远程请求。

```js
function searchCommand(phrase, zotero, options = []) {
  const quote = s => "'" + String(s).replaceAll("'", "'\\''") + "'"
  const args = [phrase, "--zotero-stdin", ...options].map(quote).join(" ")
  return 'entry="$HOME/.agents/skills/qian-literature/installation.txt"; ' +
    'if [ -f "$entry" ]; then skill="$(cat "$entry")/skills/qian-literature"; ' +
    'else skill=$(cd -P "$HOME/.codex/skills/qian-literature" && pwd); fi && ' +
    "printf '%s' " + quote(JSON.stringify(zotero)) +
    ' | "$skill/../../.venv/bin/python" -B "$skill/scripts/search.py" ' + args
}

const cmd = searchCommand("urban green space and health", load("joint-library"),
  ["--snapshot", "--sources", "openalex", "crossref", "europepmc", "--europepmc-query",
   "TITLE:green AND TITLE:space AND TITLE:health"])
const r = await tools.exec_command({cmd, yield_time_ms:30000, max_output_tokens:12000})
text(r.output)
```

上述例子同时使用实时题录与个人库备份。备份会读题名和部分摘要，临时计算相关性，不写回 Zotero。若只查实时馆藏，把整个 options 数组换成 `["--local-only"]`。用户明确要离线时跳过 Zoteus 连接，独立执行 `search.py '中文主题' --local-only --snapshot`。如分库查询受到限流，请逐库说明。

没有 JS 组合工具时，在本地用标准输入传同样的 JSON，执行 `search.py '公开检索词' --zotero-stdin`。记录结构为 `{"status":"ok","items":[{"key":"SAMPLE01","rank":1,"title":"Example study","DOI":"","date":"2024","creators":[],"itemType":"journalArticle"}]}`。示例是假数据。仅传实时核实过的条目。状态可用 `ok`、`empty`、`partial` 或 `unavailable`。只有确认查询成功且无命中才用 `empty`。公开服务的子进程仅接收查询词、来源、条数。只查本库时在 options 中加 `"--local-only"`。

当用户限定馆藏且 MCP 不可用时，不向公开平台请求。若 Zoteus 不可用而用户需要公开检索，单独运行公开检索并说明馆藏缺口。对需要外部来源的引用核验，先查 `lookup` 确认种子和目标 DOI，再查指定方向。仅以原文实际出现的引用位置判断支持关系。
