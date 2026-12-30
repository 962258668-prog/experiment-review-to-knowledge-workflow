# 子技能路由与产出物契约

## 路由表

| 条件 | 加载技能 | 输入 | 必须产出 | 禁止修改 |
|---|---|---|---|---|
| 只有原始实验记录或未审阅记录 | \`$ivd-experiment-record-review\` | Excel、图片、原始记录、补充说明 | 结果审阅、证据引用、交接包发布判断 | 项目主线和总图 |
| 已有 published 交接包，要求阶段汇总 | \`$ivd-stage-retrospective\` | 项目状态、交接包索引、阶段目标、上一版总图 | 证据地图、路线差异、阶段关闭包、下一阶段启动草案 | 未确认的生效状态 |
| 阶段状态已确认，要求领导汇报 | \`$experiment-record-boss-report\` | effective 状态、阶段快照、已发布交接包、链接和图片 | HTML 管理汇报 | 项目状态、路线、闸门和交接包状态 |
| 用户只要求更新项目状态或总图 | 总技能自行执行 | 已确认决策、差异表、版本信息 | 新状态、总图、变更集合、归档 | 原始实验结论 |
| 已通过对应人工闸口，需要写入 Obsidian | \`$ivd-obsidian-publisher\` | 已批准对象、稳定 ID、写入范围、关系和索引变更 | 版本化写回、中文可读链接、反向链接、索引和机械校验 | 未批准状态、科学正文和机器 ID |

## 交接原则

- 子技能之间不传递隐藏聊天上下文，通过文件、ID和明确的状态字段交接。
- 总技能不把一个子技能的自由文本摘要直接拼接成另一个子技能的结论。
- 交接包状态为 \`candidate\` 时，可以支持阶段复盘的缺口识别，但不能支持生效路线。
- 老板汇报只能从 \`effective\` 项目状态和 \`published\` 交接包生成管理结论。
- 子技能发现事实冲突时，暂停上升推断，返回冲突编号和源文件位置。
- Obsidian 产出遵循 [人机双层呈现合同](../../ivd-obsidian-publisher/references/human-machine-readable-presentation-contract.md)；上游提供中文标题和一句话摘要，publisher 负责最终路径、aliases、链接与索引校验。

## 标准产出物

\`\`\`text
handoffs/<workspace-id>/<package-id>.json
handoffs/<workspace-id>/<package-id>.md
evidence-index.json
roadmap/current-roadmap.md
roadmap/current-roadmap.html
roadmap/archive/<roadmap-version>/
decisions/DC-xxx.md
stage-snapshots/<stage-id>/<snapshot-id>/
stage-charters/<next-stage-id>/next-stage-charter.md
change-sets/CHG-xxx.yaml
reports/stage/<stage-id>/<report-id>/
reports/boss/<stage-id>/<report-id>.html
\`\`\`
