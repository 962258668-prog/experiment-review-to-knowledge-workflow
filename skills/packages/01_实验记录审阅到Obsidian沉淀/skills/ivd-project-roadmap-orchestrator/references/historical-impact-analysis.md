# Codex 按需历史资产影响分析

仅当用户明确要求“由 Codex 执行历史资产影响分析”并给出项目和范围时读取本文件。普通制卡、发布、对账、关系候选或“分析行动影响”均不触发本模式；缺少范围时先询问最小阻塞信息。Obsidian 侧 Claudian/智能体默认负责历史资产影响分析，不能把 Obsidian 软件本身当作自动分析器。

## 范围与输入

确认 `change_id`、项目、时间/阶段范围、资产类型和输出形式。读取范围内的现行与归档路线图、`project-state.yaml`、决策、行动、阶段快照/启动包、已发布 HND、已批准知识卡、RAW 登记、阶段报告和变更集。只读历史，不因检索命中而更改当前有效状态。

按稳定 ID、`related_decisions`、`related_actions`、`source_refs`、`related_cards`、指标、阶段闸门、路线、验收标准和适用条件交叉核对；关键词只能用于发现候选，不能单独证明影响。分类为直接影响、间接影响、仅新增关联、无影响、待人工判断，注明证据和未检索范围。展示迁移可覆盖候选、正式、被替代、撤回及归档对象，但只有符合状态要求的资产可作当前证据。

## 处置与审核

首先呈现原要求、新要求、来源、新旧关系（替代/提高/补充/并行）、受影响资产和范围缺口。用户确认影响范围后，逐项提出保留、限制适用范围、新版本替代、撤回、重新开启或仅新增关联的候选处置；旧决策、旧行动、旧路线与知识卡分别列出。行动建议包含验收标准、优先级、负责人、截止日期和停止条件；执行状态和证据状态分开。

旧实验事实、观察、计算、科学正文和原批准范围不能被新要求改写。例如旧要求下成立的证据不能直接宣称满足提高后的指标。需修改正式对象时保留旧版，用 `supersedes`/`superseded_by` 与变更原因表达；所有候选保持 `proposed` 或 `pending_user_approval`。历史处置、新行动、路线影响及写回范围另经用户明确批准后才可版本化提交，不能由制卡、发布或影响范围确认推定授权。

## 按需脚本与交接

范围内的机械核对可使用 `ivd-experiment-record-review/scripts/extract_experiment_links.py`、`resolve_experiment_links.py` 和 `build_asset_link_index.py`；DEC/ACT/RM 状态检查可使用 `ivd-decision-action-reconciliation/scripts/validate_stage_management.ps1`。只有用户另行要求 Codex 生成复杂关系交接包时，才调用 `ivd-experiment-knowledge-pipeline/scripts/build_claudian_handoff.py`；它生成关系候选和审核表，不是轻量交接工具。当前批次发布校验使用 `ivd-obsidian-publisher/scripts/validate_current_batch.py`；全库检查 `obsidian_publish_check.ps1` 仅在用户明确要求全库核查时使用。

提交前核对稳定 ID、版本、来源、批准范围、术语治理库哈希及本次写入文件。用户未批准正式发布时，影响报告只保留为审阅候选，不能改写旧资产、索引或反向链接。
