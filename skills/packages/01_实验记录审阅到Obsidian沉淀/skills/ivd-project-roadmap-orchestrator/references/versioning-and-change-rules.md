# 版本、差异和提交规则

## 版本对象

分别管理以下版本，不要让一个版本号同时代表不同产物：

\`\`\`text
总图：RM-V1.1.0
阶段复盘：SR-PH02-R02
老板汇报：BR-PH02-R02
决策记录：DC-009
变更集合：CHG-P001-2026-08-11-03
\`\`\`

## 总图版本

使用 \`RM-V主版本.路线版本.修订号\`：

- 主版本：项目目标、产品定义或阶段架构改变。
- 路线版本：主备关系、技术路径、关键闸门或路线状态改变。
- 修订号：新增证据、任务顺序、时间信息或展示修订，不改变路线结构。

每个总图版本必须记录：

\`\`\`yaml
version: RM-V1.1.0
status: proposed | effective | archived
based_on: RM-V1.0.0
data_cutoff: 2026-08-11
change_id: CHG-P001-2026-08-11-03
decision_refs: [DC-009]
evidence_refs: [EV-ASSAY-0041]
summary:
\`\`\`

总图、决策和变更记录进入 Vault 时，机器版本字段保持不变；文件名和正文链接按 publisher 的人机双层呈现合同显示为 RM、DEC、CHG 加中文标题和一句话摘要。

## 路线差异

每一项路线差异必须包含：

- \`route_id\`
- 变更前状态和变更后状态
- 触发证据
- 竞争解释或排除依据
- 对阶段、时间、成本、性能和产品约束的影响
- 责任人和确认日期
- 重新开启条件
- 当前状态：\`proposed\` 或 \`effective\`

## 提交门

执行顺序固定为：

\`\`\`text
读取旧状态
→ 形成差异草案
→ 用户确认
→ 写入决策记录
→ 写入新状态
→ 归档旧总图
→ 写入新总图
→ 生成阶段快照和下一阶段启动包
→ 生成下游报告
\`\`\`

任何一步失败，都保留草案，不把部分写入状态称为完成。

## 变更集合

\`change-set\` 用来关联一次总图更新涉及的所有产物：

\`\`\`yaml
change_id: CHG-P001-2026-08-11-03
from_roadmap: RM-V1.0.0
to_roadmap: RM-V1.1.0
stage_review: SR-PH02-R02
decision_records: [DC-009]
stage_snapshot: SNAP-PH02-2026-08-11
next_stage_charter: PH-03
boss_report: BR-PH02-R02
\`\`\`

旧版本只能归档，不能删除或覆盖。
