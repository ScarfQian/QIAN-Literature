# 用 Codex 安装 QIAN Literature

日期：2026-12-29  
创建人：**ScarfQian**

这里是独立发行版的本机安装说明。仅在用户要求安装或配置时执行。若只收到仓库链接且意图不清，先确认用户希望安装、了解项目还是查看源码。请在使用者实际运行 Codex 的电脑上操作。云端沙箱中的成功安装不会改变用户的电脑。

## 取得稳定版本

1. 识别当前系统和终端。Windows 使用本机 PowerShell，macOS 使用 zsh。若在 WSL 或远程开发容器里，先核实是否能操作目标电脑的原生环境。不要把 Linux 环境当作 Windows 桌面。
2. 从 [最新正式版](https://github.com/ScarfQian/QIAN-Literature/releases/latest) 或 [公开元数据](https://api.github.com/repos/ScarfQian/QIAN-Literature/releases/latest) 获取版本。跳过草稿和预发布版。检查仓库名、三段数字标签 `vX.Y.Z` 和资产名 `QIAN-Literature-X.Y.Z.zip` 对应。只下载该作者上传的同名 ZIP，检查附件大小。有官方摘要时可核对。不要使用开发分支或远程脚本文本直接执行。
3. 解压到用户可写、适合长期保存的目录。推荐 Windows 的 `$env:LOCALAPPDATA\qian-literature\apps` 或 macOS 的 `~/.local/share/qian-literature/apps` 下的独立版本子目录。用系统解压工具，核对解压目录内有本版 README、安装脚本和依赖清单。进入这个目录。不要覆盖已有文件。已安装同一版时先运行检查命令。新版本用新目录，保留原有个人数据。

## 安装与验证

复用当前用户已有的 uv 或 Python 3.12。uv 可以按需获取 Python 3.12。均不可用时按当前电脑授权，使用官方渠道为当前用户安装一个前置环境并重新检测。涉及额外系统授权时说明原因。不要修改机器级执行策略、账号登录、全局 Codex 指令或模型设置。

| 任务 | 原生 Windows PowerShell | macOS |
| --- | --- | --- |
| 安装并配置 Codex | `.\install.cmd --codex` | `zsh 安装文献工作台.command --codex` |
| 检查已有安装 | `.\install.cmd --check --codex` | `zsh 安装文献工作台.command --check --codex` |
| 打开界面 | `.\start.cmd` | `zsh 打开文献工作台.command` |

只需独立工作台时，前两个命令均去掉 `--codex`。安装命令已包含自测。以退出码、测试通过、`HTTP OK` 和对应的入口检查为准。检查使用临时回环端口，无需另启常驻服务。用户要求打开界面时再运行启动器并检查 `http://127.0.0.1:8770/health` 中的应用与版本。

使用 `--codex` 时，核对 `~/.agents/skills/qian-literature/` 下的 `SKILL.md`、`installation.txt` 和目标版本目录中的 Python。已有同名入口发生冲突时保留原件，说明位置与选项。能读取 Codex 的技能清单时核实 `qian-literature` 已启用。当前对话尚未刷新时，请使用者在新对话中试用，必要时重启 Codex。只验证了文件时应清楚说明。

## 可选功能与交付

- 默认完成工作台与当前用户的 Skill 接入。无需密钥。没有 Zotero 也可查公开数据库。只报告是否检测到标准位置的备份，安装验证不读取个人论文或发起真实文献检索。
- 机构名、作者、投稿清单按需另配。未提供时保持空白。若用户提供机构名称和公开入口，只在本机合并指定字段，保留其余配置。需要时参考 README。请勿上传个人设置或凭据。
- 仅在明确要求时配置可选的 Chrome 识别。先说明仅支持 ScienceDirect 的网页状态。浏览器扩展加载、登录及身份验证由使用者在自己的浏览器确认完成。
- 简要告知版本、安装目录、启动方式、已验证项和可选项。可以给出试用语句“帮我查一下城市绿地与健康的研究，列出 DOI 和来源”。不宣称已验证未实际运行的联网服务或机构订阅。
