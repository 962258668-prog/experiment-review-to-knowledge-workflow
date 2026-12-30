# 腾讯文档读取缓存安全规则

## 目标

缓存只用于避免重复传输已经完整读取且在线版本未变化的数据，不得缩小首次读取范围，也不得把历史缓存冒充最新原始记录。

## 不可绕过的原则

1. 每个实验记录首次完整审阅必须在线执行 `ivd_full_table` 全量读取，并生成原始分块、`normalized-content.jsonl` 和 `read-manifest.json`。
2. 每个新会话即使计划使用缓存，也必须重新完成 MCP 服务与工具 Schema 握手，并调用 `manage.query_file_info` 获取权威文件信息。
3. 缓存复用前必须在线重新获取工作表列表和结构。不得只因 URL 或 `file_id` 相同就使用缓存。
4. 无法证明缓存仍与在线文档一致时，默认重新全量读取。节省时间或 Token 不是降低完整性要求的理由。

## 缓存身份和完整性字段

缓存键至少绑定：

```text
source_url, file_id, verified_file_id, doc_type,
version 或 last_modify_time,
included_sheet_ids, excluded_sheet_ids, exclusion_reason,
sheet_id + sheet_name + row_count + col_count（全部目标工作表），
read_mode, selected_sheets, selected_ranges,
expected_cells, chunk_count, coverage_complete,
normalized_content_hash, created_at
```

若接口提供修订号、ETag、已用区域或其他稳定版本标识，一并保存并参与比较。`read_manifest`还应记录：

```text
cache_status: not_used | valid | invalidated
cache_key:
online_metadata_checked_at:
online_metadata_match: true | false | unknown
sheet_structure_match: true | false | unknown
critical_region_sampled: true | false
critical_region_match: true | false | not_applicable
invalidation_reasons: []
```

## 允许复用缓存的条件

必须同时满足：

- 上次读取模式为 `ivd_full_table`，`coverage_complete=true`且`extraction_incomplete=false`；
- 原始分块和规范化内容存在，哈希校验通过；
- 权威`file_id`和文档类型一致；
- 在线版本或`last_modify_time`明确可得且与缓存一致；
- 目标工作表的ID、名称、数量、行列规模和读取范围全部一致；
- `included_sheet_ids`、`excluded_sheet_ids`、排除原因和 `scope_complete` 全部一致；
- 上次没有失败分块、未覆盖工作表或未读数据区域；
- 用户只是补充未写回腾讯文档的事实、解释或审核意见，原始数据和实验设计没有变化；
- 当前问题不依赖上次明确跳过的图片、浮动对象或其他内容。

任一条件不能确认时，不得复用。

用户只补充未写回原表的事实或解释时，在线元数据、工作表结构、范围和哈希校验通过即可复用缓存；用户修改在线表格，或本次审阅范围改变时，缓存立即失效并重新读取目标范围。排除工作表即使内容未变，也不得被缓存误当作已读取。

## 强制失效条件

出现以下任一情况，标记`cache_status=invalidated`并重新全量读取：

- 在线版本、`last_modify_time`或其他稳定版本标识变化；
- 工作表新增、删除、重命名、排序变化，或ID/行列规模/已用区域变化；
- 用户说明已修改腾讯实验记录、原始数据、公式、分组、样本映射或结论区；
- 缓存缺少读取清单、规范化内容、哈希或原始分块；
- `coverage_complete`不是`true`，或存在失败分块、未覆盖工作表、范围缺口、公式/错误状态未读取；
- 本次目标范围大于上次缓存范围；
- 关键结论依赖上次跳过的图片或附件；
- 在线接口不能可靠返回版本或修改时间，导致`online_metadata_match=unknown`；
- 用户明确要求重新完整审核、重新读取原始记录，或对数据是否变更存在合理疑问。

## 高影响审阅的补强校验

最终归档审核、正式发布前复审或影响路线决策的高影响审阅，在可靠元数据和结构均一致时，可以复用完整缓存，但应在线重读至少以下关键区域作补强：

- 表头、实验名称和实验日期；
- 实验分组、样本/引物/批次映射区；
- 原始结果和关键计算区；
- 结论、异常和下一步区。

任一抽样区域与缓存不一致，立即全量重读。抽样校验不能在版本信息缺失、不可靠或缓存不完整时替代全量读取。

## 使用结果

- 缓存有效：审阅输入使用已校验的`normalized-content.jsonl`和`read-manifest.json`，并在来源记录中注明本次在线校验时间及`cache_status=valid`。
- 缓存失效：保留旧缓存用于审计，生成新的版本化缓存，不静默覆盖旧读取清单。
- 校验失败或在线服务不可用：不得把缓存称为最新原始记录，也不得据此生成首次完整审阅或正式交付包；报告当前阻断条件。
