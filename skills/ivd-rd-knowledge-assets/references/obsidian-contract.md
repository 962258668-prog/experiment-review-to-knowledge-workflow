# Obsidian 知识库契约

跨资产命名、链接别名、历史兼容和迁移校验以 [人机双层呈现合同](../../ivd-obsidian-publisher/references/human-machine-readable-presentation-contract.md)为总合同；标签和关键词同时遵守[适用范围合同](../../ivd-obsidian-publisher/references/terminology-metadata-scope-contract.md)与[治理合同](../../ivd-obsidian-publisher/references/terminology-governance-contract.md)。本文件只补充知识卡字段和审批规则。

## 目录

```text
04_知识资产/现象卡_OBS/
04_知识资产/开放问题_ISS/
04_知识资产/证据结论_FND/
04_知识资产/经验规则_RULE/
04_知识资产/外部知识_REF/
04_知识资产/变更集/
06_索引与日志/            # 导航、状态视图与派生索引
```

项目、平台和专题使用 YAML 字段与 wikilink 关联，不复制文件实现多归档。

## 稳定 ID 与文件名

- ID：`OBS-EXAMPLE-0001`、`ISS-EXAMPLE-0001`、`FND-EXAMPLE-0001`、`RULE-EXAMPLE-0001`、`REF-EXAMPLE-0001`。
- 审核前使用 `candidate_id` 和 `review_version`；正式 `card_id` 可以预分配但不得视为已发布，也不得形成有效链接。
- `card_id` 发布后不得改变；标题可修改，但修改后须重新审核。
- 文件名：`TYPE_中文标题__稳定ID.md`；同 ID 历史版本冲突时在稳定 ID 后追加既有版本号。`card_id` 始终保持原值并作为机器锚点。
- 每个稳定 ID 组仅 canonical/当前规范入口在 `aliases` 中保留裸稳定 ID；历史版本和被替代卡保留版本限定或旧 basename alias。物理改名时把旧 basename 合并进 `aliases`，更新全 Vault 引用并保留映射。替代时保留旧文件，机器字段继续记录稳定目标，不得覆盖旧卡。

## Frontmatter 模板

```yaml
---
card_id: ISS-EXAMPLE-0001
card_type: ISS
card_type_label: 开放问题卡
title: 示例现象标题
aliases: [ISS-EXAMPLE-0001, <approved-alias>]
status: under_review
status_label: 审核中
review_version: 1
approved_by: null
approved_at: null
approval_scope: null
project: <project-name>
platform: <approved-platform>
stage: <approved-stage>
process_step: <approved-process-step>
tags: [<approved-tags>]
keywords: [<approved-keywords>]
evidence_level: E1
source_refs:
  - source_id: EXP-EXAMPLE-0001
    type: tencent-sheet
    url: https://docs.qq.com/...
    file_id: confirmed-file-id
    location: "<sheet-name>!<range>"
related_cards: ["OBS-EXAMPLE-0007", "FND-EXAMPLE-0012"]
hypotheses:
  - id: H1
    statement: <testable-hypothesis>
    status: proposed
created_at: <YYYY-MM-DD>
updated_at: <YYYY-MM-DD>
owner: null
---
```

字段名使用英文机器字段，正文使用中文；`card_id`、`source_refs`、`related_cards` 是跨工具识别的锚点。`card_type` 和 `status` 保留英文机器值；`card_type_label` 和 `status_label` 是人类可读标签，不替换机器字段。面向研发人员的卡片正文、标题和索引使用“中文含义（英文代码）”，例如开放问题卡（ISS）、等待用户审核确认（pending_user_approval）、审阅草案（review_draft）。

## 链接与识别

- 人工批准前，所有关系仅作为带中文别名的“拟议链接”展示在审阅包中，不写入 Vault，也不更新任何现有卡片的反向链接。
- 卡片正文之间统一使用 `[[稳定目标|TYPE｜中文类型：一句话描述]]`；YAML `related_cards` 继续保存稳定 ID，不保存显示别名。
- 外部来源使用 Markdown URL；腾讯文档同时保留完整 URL、经 `query_file_info` 确认的 `file_id`、工作表和范围。
- 实验记录定位放在 `source_refs`；正文使用 `[[规范RAW目标|RAW｜原始实验记录：一句话描述]]`，不要把来源藏在长段落中。
- `ISS` 反向链接到关联 `OBS`、`FND` 和后续实验；`RULE` 反向链接到支撑 `FND` 和被替代规则。
- 目标不存在时保留原始 `card_id` 并生成 `broken_links` 报告，不自动创建伪卡片。
- 标题变化不应破坏 ID 链接；旧标题放入 `aliases`。

## 索引

在 `06_索引与日志` 维护开放问题索引、证据与规则索引、现象地图、来源索引和历史状态视图。索引同时保留稳定 ID、机器状态、中文类型和一句话摘要；有效视图不得纳入候选、被替代或撤回资产。优先用 Dataview；没有插件时生成普通 Markdown 表格。索引是派生视图，不是事实源。

## 写入前检查

默认先在对话或 Vault 外生成 `knowledge-change-set.md` 审阅包。写入 Vault 前必须同时满足：

- 每张卡存在与当前 `review_version` 完全对应的用户明确批准；
- 批量批准明确列出全部 `candidate_id`，不得按目录、类型或模糊范围扩张；
- `approved_by`、`approved_at`、`approval_scope` 已记录；
- 单一状态/版本实例的 ID 与路径映射唯一、YAML 可解析、类型与目录一致、来源可定位；历史复用同一 ID 时必须按状态、版本和路径保留全部实例；
- 同一稳定 ID 存在历史多版本时，全部实例可区分且未被静默合并；
- wikilink 目标存在、与同批获批卡片一起创建，或明确列入待建卡清单；
- 推测未写入事实字段，旧版本未覆盖。

用户已确认的卡片可以进入正式 Obsidian 目录，但必须同时记录批准范围、批准版本、批准时间、Vault 路径和实际写入结果。批准不具有未来版本的自动继承效力；任何实质修改都要重新生成变更集并过闸。

发布顺序固定为：写入获批卡片 → 校验文件与 YAML → 建立获批关系链接 → 更新派生索引 → 复核断链。任一步失败时停止后续发布并报告已完成范围，不把部分失败描述为全部发布成功。
