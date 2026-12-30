# 项目状态文件规范

## 目的

\`project-state.yaml\` 是当前生效项目状态的机器可读摘要；总图、报告和交接包都不能替代它。历史状态通过阶段快照和总图归档保存。

本文件保持纯机器规范。人类可读的文件名、正文关系和索引显示遵循 publisher 的人机双层呈现合同，不在本 YAML 中改写稳定 ID 或英文枚举。

## 最小字段

\`\`\`yaml
project_id: P001
project_name:
state: planning | active | syncing | review_draft | waiting_confirmation | effective_update | stage_closed | next_stage_ready
current_stage_id: PH-02
current_roadmap_version: RM-V1.1.0
current_stage_snapshot:
  id: SNAP-PH02-2026-08-11
  data_cutoff: 2026-08-11
routes:
  - route_id: RT-AMPL-02
    role: primary | backup | parallel | paused | closed
    status: proposed | effective | archived
    supporting_evidence: []
    open_risks: []
    reopen_conditions: []
gates:
  - gate_id: GT-PH02-01
    status: pending | passed | failed | deferred
    criteria: []
    evidence_refs: []
risks:
  - risk_id: RK-012
    status: open | monitoring | closed
    closure_evidence: []
last_change_id:
last_updated:
updated_by:
\`\`\`

## 状态规则

- \`effective\` 只能来自用户确认后的决策记录。
- \`proposed\` 可以出现在复盘草案和路线差异中，但不能成为当前状态。
- \`stage_closed\` 表示当前阶段已冻结，不代表项目目标已完成。
- \`next_stage_ready\` 只有在下一阶段目标、输入条件和首个闸门均已定义后才能使用。
- 路线关闭必须保留关闭证据和重新开启条件；不得删除路线对象。
