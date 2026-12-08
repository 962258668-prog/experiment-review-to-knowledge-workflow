# 从试验记录审阅到知识沉淀的完整流程

面向 IVD 研发团队的可追溯工作流包，覆盖腾讯文档原始记录读取、科学审阅、交付包与知识卡制作、人工审批和 Obsidian 发布。

## 包内包含

- `skills/` 下四个自维护流程 Skill 的当前本机版本，包含说明、脚本和通用契约。
- `templates/` 下的身份卡、身份卡注册表、术语词库、维护日志、RAW 来源登记、HND 交付包及五类知识卡模板。
- `WORKFLOW.md` 说明四个流程 Skill 的职责、顺序和审核闸口。
- `DEPENDENCIES.md` 说明腾讯文档连接、Obsidian 和本地运行环境的依赖边界。

腾讯文档 Skill 是读取在线实验记录所需的外部组件。它未被镜像进本仓库，使用者应从[腾讯文档官方 Skill 页面](https://docs.qq.com/scenario/open-claw.html?nlc=1)或[腾讯官方分发包](https://cdn.addon.tencentsuite.com/static/tencent-docs.zip)获取，并使用自己的账号授权。

## 流程简述

1. `ivd-experiment-knowledge-pipeline` 编排流程状态和阶段切换。
2. 腾讯文档 Skill 与 MCP 连接负责访问经用户授权的在线记录。`ivd-experiment-record-review` 只读原始资料，完成证据审阅、计算、结论分层和审阅稿。
3. 用户确认审阅稿后，`ivd-rd-knowledge-assets` 才生成 HND 与 OBS、ISS、FND、RULE、REF 候选。
4. HND 与知识卡分别审核通过并获准发布后，`ivd-obsidian-publisher` 执行本批发布与来源、ID、词库和元数据检查。
5. Obsidian/Claudian 侧维护复杂关系、双向链接和索引，按需另行触发。

## 安装与组合使用

1. 从腾讯文档官方入口获取 `tencent-docs` Skill，并按其说明安装 MCP 组件。每位使用者需用自己的腾讯文档账号完成授权。
2. 将 `skills/` 下需要的四个 Skill 目录复制到个人 Codex Skills 目录。
3. 将 `templates/` 下的模板复制到本单位的配置或 Vault 模板目录。
4. 按 `DEPENDENCIES.md` 配置 Obsidian Vault 和本地运行环境，然后从腾讯文档链接开始执行流程。

每位使用者需要先配置自己的项目身份卡、批准词库、Obsidian Vault、数据读取连接和本机路径。模板中的占位项必须完成配置，术语需经本单位审核批准后才能作为正式词条使用。

## 发布内容边界

本公开版基于当前本机四个自维护 Skill 版本整理，移除了个人绝对路径、项目身份信息和实际词库维护历史，并以模板替代。腾讯文档 Skill 的本机版本不随本仓库分发。随当前安装目录和腾讯官方分发包均未发现许可证或再分发授权说明，因此仓库只提供官方获取入口，不镜像第三方源码。企业部署方应核对腾讯文档当前使用条款及组织授权。

本仓库未附加统一开源许可证。公开可见不自动表示允许修改、再分发或用于商业部署，后续如需授予此类权利，应由仓库所有者另行指定许可证。
