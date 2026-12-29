# QIAN Literature

**文献联合检索、引文追踪与本机阅读工作台** · V0.7.1

日期：2026-12-29  
创建人：**[ScarfQian](https://github.com/ScarfQian)** · [MIT License](LICENSE)

在同一个页面查论文、比较来源、读本机 PDF、做笔记和导出题录。可以独立运行，也可作为 Codex Skill 使用。界面为中文，首版安装与浏览器功能面向 macOS。

| 要做的事 | 从哪里开始 |
| --- | --- |
| 了解一个主题 | 在「文献检索」输入主题，选择只查公开库、只查本机或联合检索 |
| 核对论文与引文 | 输入 DOI，在详情查看来源、引用文献和施引文献。引文数受来源与查询上限影响 |
| 读论文与记笔记 | 打开 Zotero 已存的 PDF 文字层，按页阅读。保存后在「阅读收藏」继续，RIS 导出仅含题录 |
| 导入其他平台题录 | 选择来源，导入 RIS 或 BibTeX。Google Scholar、知网、万方提供网站入口，需在相应网站实际检索 |
| 查看机构权限 | 在「账号与访问」选择浏览器。可选 Chrome 扩展只识别 ScienceDirect 正常页面显示的状态 |

## 1　安装和启动

准备 macOS、[uv](https://docs.astral.sh/uv/getting-started/installation/) 或 Python 3.12。初次安装需要联网获取 [固定版本依赖](requirements.txt)。将源码解压到可长期保留、可写的文件夹。检查下载来源后，在终端进入该目录。

```sh
zsh 安装文献工作台.command
zsh 打开文献工作台.command
```

也可以在访达中双击以上文件。安装脚本只建立当前目录的 Python 环境并运行自测。工作台启动后在默认浏览器打开 [本机文献工作台](http://127.0.0.1:8770/)。使用时保留终端窗口，空闲 30 分钟后服务会退出。重新运行启动器即可继续。

首次试用可以输入 `urban green space and health`，选择「只查公开库」并点「检索」。查看每个来源的返回状态，按需要从标题或 DOI 回到原始出版页。打开工作台无需 Codex、浏览器扩展或其他看板。

## 2　选择来源

- **公开检索**使用 OpenAlex、Crossref 和可选的 Europe PMC，明确按 DOI 匹配题录，保留各自的排名与版本提示。Google Scholar 等网站入口只在用户打开时使用。网络限制、接口限流或来源未收录都可能影响结果。
- **个人馆藏**读取 `~/Zotero/zotero.sqlite.bak` 的个人库和相邻 `storage` 中已保存的 PDF。日期以备份时间为准。打开 Zotero 后可检查自己的数据目录和备份。缺少备份仍可使用导入及公开检索。检索使用关键词和双语词组，有可用的 scikit-learn 时增加语义排序。扫描件请在 Zotero 中打开。
- **引文**按 DOI 查询引用方向，记录实际来源与取得的条数。只有查看正文，才能判断作者如何使用一篇文献。

## 3　可选的本机设置

工作台默认使用 `~/.local/share/qian-literature/`。以下文件均由使用者在自己电脑上管理，不需要把个人配置放进源码目录。

| 文件 | 用途 |
| --- | --- |
| `desk.json` | 参考 [desk.example.json](desk.example.json) 填写自己的机构、机构别名与公开入口。删除不用的字段，示例域名仅演示格式。保存后重启工作台 |
| `authors.txt` | 每行一个本人使用的作者姓名，只用于本机同名提示 |
| `reading.sqlite` | 自动创建的阅读收藏、笔记、入口及访问记录 |
| `submissions.json` | 可选的[本机投稿清单](submissions.example.json)。每条记录有唯一 id、title 和 status，状态可取 Pending Submit、Submit、Under Review、Revise。文件存在时显示「投稿进度」并只读加载，稿件变更由使用者在原始清单维护 |

需要从自建本机门户打开工作台时，可在 `desk.json` 中设置 `embed_port` 为受信任门户的端口，范围 1024 至 65535，只接受 `http://127.0.0.1` 上的这个端口。默认禁止嵌入。

只查本机时无需联网检索。公开查询会发送检索词、公开标识与检索参数。请勿将保密稿件、个人凭据或带临时参数的链接当作搜索词或入口。访问校外资源时使用本人正常授权的浏览器环境。

## 4　可选的 Chrome 自动识别

1. 在 `desk.json` 的 `institution_aliases` 填写出版社页面可能显示的本校中英文名称。只添加自己确认的别名。
2. 在解压目录执行 `.venv/bin/python -B skills/qian-literature/scripts/connector.py install`。本机程序只接受这个扩展标识的消息，处理完即退出。
3. 核对扩展 [manifest](extension/chrome/manifest.json) 和源码后，在 Chrome 的 `chrome://extensions` 选择「加载已解压的扩展程序」，选择上一步输出的 `directory` 目录。此功能需开发者模式，可按需选择是否启用。
4. 用该 Chrome 配置正常打开或刷新 ScienceDirect。回到「账号与访问」查看观察时间和机构标识。需要验证或登录时由本人完成。记录只保留最近的判断，单篇记录只匹配同一 DOI。开放获取、PDF 按钮和机构登录入口都不能证明订阅授权。
5. 切换网络后刷新论文页。浏览器未报告网络变化时点「我已切网」再刷新。扩展不读取 Cookie 或密码，不分发登录信息。可清除自动记录。卸载时在 Chrome 中移除扩展，再运行上面的命令，将 `install` 换成 `remove`。

## 5　可选的 Codex Skill

完成安装后，在当前源码目录执行下列命令。若目标已存在，先核实原有安装，避免覆盖。新开对话后可使用 `$qian-literature 帮我查一下城市绿地与公共健康的研究`。

```sh
mkdir -p "$HOME/.codex/skills"
target="$HOME/.codex/skills/qian-literature"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
  ln -s "$PWD/skills/qian-literature" "$target"
fi
```

如已连接 Zoteus，可[联合查询实时 Zotero 题录](skills/qian-literature/references/zoteus.md)。没有相关连接时，命令行也能直接使用。

```sh
.venv/bin/python -B skills/qian-literature/scripts/search.py 'urban green space and health' --sources openalex crossref europepmc --limit 5
.venv/bin/python -B skills/qian-literature/scripts/search.py '10.1073/pnas.0906974107' --relation citations --limit 5
.venv/bin/python -B skills/qian-literature/scripts/search.py '睡眠与健康' --snapshot --local-only
```

## 6　更新、开发与许可

更新时将新版本安装到新目录。先退出旧版工作台，再打开新版。使用 Codex 符号链接的用户应核对并更新其目标。已选择 Chrome 识别的用户需从新目录再次执行 `connector.py install` 并在 Chrome 扩展管理页重新加载。切换版本时会继续使用同一用户数据目录，请单独保管自己的数据。

安装后可运行 `.venv/bin/python -B -m unittest discover -s tests`。可选扩展回归使用 Node.js、Playwright Core 1.55.0 和 Chrome，运行 `node tests/extension.cjs`。这些页面由测试本地构造，不要求登录出版社。

项目自有代码采用 [MIT 许可](LICENSE)。依赖及各自许可见 [第三方组件说明](THIRD_PARTY.md)。欢迎提供可复现的建议，公开讨论中请使用示例题录和虚构机构，并移除本人账号、浏览记录及私人论文信息。
