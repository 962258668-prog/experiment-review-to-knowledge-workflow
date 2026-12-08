# 依赖与许可状态

| 组件 | 用途 | 本仓库状态 | 使用者配置 |
|---|---|---|---|
| Codex Skills | 运行审阅、编排、知识卡和发布四个流程阶段 | 包含四个自维护 Skill 的当前整理版 | 将所需目录安装到个人 Skills 目录 |
| 腾讯文档 Skill 与 MCP | 读取在线实验记录和表格 | 必需外部依赖。本仓库不镜像第三方源码 | 从[腾讯文档官方 Skill 页面](https://docs.qq.com/scenario/open-claw.html?nlc=1)或[官方分发包](https://cdn.addon.tencentsuite.com/static/tencent-docs.zip)获取，并按官方说明安装、授权 |
| Python 3 | 运行 `.py` 工具脚本 | 不含运行时 | 由部署环境安装并记录版本 |
| PowerShell | 运行 `.ps1` 工具脚本 | 不含运行时 | Windows 环境配置 PowerShell |
| Obsidian | 本地知识资产管理 | 不包含应用程序 | 由使用者安装并配置 Vault |
| Claudian 或等效 Obsidian 智能体 | 维护关系、双向链接和索引 | 不包含插件源码 | 按组织批准的软件来源和许可配置 |

本机腾讯文档 Skill 安装版为 1.0.45。该用户自用快照另存为本机独立压缩包，不进入公开仓库。腾讯官方当前分发 ZIP 的 frontmatter 版本为 1.0.42，检查日期为 2026-12-08。版本差异说明本机快照与官方分发包不是同一文件集，公共使用者应以官方页面当前提供的版本为准。

腾讯文档 Skill 的本机安装目录和官方分发 ZIP 均未附 LICENSE 或 NOTICE，因此不能据此确认商业使用或再分发许可。本公开包不包含该第三方实现。腾讯文档账户 Token、Cookie 和 MCP 本机授权配置不得提交到 GitHub。每位使用者都需用自己的账号单独授权。

本仓库未统一锁定 Codex、腾讯文档、Obsidian、Claudian、Python 或 PowerShell 版本。部署者应为实际采用的版本记录来源、版本、许可及组织授权情况。
