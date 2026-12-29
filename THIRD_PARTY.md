# 第三方组件

日期：2026-12-29  
创建人：**ScarfQian**

本项目自有代码采用 [MIT 许可](LICENSE)。源码包只提供依赖清单，安装时由包管理器获取独立的第三方发行物。各项目按其自身许可提供。下表对应 [requirements.txt](requirements.txt) 固定版本的发行元数据，适用于核对依赖来源。若另行分发这些组件，请一并核对上游的许可原文、声明和相应分发条件。

| 用途 | 上游组件 | 许可 |
| --- | --- | --- |
| 检索 | [Paper Search MCP](https://github.com/openags/paper-search-mcp/tree/cab1b5cc276a0cd004a0044003926a6440088049) | MIT |
| 网络请求 | [requests](https://pypi.org/project/requests/2.32.5/) | Apache-2.0 |
| 证书 | [certifi](https://pypi.org/project/certifi/2026.11.20/) | MPL-2.0 |
| 字符与地址 | [charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/)、[idna](https://pypi.org/project/idna/3.22/) | MIT、BSD-3-Clause |
| 连接 | [urllib3](https://pypi.org/project/urllib3/2.8.1/)、[PySocks](https://pypi.org/project/PySocks/1.7.1/) | MIT、BSD |
| 阅读 | [pypdf](https://pypi.org/project/pypdf/6.7.3/) | BSD-3-Clause |
| 题录 | [rispy](https://pypi.org/project/rispy/0.10.0/)、[bibtexparser](https://pypi.org/project/bibtexparser/1.4.3/)、[pyparsing](https://pypi.org/project/pyparsing/3.2.5/) | MIT、LGPLv3 或 BSD、MIT |

可选的 [Zoteus](https://github.com/oscardvs/zoteus)、[scikit-learn](https://scikit-learn.org/) 和开发测试所用的 [Playwright](https://playwright.dev/) 单独安装。MIT 许可不赋予数据库订阅或论文再分发权限。
