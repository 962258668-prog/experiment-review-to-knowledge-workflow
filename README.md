# 研发 AI 工作台公开 Skill 包

这是研发 AI 工作台的脱敏公开仓库，提供四个可组合的中文工作流包，供研发同事学习、安装和二次适配。

## 公开内容

| 包 | 用途 | Skill 数量 |
|---|---|---:|
| `01_实验记录审阅到Obsidian沉淀` | 实验记录读取、数据整理、科学审阅、知识卡、Obsidian 发布和阶段管理 | 11 |
| `02_外部知识库与方法学调用` | 方法学 Wiki 建库、CLSI EP 路由和受控资料引用边界 | 2 |
| `03_研发汇报与文档生成` | HTML、PPT、Word、PDF、Excel 和管理层汇报交付 | 10 |
| `04_Skill治理与Agent工作台` | 纠偏日志、Skill 迭代、路由诊断和研发 AI 培训 | 4 |

合计 27 个 Skill。各包保留 `SKILL.md`、`agents`、`references`、`scripts`、`assets` 和测试文件等已纳入版本控制的内容。机器字段和 Skill 名称保留稳定英文值，说明、模板和操作入口使用中文。

## 目录

- `00_总体架构` 总架构、四类工作流地图和 Agent 调用总图
- `01_身份与治理底座` 身份卡、词库、元数据、证据、状态和版本规范
- `02_实验数据工作流` 实验审阅到知识卡和 Obsidian 发布
- `03_外部知识工作流` 方法学 Wiki 与 EP 路由
- `04_研发应用工作流` 多受众汇报与文档生成
- `05_机器可读契约` JSON Schema 和调用协议
- `06_验证与版本` 验收案例、版本基线和公开边界
- `07_调用手册` 自然语言入口、Skill 路由和 Agent/MCP/CLI 分工
- `skills/packages` 四个可安装工作流包

## 安装

在 Windows PowerShell 中运行：

```powershell
# 安装全部公开 Skill 到默认目录 $HOME\.codex\skills
powershell -ExecutionPolicy Bypass -File .\skills\install-skills.ps1

# 只安装一个工作流包
powershell -ExecutionPolicy Bypass -File .\skills\install-skills.ps1 -PackageNames '01_实验记录审阅到Obsidian沉淀'

# 安装到指定目录并清理同名旧版本
powershell -ExecutionPolicy Bypass -File .\skills\install-skills.ps1 -TargetRoot 'D:\CodexSkills' -Clean

# 安装后校验
powershell -ExecutionPolicy Bypass -File .\skills\verify-skills.ps1
```

安装脚本只复制仓库内的 Skill 文件，不会读取实验数据或内部库。需要 Python、Node.js、Office 或其他外部程序的 Skill，会在对应 `SKILL.md` 中说明依赖和使用边界。

## 公开边界

公开仓库不包含人员、组织、项目名称、内部路径、内部链接、原始实验数据、原始实验附件、密钥、Token、缓存、构建目录、CLSI EP 原文、PDF 或大段受版权保护摘录。为保证 Skill 可安装，仓库保留少量技能自带的空白模板、教学数据、许可证文件和脱敏示例资源，这些资源不包含内部实验事实。`marginnote-obsidian-database-builder` 按要求不在公开仓库呈现，仅保留在私有仓库。

公开版保留通用工作流、字段契约、模板、状态机、验证方法和 Agent 接入方式。报告 Skill 只能表达输入中已经确认的证据和管理状态，不能替用户新建科学结论或改变项目状态。

## 版本和限制

本仓库是学习和二次适配用的公开版。完整内部版本另行保存在私有仓库中。当前整体 `release_ready=false`，本地回归不能替代全部模型行为、第二台实体电脑、客户端视觉检查和用户验收。使用者应先在自己的测试目录中完成代表任务回归，再接入正式项目。

## 许可证提示

本仓库同时包含自维护 Skill 和随 Skill 一起分发的第三方工具文件。各 Skill 目录中的 `LICENSE`、`LICENSE.txt` 或原始说明优先适用。企业使用、修改、分发或嵌入前，请由公司法务或采购核对第三方许可和版权要求。