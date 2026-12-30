# 决策后实验行动字段约定

机器字段与人类展示的共同规则见 [人机双层呈现合同](../../ivd-obsidian-publisher/references/human-machine-readable-presentation-contract.md)。下列 YAML 保留稳定 ID 和英文枚举，不写入显示别名。

## 行动记录 YAML

```yaml
type: decision-action
action_id: ACT-YYYYMMDD-PROJECT-001
project: 分子POCT项目
trigger_change_id:
decision_basis:
requirement_source:
requirement_version:
supersedes_action:
related_decisions: []
related_routes: []
related_raw_records: []
related_handoffs: []
related_cards: []
research_question: 
hypotheses: []
planned_experiments: []
acceptance_criteria: 
execution_status: not_started
evidence_status: no_evidence
effective: false
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
last_human_confirmation: 
```

## 更新日志字段

每次更新至少记录：

- `update_date`
- `update_type`：candidate_analysis 或 human_confirmed
- `experiment_refs`
- `handoff_refs`
- `card_refs`
- `decision_refs`
- `contribution`
- `hypothesis_change`
- `route_consistency`
- `execution_status_before` / `execution_status_after`
- `evidence_status_before` / `evidence_status_after`
- `acceptance_criteria_change`
- `new_actions`
- `human_reviewer`
- `approval_scope`

经人工确认的双向关系同时写入：行动记录的 `related_raw_records`、`related_handoffs`、`related_cards`，以及对应原始登记、交付包和知识卡的 `related_actions`。对已批准科学资产仅增加关系元数据和人类可读关系区块，不修改实验事实、证据等级或科学结论。

## 正文关系模板

行动文件名使用 `ACT_中文标题__稳定action_id.md`。正文至少以中文关系名展示来源决策、原始实验记录、交付包、知识卡、反向关联和追加实验：

```markdown
## 来源与关联

- 来源决策：[[DEC_确认下一阶段判定标准__DC-009|DEC｜决策记录：确认下一阶段判定标准]]
- 原始实验：[[2026-09-08_RAW_跨批重复性验证|RAW｜原始实验记录：记录跨批重复性验证结果]]
- 证据结论：[[FND_跨批结果支持当前条件__FND-MP-001|FND｜证据结论：跨批结果支持当前条件]]
- 追加实验：[[ACT_复核边界批次__ACT-MP-002|ACT｜决策后实验行动：复核边界批次并按标准判定]]
```

链接 target 使用实际规范路径或唯一文件名，不得把示例 ID 当作真实对象。YAML 关系数组仍只保存稳定 ID。

## 状态解释

| 状态 | 含义 | 是否可作为正式关闭 |
|---|---|---|
| 初步证据 | 有观察，但重复或判别能力不足 | 否 |
| 部分解决 | 部分假设得到支持，关键变量仍未关闭 | 否 |
| 基本解决待确认 | 核心问题已有较强证据，但仍缺确认闸口 | 否 |
| 完全解决 | 满足验收标准、充分重复/正交证据并经人工确认 | 是 |
| 无法判定 | 当前设计无法区分竞争假设 | 否 |
| 需要追加实验 | 当前证据不足以完成行动目标 | 否 |
